import json
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, List
from auth_utils import get_current_user
from db import query, query_one, execute
from notify import notify

router = APIRouter()


def can_chat(role1: str, role2: str) -> bool:
    allowed = {
        ("player", "player"), ("player", "host"), ("host", "player"),
        ("player", "admin"), ("admin", "player"), ("host", "admin"), ("admin", "host"),
        ("admin", "admin"), ("host", "host"),
    }
    return (role1, role2) in allowed


def get_host_ratings(host_ids: list) -> dict:
    if not host_ids:
        return {}
    id_list = ",".join(str(i) for i in host_ids)
    rows = query(
        f"""SELECT host_id, AVG(rating)::float AS avg_rating, COUNT(*)::int AS count
            FROM host_reviews WHERE host_id IN ({id_list}) GROUP BY host_id"""
    )
    return {r["host_id"]: {"avg": round(r["avg_rating"], 2), "count": r["count"]} for r in rows}


@router.get("/api/users")
def get_users(
    role: Optional[str] = Query(None),
    limit: int = Query(50, le=200),
    offset: int = Query(0),
    search: Optional[str] = Query(None),
    user=Depends(get_current_user),
):
    conds = []
    params = []
    if role:
        conds.append("role = %s")
        params.append(role)
    if search:
        conds.append("(LOWER(name) LIKE %s OR LOWER(handle) LIKE %s)")
        params.extend([f"%{search.lower()}%", f"%{search.lower()}%"])
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    users = query(
        f"SELECT id,name,handle,avatar,role,game,status,trust_score,trust_tier,elo,elo_tier FROM users {where} LIMIT %s OFFSET %s",
        params + [limit, offset]
    )
    return [{"id": u["id"], "name": u["name"], "handle": u["handle"], "avatar": u["avatar"] or "🔥",
             "role": u["role"], "game": u["game"], "status": u["status"],
             "trustScore": u.get("trust_score"), "trustTier": u.get("trust_tier"),
             "elo": u.get("elo"), "eloTier": u.get("elo_tier")} for u in users]


@router.get("/api/users/explore")
def explore_users(
    type_: Optional[str] = Query(None, alias="type"),
    game: Optional[str] = Query(None),
    is_lft: Optional[str] = Query(None, alias="isLft"),
    user=Depends(get_current_user),
):
    if type_ == "hosts":
        conds = ["role = 'host'", "status = 'active'"]
        params = []
        if game and game != "all":
            conds.append("game = %s")
            params.append(game)
        where = "WHERE " + " AND ".join(conds)
        hosts = query(
            f"SELECT id, name, handle, avatar, game, followers_count, host_rating_avg, host_rating_count, host_badge, recommended, trust_score, trust_tier FROM users {where} ORDER BY recommended DESC NULLS LAST, host_rating_avg DESC NULLS LAST LIMIT 50",
            params
        )
        return [
            {"id": h["id"], "name": h["name"], "handle": h["handle"], "avatar": h["avatar"] or "🔥",
             "game": h["game"], "followersCount": h.get("followers_count") or 0,
             "hostRatingAvg": float(h.get("host_rating_avg") or 0), "hostRatingCount": h.get("host_rating_count") or 0,
             "hostBadge": h.get("host_badge") or "New Host", "recommended": h.get("recommended"),
             "trustScore": h.get("trust_score"), "trustTier": h.get("trust_tier")}
            for h in hosts
        ]
    else:
        conds = ["role = 'player'", "status = 'active'", "profile_setup = true"]
        params = []
        if game and game != "all":
            conds.append("game = %s")
            params.append(game)
        if is_lft == "true":
            conds.append("is_lft = true")
        where = "WHERE " + " AND ".join(conds)
        players = query(
            f"SELECT id, name, handle, avatar, game, trust_score, trust_tier, elo, elo_tier, is_lft, lft_role, tournament_wins FROM users {where} ORDER BY trust_score DESC NULLS LAST LIMIT 50",
            params
        )
        return [
            {"id": p["id"], "name": p["name"], "handle": p["handle"], "avatar": p["avatar"] or "🔥",
             "game": p["game"], "trustScore": p.get("trust_score"), "trustTier": p.get("trust_tier"),
             "elo": p.get("elo"), "eloTier": p.get("elo_tier"), "isLft": p.get("is_lft"),
             "lftRole": p.get("lft_role"), "tournamentWins": p.get("tournament_wins") or 0}
            for p in players
        ]


@router.patch("/api/users/me/profile")
def update_profile(body: dict, user=Depends(get_current_user)):
    allowed_fields = {
        "bio", "instagram", "discord", "x", "youtube", "twitch",
        "ingame_role", "profile_color", "is_lft", "lft_role",
        "state", "city", "is_esports_player",
    }
    updates = []
    params = []
    for k, v in body.items():
        col = k
        if k == "ingameRole":
            col = "ingame_role"
        elif k == "profileColor":
            col = "profile_color"
        elif k == "isLft":
            col = "is_lft"
        elif k == "lftRole":
            col = "lft_role"
        elif k == "isEsportsPlayer":
            col = "is_esports_player"
        if col in allowed_fields:
            updates.append(f"{col} = %s")
            params.append(v)
    if not updates:
        raise HTTPException(status_code=400, detail="Nothing to update")
    params.append(user["id"])
    rows = execute(f"UPDATE users SET {', '.join(updates)} WHERE id = %s RETURNING *", params)
    return rows[0] if rows else {}


@router.get("/api/users/me/notifications")
def get_my_notifications(user=Depends(get_current_user)):
    notifs = query(
        "SELECT * FROM notifications WHERE user_id = %s ORDER BY created_at DESC LIMIT 50",
        (user["id"],)
    )
    return [
        {**n, "createdAt": n["created_at"].isoformat() if n.get("created_at") else None}
        for n in notifs
    ]


class SquadMemberBody(BaseModel):
    name: str
    uid: Optional[str] = None
    ign: Optional[str] = None
    game: Optional[str] = None
    role: Optional[str] = None
    isIgl: Optional[bool] = False
    isBackup: Optional[bool] = False
    linkedUserId: Optional[int] = None


@router.post("/api/users/me/squad")
def add_squad_member(body: SquadMemberBody, user=Depends(get_current_user)):
    count = query_one("SELECT COUNT(*)::int AS cnt FROM squad_members WHERE user_id = %s", (user["id"],))
    if count and count["cnt"] >= 10:
        raise HTTPException(status_code=400, detail="Squad limit is 10 members")
    rows = execute(
        "INSERT INTO squad_members (user_id, name, uid, ign, game, role, is_igl, is_backup, linked_user_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (user["id"], body.name, body.uid, body.ign, body.game, body.role, body.isIgl, body.isBackup, body.linkedUserId)
    )
    return rows[0] if rows else {}


@router.delete("/api/users/me/squad/{member_id}")
def remove_squad_member(member_id: int, user=Depends(get_current_user)):
    execute("DELETE FROM squad_members WHERE id = %s AND user_id = %s", (member_id, user["id"]))
    return {"success": True}


class EsportsStatsBody(BaseModel):
    game: str
    stats: dict


@router.post("/api/users/me/esports-stats")
def upsert_esports_stats(body: EsportsStatsBody, user=Depends(get_current_user)):
    execute(
        """INSERT INTO esports_stats (user_id, game, stats) VALUES (%s,%s,%s)
           ON CONFLICT (user_id, game) DO UPDATE SET stats = %s""",
        (user["id"], body.game, json.dumps(body.stats), json.dumps(body.stats))
    )
    return {"success": True}


@router.post("/api/messages")
async def send_message(body: dict, user=Depends(get_current_user)):
    to_user_id = body.get("toUserId")
    content = (body.get("content") or "").strip()
    if not to_user_id or not content:
        raise HTTPException(status_code=400, detail="toUserId and content required")

    target = query_one("SELECT * FROM users WHERE id = %s", (int(to_user_id),))
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if not can_chat(user["role"], target["role"]):
        raise HTTPException(status_code=403, detail="You are not allowed to message this user")
    if user["id"] == target["id"]:
        raise HTTPException(status_code=400, detail="Cannot message yourself")

    existing_req = query(
        """SELECT * FROM message_requests WHERE
           (from_user_id = %s AND to_user_id = %s) OR (from_user_id = %s AND to_user_id = %s)""",
        (user["id"], target["id"], target["id"], user["id"])
    )
    req_ = existing_req[0] if existing_req else None
    if req_ and req_["status"] == "declined":
        raise HTTPException(status_code=403, detail="This user has declined your message request")
    if req_ and req_["status"] == "pending" and req_["from_user_id"] == user["id"]:
        raise HTTPException(status_code=403, detail="Your message request is still pending")

    existing_msgs = query(
        """SELECT id FROM messages WHERE
           (from_user_id = %s AND to_user_id = %s) OR (from_user_id = %s AND to_user_id = %s) LIMIT 1""",
        (user["id"], target["id"], target["id"], user["id"])
    )

    if not req_ and not existing_msgs:
        execute(
            "INSERT INTO message_requests (from_user_id, to_user_id, first_message, status) VALUES (%s,%s,%s,'pending')",
            (user["id"], target["id"], content)
        )
        return {"success": True, "isRequest": True}

    rows = execute(
        "INSERT INTO messages (from_user_id, to_user_id, content) VALUES (%s,%s,%s) RETURNING *",
        (user["id"], target["id"], content)
    )
    saved = rows[0] if rows else {}

    payload = {
        "id": saved.get("id"), "fromUserId": user["id"], "toUserId": target["id"],
        "content": content, "createdAt": saved["created_at"].isoformat() if saved.get("created_at") else None,
        "read": False, "reactions": {},
    }
    try:
        from socket_mgr import sio
        await sio.emit("dm:message", payload, room=f"user-{target['id']}")
        await sio.emit("dm:message", payload, room=f"user-{user['id']}")
    except Exception:
        pass

    return {"success": True, "isRequest": False}


@router.get("/api/message-requests")
def get_message_requests(user=Depends(get_current_user)):
    incoming = query(
        "SELECT * FROM message_requests WHERE to_user_id = %s AND status = 'pending'",
        (user["id"],)
    )
    result = []
    for r in incoming:
        sender = query_one("SELECT name, handle, avatar, role FROM users WHERE id = %s", (r["from_user_id"],))
        result.append({
            "id": r["id"], "fromUserId": r["from_user_id"], "firstMessage": r["first_message"],
            "createdAt": r["created_at"].isoformat() if r.get("created_at") else None,
            "sender": sender,
        })
    return result


@router.get("/api/message-requests/sent")
def get_sent_message_requests(user=Depends(get_current_user)):
    sent = query("SELECT * FROM message_requests WHERE from_user_id = %s", (user["id"],))
    result = []
    for r in sent:
        recipient = query_one("SELECT name, handle, avatar, role FROM users WHERE id = %s", (r["to_user_id"],))
        result.append({
            "id": r["id"], "toUserId": r["to_user_id"], "firstMessage": r["first_message"],
            "status": r["status"], "createdAt": r["created_at"].isoformat() if r.get("created_at") else None,
            "recipient": recipient,
        })
    return result


@router.post("/api/message-requests/{from_user_id}/accept")
async def accept_message_request(from_user_id: int, user=Depends(get_current_user)):
    req = query_one(
        "SELECT * FROM message_requests WHERE from_user_id = %s AND to_user_id = %s AND status = 'pending'",
        (from_user_id, user["id"])
    )
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    execute("UPDATE message_requests SET status = 'accepted' WHERE id = %s", (req["id"],))
    rows = execute(
        "INSERT INTO messages (from_user_id, to_user_id, content) VALUES (%s,%s,%s) RETURNING *",
        (from_user_id, user["id"], req["first_message"])
    )
    saved = rows[0] if rows else {}
    payload = {
        "id": saved.get("id"), "fromUserId": from_user_id, "toUserId": user["id"],
        "content": req["first_message"],
        "createdAt": saved["created_at"].isoformat() if saved.get("created_at") else None,
        "read": False, "reactions": {},
    }
    try:
        from socket_mgr import sio
        await sio.emit("dm:message", payload, room=f"user-{user['id']}")
        await sio.emit("dm:message", payload, room=f"user-{from_user_id}")
        await sio.emit("request:accepted", {"by": user["id"]}, room=f"user-{from_user_id}")
    except Exception:
        pass
    return {"success": True}


@router.delete("/api/message-requests/{from_user_id}")
def decline_message_request(from_user_id: int, user=Depends(get_current_user)):
    execute(
        "UPDATE message_requests SET status = 'declined' WHERE from_user_id = %s AND to_user_id = %s",
        (from_user_id, user["id"])
    )
    return {"success": True}


@router.post("/api/complaints")
def file_complaint(body: dict, user=Depends(get_current_user)):
    subject = body.get("subject")
    description = (body.get("description") or "").strip()
    if not subject or not description:
        raise HTTPException(status_code=400, detail="Subject and description required")
    execute(
        "INSERT INTO complaints (user_id, subject, description, host_handle, image_url) VALUES (%s,%s,%s,%s,%s)",
        (user["id"], subject, description, (body.get("hostHandle") or "").strip() or None, body.get("imageUrl"))
    )
    return {"success": True}


@router.get("/api/users/search")
def search_users(q: Optional[str] = Query(None), user=Depends(get_current_user)):
    if not q or len(q.strip()) < 1:
        return []
    search = f"%{q.lower().strip()}%"
    results = query(
        "SELECT id, name, handle, avatar, role FROM users WHERE (LOWER(name) LIKE %s OR LOWER(handle) LIKE %s) AND status = 'active' LIMIT 20",
        (search, search)
    )
    return [{"id": u["id"], "name": u["name"], "handle": u["handle"], "avatar": u["avatar"] or "🔥", "role": u["role"]} for u in results]


@router.get("/api/users/id/{user_id}")
def get_user_by_id(user_id: int, user=Depends(get_current_user)):
    u = query_one("SELECT id, name, handle, avatar, role, game FROM users WHERE id = %s", (user_id,))
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    return {"id": u["id"], "name": u["name"], "handle": u["handle"], "avatar": u["avatar"] or "🔥", "role": u["role"], "game": u.get("game")}


@router.post("/api/users/me/lft")
def update_lft(body: dict, user=Depends(get_current_user)):
    is_lft = bool(body.get("isLFT"))
    lft_role = (body.get("lftRole") or "").strip() or None
    execute("UPDATE users SET is_lft = %s, lft_role = %s WHERE id = %s", (is_lft, lft_role, user["id"]))
    return {"success": True}


@router.get("/api/users/me/squad-requests")
def get_squad_requests(user=Depends(get_current_user)):
    reqs = query(
        "SELECT sr.*, u.name AS from_name, u.handle AS from_handle, u.avatar AS from_avatar FROM squad_requests sr LEFT JOIN users u ON sr.from_user_id = u.id WHERE sr.to_user_id = %s AND sr.status = 'pending' ORDER BY sr.created_at DESC",
        (user["id"],)
    )
    return [
        {"id": r["id"], "fromUserId": r["from_user_id"], "toUserId": r["to_user_id"],
         "status": r["status"], "message": r.get("message"),
         "createdAt": r["created_at"].isoformat() if r.get("created_at") else None,
         "fromName": r.get("from_name"), "fromHandle": r.get("from_handle"), "fromAvatar": r.get("from_avatar") or "🔥"}
        for r in reqs
    ]


@router.get("/api/users/{handle}")
def get_user_profile(handle: str, user=Depends(get_current_user)):
    u = query_one("SELECT * FROM users WHERE handle = %s", (handle,))
    if not u:
        raise HTTPException(status_code=404, detail="User not found")

    follow = query_one(
        "SELECT id FROM follows WHERE follower_id = %s AND following_id = %s",
        (user["id"], u["id"])
    )

    hosted = query("SELECT * FROM matches WHERE host_id = %s", (u["id"],))
    upcoming = [m for m in hosted if m["status"] == "upcoming"]
    active = [m for m in hosted if m["status"] == "live"]

    rating_map = get_host_ratings([u["id"]])

    play_ids = []
    match_wins = 0
    if u["role"] == "player":
        parts = query("SELECT match_id, rank FROM match_participants WHERE user_id = %s", (u["id"],))
        play_ids = [p["match_id"] for p in parts]
        match_wins = sum(1 for p in parts if p["rank"] == 1)

    total_matches = len(play_ids) if u["role"] == "player" else len(hosted)
    win_rate = round((match_wins / total_matches) * 100) if total_matches > 0 else 0
    rating = rating_map.get(u["id"])

    def serialize_match(m):
        return {
            "id": m["id"], "code": m["code"], "game": m["game"], "mode": m["mode"],
            "teamSize": m["team_size"], "entryFee": float(m["entry_fee"] or 0),
            "showcasePrizePool": float(m["showcase_prize_pool"] or 0),
            "startTime": m["start_time"].isoformat() if m.get("start_time") else None,
            "status": m["status"], "slots": m["slots"], "filledSlots": m.get("filled_slots") or 0,
            "hostId": m["host_id"], "thumbnailImage": m.get("thumbnail_image"),
        }

    return {
        "id": u["id"], "name": u["name"], "handle": u["handle"], "avatar": u["avatar"] or "🔥",
        "role": u["role"], "game": u["game"],
        "followersCount": u.get("followers_count") or 0, "followingCount": u.get("following_count") or 0,
        "rating": rating, "matchesCount": total_matches, "matchWins": match_wins, "winRatePct": win_rate,
        "tournamentWins": u.get("tournament_wins") or 0,
        "isFollowing": bool(follow),
        "instagram": u.get("instagram"), "discord": u.get("discord"), "x": u.get("x"),
        "youtube": u.get("youtube"), "twitch": u.get("twitch"),
        "bio": u.get("bio"), "ingameRole": u.get("ingame_role"),
        "isEsportsPlayer": bool(u.get("is_esports_player")),
        "profileAnimation": u.get("profile_animation"), "profileColor": u.get("profile_color"),
        "equippedFrame": u.get("equipped_frame"), "equippedBadge": u.get("equipped_badge"),
        "equippedHandleColor": u.get("equipped_handle_color"),
        "trustScore": u.get("trust_score") or 500, "trustTier": u.get("trust_tier") or "Trusted",
        "elo": u.get("elo") or 1000, "eloTier": u.get("elo_tier") or "Bronze",
        "gameUid": u.get("game_uid"), "gameIgn": u.get("game_ign"),
        "hostRatingAvg": float(u.get("host_rating_avg") or 0), "hostRatingCount": u.get("host_rating_count") or 0,
        "hostBadge": u.get("host_badge") or "New Host",
        "paidMatchesPlayed": u.get("paid_matches_played") or 0,
        "isLFT": bool(u.get("is_lft")), "lftRole": u.get("lft_role"),
        "state": u.get("state"), "loginStreak": u.get("login_streak") or 0, "maxStreak": u.get("max_streak") or 0,
        "earlyBird": bool(u.get("early_bird")),
        "upcomingMatches": [serialize_match(m) for m in upcoming],
        "activeMatches": [serialize_match(m) for m in active],
    }


@router.get("/api/users/{handle}/reviews")
def get_user_reviews(handle: str, user=Depends(get_current_user)):
    u = query_one("SELECT id FROM users WHERE handle = %s", (handle,))
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    reviews = query(
        """SELECT hr.id, hr.rating, hr.comment, hr.created_at, hr.reviewer_id,
           u.name AS reviewer_name, u.handle AS reviewer_handle, u.avatar AS reviewer_avatar
           FROM host_reviews hr LEFT JOIN users u ON hr.reviewer_id = u.id
           WHERE hr.host_id = %s ORDER BY hr.created_at DESC LIMIT 50""",
        (u["id"],)
    )
    avg = sum(r["rating"] for r in reviews) / len(reviews) if reviews else None
    return {
        "reviews": [
            {"id": r["id"], "rating": r["rating"], "comment": r["comment"],
             "createdAt": r["created_at"].isoformat() if r.get("created_at") else None,
             "reviewerName": r["reviewer_name"], "reviewerHandle": r["reviewer_handle"], "reviewerAvatar": r["reviewer_avatar"]}
            for r in reviews
        ],
        "avgRating": avg,
        "count": len(reviews),
    }


@router.post("/api/users/{handle}/reviews")
def post_user_review(handle: str, body: dict, user=Depends(get_current_user)):
    rating = body.get("rating")
    match_id = body.get("matchId")
    if not rating or int(rating) < 1 or int(rating) > 5:
        raise HTTPException(status_code=400, detail="Rating must be 1-5")
    host = query_one("SELECT id FROM users WHERE handle = %s", (handle,))
    if not host:
        raise HTTPException(status_code=404, detail="Host not found")
    if host["id"] == user["id"]:
        raise HTTPException(status_code=400, detail="Cannot review yourself")
    cond = "AND match_id = %s" if match_id else ""
    params = [user["id"], host["id"]] + ([match_id] if match_id else [])
    existing = query(f"SELECT id FROM host_reviews WHERE reviewer_id = %s AND host_id = %s {cond}", params)
    if existing:
        raise HTTPException(status_code=400, detail="Already reviewed this host for this match")
    execute(
        "INSERT INTO host_reviews (match_id, reviewer_id, host_id, rating, comment) VALUES (%s,%s,%s,%s,%s)",
        (match_id or 0, user["id"], host["id"], int(rating), body.get("comment") or None)
    )
    return {"success": True}


@router.get("/api/users/{handle}/squad")
def get_user_squad(handle: str, user=Depends(get_current_user)):
    is_id = handle.isdigit()
    u = query_one("SELECT * FROM users WHERE id = %s" if is_id else "SELECT * FROM users WHERE handle = %s", (int(handle) if is_id else handle,))
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    squad = query("SELECT * FROM squad_members WHERE user_id = %s", (u["id"],))
    linked_ids = [s["linked_user_id"] for s in squad if s.get("linked_user_id")]
    linked_users = query("SELECT id, avatar, handle, name FROM users WHERE id = ANY(%s)", (linked_ids,)) if linked_ids else []
    linked_map = {lu["id"]: lu for lu in linked_users}
    return [
        {
            "id": s["id"], "name": s["name"], "uid": s.get("uid"), "ign": s.get("ign"),
            "game": s.get("game"), "role": s.get("role"), "isIgl": s.get("is_igl"),
            "isBackup": s.get("is_backup"), "linkedUserId": s.get("linked_user_id"),
            "linkedAvatar": linked_map.get(s.get("linked_user_id"), {}).get("avatar"),
            "linkedHandle": linked_map.get(s.get("linked_user_id"), {}).get("handle"),
            "linkedName": linked_map.get(s.get("linked_user_id"), {}).get("name"),
        }
        for s in squad
    ]


@router.get("/api/users/{handle}/esports-stats")
def get_esports_stats(handle: str, user=Depends(get_current_user)):
    is_id = handle.isdigit()
    u = query_one("SELECT id FROM users WHERE id = %s" if is_id else "SELECT id FROM users WHERE handle = %s", (int(handle) if is_id else handle,))
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    stats = query("SELECT game, stats FROM esports_stats WHERE user_id = %s", (u["id"],))
    return [{"game": s["game"], "stats": s["stats"]} for s in stats]


@router.get("/api/users/{handle}/h2h")
def head_to_head(handle: str, user=Depends(get_current_user)):
    them = query_one("SELECT * FROM users WHERE handle = %s", (handle,))
    if not them:
        raise HTTPException(status_code=404, detail="User not found")

    def build_stats(u: dict):
        row = query_one(
            "SELECT COUNT(*)::int AS total, COUNT(CASE WHEN rank=1 THEN 1 END)::int AS wins FROM match_participants WHERE user_id = %s",
            (u["id"],)
        )
        esports = query("SELECT * FROM esports_stats WHERE user_id = %s", (u["id"],))
        primary_game = u.get("game")
        primary_stats = next((e["stats"] for e in esports if e["game"] == primary_game), None) or {}
        if isinstance(primary_stats, str):
            primary_stats = json.loads(primary_stats)
        total = row["total"] if row else 0
        wins = row["wins"] if row else 0
        return {
            "id": u["id"], "name": u["name"], "handle": u["handle"], "avatar": u["avatar"] or "🔥",
            "game": u.get("game"), "tournamentWins": u.get("tournament_wins") or 0,
            "trustScore": u.get("trust_score") or 500, "trustTier": u.get("trust_tier") or "Trusted",
            "paidMatchesPlayed": u.get("paid_matches_played") or 0,
            "matchesPlayed": total, "matchWins": wins,
            "winRatePct": round((wins / total) * 100) if total else 0,
            "isEsportsPlayer": bool(u.get("is_esports_player")),
            "kd": primary_stats.get("kd"), "headshotPct": primary_stats.get("headshotPct"),
            "totalKills": primary_stats.get("totalKills"), "esportsWinRate": primary_stats.get("winRate"),
        }

    me_stats = build_stats(user)
    them_stats = build_stats(them)
    return {"me": me_stats, "them": them_stats}


@router.get("/api/users/{handle}/followers")
def get_followers(handle: str, user=Depends(get_current_user)):
    u = query_one("SELECT id FROM users WHERE handle = %s", (handle,))
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    follows = query("SELECT follower_id FROM follows WHERE following_id = %s", (u["id"],))
    if not follows:
        return []
    ids = [f["follower_id"] for f in follows]
    users = query("SELECT id, name, handle, avatar, role FROM users WHERE id = ANY(%s)", (ids,))
    return [{"id": u["id"], "name": u["name"], "handle": u["handle"], "avatar": u["avatar"] or "🔥", "role": u["role"]} for u in users]


@router.get("/api/users/{handle}/following")
def get_following(handle: str, user=Depends(get_current_user)):
    u = query_one("SELECT id FROM users WHERE handle = %s", (handle,))
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    follows = query("SELECT following_id FROM follows WHERE follower_id = %s", (u["id"],))
    if not follows:
        return []
    ids = [f["following_id"] for f in follows]
    users = query("SELECT id, name, handle, avatar, role FROM users WHERE id = ANY(%s)", (ids,))
    return [{"id": u["id"], "name": u["name"], "handle": u["handle"], "avatar": u["avatar"] or "🔥", "role": u["role"]} for u in users]


@router.post("/api/users/{handle}/follow")
def follow_user(handle: str, user=Depends(get_current_user)):
    target = query_one("SELECT * FROM users WHERE handle = %s", (handle,))
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    existing = query_one("SELECT id FROM follows WHERE follower_id = %s AND following_id = %s", (user["id"], target["id"]))
    if existing:
        return {"success": True}
    execute("INSERT INTO follows (follower_id, following_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (user["id"], target["id"]))
    execute("UPDATE users SET followers_count = followers_count + 1 WHERE id = %s", (target["id"],))
    execute("UPDATE users SET following_count = following_count + 1 WHERE id = %s", (user["id"],))
    try:
        notify(target["id"], "new_follower", f"👤 {user.get('name') or '@' + user.get('handle', '')} ne aapko follow kiya!", f"/profile/{user.get('handle')}")
    except Exception:
        pass
    return {"success": True}


@router.put("/api/users/me/squad-requests/{request_id}")
def respond_to_squad_request(request_id: int, body: dict, user=Depends(get_current_user)):
    action = body.get("action")
    req = query_one("SELECT * FROM squad_requests WHERE id = %s AND to_user_id = %s", (request_id, user["id"]))
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if action == "accept":
        execute("UPDATE squad_requests SET status = 'accepted' WHERE id = %s", (request_id,))
        try:
            notify(req["from_user_id"], "squad_request_accepted", f"@{user.get('handle')} accepted your squad request!", f"/profile/{user.get('handle')}")
        except Exception:
            pass
    elif action == "reject":
        execute("UPDATE squad_requests SET status = 'rejected' WHERE id = %s", (request_id,))
    else:
        raise HTTPException(status_code=400, detail="action must be 'accept' or 'reject'")
    return {"success": True}


@router.post("/api/users/{handle}/squad-request")
def send_squad_request(handle: str, body: dict, user=Depends(get_current_user)):
    target = query_one("SELECT * FROM users WHERE handle = %s", (handle,))
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target["id"] == user["id"]:
        raise HTTPException(status_code=400, detail="Cannot send squad request to yourself")
    existing = query_one(
        "SELECT id FROM squad_requests WHERE from_user_id = %s AND to_user_id = %s AND status = 'pending'",
        (user["id"], target["id"])
    )
    if existing:
        raise HTTPException(status_code=400, detail="Squad request already pending")
    execute(
        "INSERT INTO squad_requests (from_user_id, to_user_id, message, status) VALUES (%s,%s,%s,'pending')",
        (user["id"], target["id"], (body.get("message") or "").strip() or None)
    )
    try:
        notify(target["id"], "squad_request", f"@{user.get('handle')} wants to add you to their squad!", f"/profile/{user.get('handle')}")
    except Exception:
        pass
    return {"success": True}


@router.get("/api/users/{handle}/has-played-with")
def has_played_with(handle: str, user=Depends(get_current_user)):
    them = query_one("SELECT id FROM users WHERE handle = %s", (handle,))
    if not them:
        raise HTTPException(status_code=404, detail="User not found")
    my_matches = query("SELECT match_id FROM match_participants WHERE user_id = %s", (user["id"],))
    their_matches = query("SELECT match_id FROM match_participants WHERE user_id = %s", (them["id"],))
    my_ids = {m["match_id"] for m in my_matches}
    their_ids = {m["match_id"] for m in their_matches}
    shared = my_ids & their_ids
    return {"hasPlayedWith": len(shared) > 0, "sharedMatches": len(shared)}


@router.post("/api/users/{handle}/unfollow")
def unfollow_user(handle: str, user=Depends(get_current_user)):
    target = query_one("SELECT id FROM users WHERE handle = %s", (handle,))
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    execute("DELETE FROM follows WHERE follower_id = %s AND following_id = %s", (user["id"], target["id"]))
    execute("UPDATE users SET followers_count = GREATEST(0, followers_count - 1) WHERE id = %s", (target["id"],))
    execute("UPDATE users SET following_count = GREATEST(0, following_count - 1) WHERE id = %s", (user["id"],))
    return {"success": True}
