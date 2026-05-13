import re
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from auth_utils import get_current_user
from db import query, query_one, execute, execute_transaction

router = APIRouter()

POST_COST_SILVER = 10


def extract_mentions(caption: Optional[str]) -> list:
    if not caption:
        return []
    matches = re.findall(r"@([a-zA-Z0-9_]+)", caption)
    return list({m.lower() for m in matches})


def enrich_posts(posts: list, current_user_id: int) -> list:
    result = []
    for post in posts:
        likes_row = query_one("SELECT COUNT(*)::int AS cnt FROM post_likes WHERE post_id = %s", (post["id"],))
        comments_row = query_one("SELECT COUNT(*)::int AS cnt FROM post_comments WHERE post_id = %s", (post["id"],))
        like_check = query_one(
            "SELECT id FROM post_likes WHERE post_id = %s AND user_id = %s",
            (post["id"], current_user_id)
        )
        mention_rows = query(
            """SELECT u.handle, u.name FROM post_mentions pm
               LEFT JOIN users u ON pm.mentioned_user_id = u.id
               WHERE pm.post_id = %s""",
            (post["id"],)
        )
        result.append({
            **post,
            "likesCount": likes_row["cnt"] if likes_row else 0,
            "commentsCount": comments_row["cnt"] if comments_row else 0,
            "isLiked": bool(like_check),
            "mentionedHandles": [m["handle"] for m in mention_rows if m.get("handle")],
        })
    return result


@router.get("/api/posts")
def get_posts(
    limit: int = Query(20, le=50),
    offset: int = Query(0),
    userId: Optional[int] = Query(None),
    mediaType: Optional[str] = Query(None),
    user=Depends(get_current_user),
):
    conds = []
    params = []
    if userId:
        conds.append("p.user_id = %s")
        params.append(userId)
    if mediaType:
        conds.append("p.media_type = %s")
        params.append(mediaType)
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    posts = query(
        f"""SELECT p.id, p.user_id, p.image_url, p.media_type, p.caption, p.created_at,
            u.name AS user_name, u.handle AS user_handle, u.avatar AS user_avatar
            FROM posts p LEFT JOIN users u ON p.user_id = u.id
            {where} ORDER BY p.created_at DESC LIMIT %s OFFSET %s""",
        params + [limit, offset]
    )
    return enrich_posts(posts, user["id"])


@router.get("/api/posts/mentions")
def get_mention_posts(limit: int = Query(20, le=50), user=Depends(get_current_user)):
    mention_rows = query("SELECT post_id FROM post_mentions WHERE mentioned_user_id = %s", (user["id"],))
    if not mention_rows:
        return []
    post_ids = [r["post_id"] for r in mention_rows]
    id_list = ",".join(str(i) for i in post_ids)
    posts = query(
        f"""SELECT p.id, p.user_id, p.image_url, p.media_type, p.caption, p.created_at,
            u.name AS user_name, u.handle AS user_handle, u.avatar AS user_avatar
            FROM posts p LEFT JOIN users u ON p.user_id = u.id
            WHERE p.id IN ({id_list}) ORDER BY p.created_at DESC LIMIT %s""",
        [limit]
    )
    return enrich_posts(posts, user["id"])


class CreatePostBody(BaseModel):
    imageUrl: str
    mediaType: Optional[str] = None
    caption: Optional[str] = None


@router.post("/api/posts")
def create_post(body: CreatePostBody, user=Depends(get_current_user)):
    if user["role"] != "player":
        raise HTTPException(status_code=403, detail="Only players can post")
    if not body.imageUrl:
        raise HTTPException(status_code=400, detail="imageUrl is required")

    media_type = "clip" if body.mediaType == "clip" else ("stream" if body.mediaType == "stream" else "image")
    caption = body.caption.strip() if body.caption else None
    mentions = extract_mentions(caption)
    is_stream = media_type == "stream"

    if not is_stream:
        current_silver = user.get("silver_coins") or 0
        if current_silver < POST_COST_SILVER:
            raise HTTPException(
                status_code=400,
                detail=f"You need {POST_COST_SILVER} Silver Coins to post. You have {current_silver}."
            )

    def txn(cur):
        if not is_stream:
            cur.execute(
                "UPDATE users SET silver_coins = silver_coins - %s WHERE id = %s AND silver_coins >= %s RETURNING silver_coins",
                (POST_COST_SILVER, user["id"], POST_COST_SILVER)
            )
            if not cur.fetchone():
                raise HTTPException(status_code=400, detail="Insufficient silver coins")
        cur.execute(
            "INSERT INTO posts (user_id, image_url, media_type, caption) VALUES (%s,%s,%s,%s) RETURNING id",
            (user["id"], body.imageUrl.strip(), media_type, caption)
        )
        new_post = cur.fetchone()
        post_id = new_post["id"] if hasattr(new_post, "__getitem__") else new_post[0]
        if mentions:
            cur.execute(
                "SELECT id FROM users WHERE LOWER(handle) = ANY(%s)",
                (mentions,)
            )
            mentioned = cur.fetchall()
            for m in mentioned:
                uid = m["id"] if hasattr(m, "__getitem__") else m[0]
                if uid != user["id"]:
                    try:
                        cur.execute(
                            "INSERT INTO post_mentions (post_id, mentioned_user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                            (post_id, uid)
                        )
                    except Exception:
                        pass

    execute_transaction(txn)
    return {
        "success": True,
        "message": "Stream shared!" if is_stream else f"Post shared! {POST_COST_SILVER} Silver Coins deducted."
    }


@router.delete("/api/posts/{post_id}")
def delete_post(post_id: int, user=Depends(get_current_user)):
    post = query_one("SELECT user_id FROM posts WHERE id = %s", (post_id,))
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    if post["user_id"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to delete this post")
    execute("DELETE FROM post_mentions WHERE post_id = %s", (post_id,))
    execute("DELETE FROM post_comments WHERE post_id = %s", (post_id,))
    execute("DELETE FROM post_likes WHERE post_id = %s", (post_id,))
    execute("DELETE FROM posts WHERE id = %s", (post_id,))
    return {"success": True}


@router.post("/api/posts/{post_id}/like")
def toggle_like(post_id: int, user=Depends(get_current_user)):
    existing = query_one(
        "SELECT id FROM post_likes WHERE post_id = %s AND user_id = %s",
        (post_id, user["id"])
    )
    if existing:
        execute("DELETE FROM post_likes WHERE id = %s", (existing["id"],))
        return {"liked": False}
    else:
        execute("INSERT INTO post_likes (post_id, user_id) VALUES (%s,%s)", (post_id, user["id"]))
        return {"liked": True}


@router.get("/api/posts/{post_id}/comments")
def get_comments(post_id: int, user=Depends(get_current_user)):
    comments = query(
        """SELECT pc.id, pc.post_id, pc.user_id, pc.content, pc.created_at,
           u.name AS user_name, u.handle AS user_handle, u.avatar AS user_avatar
           FROM post_comments pc LEFT JOIN users u ON pc.user_id = u.id
           WHERE pc.post_id = %s ORDER BY pc.created_at""",
        (post_id,)
    )
    return comments


class CommentBody(BaseModel):
    content: str


@router.post("/api/posts/{post_id}/comments")
def add_comment(post_id: int, body: CommentBody, user=Depends(get_current_user)):
    if not body.content.strip():
        raise HTTPException(status_code=400, detail="Content is required")
    rows = execute(
        "INSERT INTO post_comments (post_id, user_id, content) VALUES (%s,%s,%s) RETURNING *",
        (post_id, user["id"], body.content.strip())
    )
    comment = rows[0] if rows else {}
    return {
        **comment,
        "userName": user["name"],
        "userHandle": user["handle"],
        "userAvatar": user.get("avatar"),
    }
