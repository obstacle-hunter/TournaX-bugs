from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from auth_utils import get_current_user
from db import query, query_one, execute
from datetime import datetime, timedelta

router = APIRouter()

PLAYER_RETENTION_DEFAULT = 3
HOST_RETENTION_DEFAULT = 1


def retention_cutoff(days: int) -> str:
    d = datetime.utcnow() - timedelta(days=days)
    return d.isoformat()


@router.post("/api/groups")
def create_group(body: dict, user=Depends(get_current_user)):
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Group name required")
    avatar = body.get("avatar") or ("🎮" if user["role"] == "host" else "⚔️")
    is_public = bool(body.get("isPublic"))

    if user["role"] == "host":
        existing = query("SELECT id FROM groups WHERE created_by = %s AND type = 'host'", (user["id"],))
        if existing:
            raise HTTPException(status_code=400, detail="You already have a group. Hosts can only create one group.")
        rows = execute(
            "INSERT INTO groups (name, avatar, type, created_by, max_members, message_retention_days, is_public) VALUES (%s,%s,'host',%s,NULL,%s,%s) RETURNING *",
            (name, avatar, user["id"], HOST_RETENTION_DEFAULT, is_public)
        )
    elif user["role"] == "player":
        existing = query("SELECT id FROM groups WHERE created_by = %s AND type = 'player'", (user["id"],))
        if len(existing) >= 5:
            raise HTTPException(status_code=400, detail="You have reached the maximum limit of 5 groups.")
        rows = execute(
            "INSERT INTO groups (name, avatar, type, created_by, max_members, message_retention_days, is_public) VALUES (%s,%s,'player',%s,10,%s,%s) RETURNING *",
            (name, avatar, user["id"], PLAYER_RETENTION_DEFAULT, is_public)
        )
    else:
        raise HTTPException(status_code=403, detail="Only players and hosts can create groups")

    group = rows[0] if rows else {}
    execute("INSERT INTO group_members (group_id, user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (group.get("id"), user["id"]))
    return group


@router.get("/api/groups")
def get_my_groups(user=Depends(get_current_user)):
    memberships = query("SELECT group_id FROM group_members WHERE user_id = %s", (user["id"],))
    result = []
    for m in memberships:
        group = query_one("SELECT * FROM groups WHERE id = %s", (m["group_id"],))
        if not group or group["type"] == "match":
            continue
        members = query("SELECT id FROM group_members WHERE group_id = %s", (group["id"],))
        cutoff = retention_cutoff(group.get("message_retention_days") or PLAYER_RETENTION_DEFAULT)
        msgs = query(
            "SELECT content, created_at FROM group_messages WHERE group_id = %s AND created_at >= %s ORDER BY created_at DESC",
            (group["id"], cutoff)
        )
        last = msgs[0] if msgs else None
        result.append({
            "id": group["id"],
            "name": group["name"],
            "avatar": group.get("avatar"),
            "type": group["type"],
            "createdBy": group["created_by"],
            "maxMembers": group.get("max_members"),
            "messageRetentionDays": group.get("message_retention_days"),
            "isPublic": group.get("is_public"),
            "memberCount": len(members),
            "lastMessage": last["content"] if last else "",
            "lastMessageAt": last["created_at"].isoformat() if last and last.get("created_at") else (group["created_at"].isoformat() if group.get("created_at") else ""),
        })
    return result


@router.get("/api/groups/discover")
def discover_groups(user=Depends(get_current_user)):
    groups = query("SELECT * FROM groups WHERE is_public = true AND type != 'match' ORDER BY created_at DESC LIMIT 50")
    result = []
    for g in groups:
        members = query("SELECT id FROM group_members WHERE group_id = %s", (g["id"],))
        my_membership = query_one("SELECT id FROM group_members WHERE group_id = %s AND user_id = %s", (g["id"], user["id"]))
        result.append({
            "id": g["id"], "name": g["name"], "avatar": g.get("avatar"),
            "type": g["type"], "createdBy": g["created_by"],
            "maxMembers": g.get("max_members"), "isPublic": g.get("is_public"),
            "memberCount": len(members),
            "isMember": bool(my_membership),
        })
    return result


@router.get("/api/groups/{group_id}")
def get_group(group_id: int, user=Depends(get_current_user)):
    group = query_one("SELECT * FROM groups WHERE id = %s", (group_id,))
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    members_rows = query(
        """SELECT gm.user_id, u.name, u.handle, u.avatar, u.role
           FROM group_members gm LEFT JOIN users u ON gm.user_id = u.id
           WHERE gm.group_id = %s""",
        (group_id,)
    )
    cutoff = retention_cutoff(group.get("message_retention_days") or PLAYER_RETENTION_DEFAULT)
    msgs = query(
        """SELECT gm.id, gm.group_id, gm.user_id, gm.content, gm.created_at,
           u.name AS sender_name, u.handle AS sender_handle, u.avatar AS sender_avatar
           FROM group_messages gm LEFT JOIN users u ON gm.user_id = u.id
           WHERE gm.group_id = %s AND gm.created_at >= %s
           ORDER BY gm.created_at""",
        (group_id, cutoff)
    )
    return {
        **group,
        "members": [
            {"userId": m["user_id"], "name": m["name"], "handle": m["handle"], "avatar": m["avatar"] or "🔥", "role": m["role"]}
            for m in members_rows
        ],
        "messages": [
            {**m, "createdAt": m["created_at"].isoformat() if m.get("created_at") else None,
             "senderName": m.get("sender_name"), "senderHandle": m.get("sender_handle"), "senderAvatar": m.get("sender_avatar")}
            for m in msgs
        ],
    }


@router.post("/api/groups/{group_id}/join")
def join_group(group_id: int, user=Depends(get_current_user)):
    group = query_one("SELECT * FROM groups WHERE id = %s", (group_id,))
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    existing = query_one("SELECT id FROM group_members WHERE group_id = %s AND user_id = %s", (group_id, user["id"]))
    if existing:
        return {"success": True, "message": "Already a member"}

    if not group.get("is_public"):
        pending = query_one(
            "SELECT id FROM group_join_requests WHERE group_id = %s AND user_id = %s AND status = 'pending'",
            (group_id, user["id"])
        )
        if pending:
            raise HTTPException(status_code=400, detail="Request already pending")
        execute(
            "INSERT INTO group_join_requests (group_id, user_id, status) VALUES (%s,%s,'pending') ON CONFLICT DO NOTHING",
            (group_id, user["id"])
        )
        return {"success": True, "requested": True, "message": "Join request sent"}

    max_members = group.get("max_members")
    if max_members:
        count_rows = query_one("SELECT COUNT(*)::int AS cnt FROM group_members WHERE group_id = %s", (group_id,))
        if count_rows and count_rows["cnt"] >= max_members:
            raise HTTPException(status_code=400, detail="Group is full")

    execute("INSERT INTO group_members (group_id, user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (group_id, user["id"]))
    return {"success": True}


@router.post("/api/groups/{group_id}/leave")
def leave_group(group_id: int, user=Depends(get_current_user)):
    group = query_one("SELECT * FROM groups WHERE id = %s", (group_id,))
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    if group["created_by"] == user["id"]:
        raise HTTPException(status_code=400, detail="Group creator cannot leave. Delete the group instead.")
    execute("DELETE FROM group_members WHERE group_id = %s AND user_id = %s", (group_id, user["id"]))
    return {"success": True}


class SendMessageBody(BaseModel):
    content: str


@router.post("/api/groups/{group_id}/messages")
async def send_group_message(group_id: int, body: SendMessageBody, user=Depends(get_current_user)):
    if not body.content.strip():
        raise HTTPException(status_code=400, detail="Content required")
    member = query_one("SELECT id FROM group_members WHERE group_id = %s AND user_id = %s", (group_id, user["id"]))
    if not member:
        raise HTTPException(status_code=403, detail="Not a member of this group")

    rows = execute(
        "INSERT INTO group_messages (group_id, user_id, content) VALUES (%s,%s,%s) RETURNING *",
        (group_id, user["id"], body.content.strip())
    )
    msg = rows[0] if rows else {}

    payload = {
        "id": msg.get("id"),
        "groupId": group_id,
        "userId": user["id"],
        "content": body.content.strip(),
        "createdAt": msg["created_at"].isoformat() if msg.get("created_at") else None,
        "senderName": user.get("name"),
        "senderHandle": user.get("handle"),
        "senderAvatar": user.get("avatar"),
    }

    try:
        from socket_mgr import sio
        await sio.emit("group:message", payload, room=f"group-{group_id}")
    except Exception:
        pass

    return payload


@router.get("/api/groups/{group_id}/join-requests")
def get_join_requests(group_id: int, user=Depends(get_current_user)):
    group = query_one("SELECT * FROM groups WHERE id = %s", (group_id,))
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    if group["created_by"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")
    requests = query(
        """SELECT gjr.id, gjr.user_id, gjr.status, gjr.created_at,
           u.name, u.handle, u.avatar
           FROM group_join_requests gjr LEFT JOIN users u ON gjr.user_id = u.id
           WHERE gjr.group_id = %s AND gjr.status = 'pending'""",
        (group_id,)
    )
    return requests


@router.post("/api/groups/{group_id}/join-requests/{req_id}/accept")
def accept_join_request(group_id: int, req_id: int, user=Depends(get_current_user)):
    group = query_one("SELECT * FROM groups WHERE id = %s", (group_id,))
    if not group or (group["created_by"] != user["id"] and user["role"] != "admin"):
        raise HTTPException(status_code=403, detail="Not authorized")
    req = query_one("SELECT * FROM group_join_requests WHERE id = %s AND group_id = %s", (req_id, group_id))
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    execute("UPDATE group_join_requests SET status = 'accepted' WHERE id = %s", (req_id,))
    execute("INSERT INTO group_members (group_id, user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (group_id, req["user_id"]))
    return {"success": True}


@router.post("/api/groups/{group_id}/join-requests/{req_id}/reject")
def reject_join_request(group_id: int, req_id: int, user=Depends(get_current_user)):
    group = query_one("SELECT * FROM groups WHERE id = %s", (group_id,))
    if not group or (group["created_by"] != user["id"] and user["role"] != "admin"):
        raise HTTPException(status_code=403, detail="Not authorized")
    execute("UPDATE group_join_requests SET status = 'rejected' WHERE id = %s", (req_id,))
    return {"success": True}


@router.delete("/api/groups/{group_id}")
def delete_group(group_id: int, user=Depends(get_current_user)):
    group = query_one("SELECT * FROM groups WHERE id = %s", (group_id,))
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    if group["created_by"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")
    execute("DELETE FROM group_messages WHERE group_id = %s", (group_id,))
    execute("DELETE FROM group_members WHERE group_id = %s", (group_id,))
    execute("DELETE FROM group_join_requests WHERE group_id = %s", (group_id,))
    execute("DELETE FROM groups WHERE id = %s", (group_id,))
    return {"success": True}


@router.get("/api/dm/conversations")
def get_conversations(user=Depends(get_current_user)):
    msgs = query(
        """SELECT DISTINCT ON (LEAST(from_user_id, to_user_id), GREATEST(from_user_id, to_user_id))
           m.from_user_id, m.to_user_id, m.content, m.created_at, m.read
           FROM messages m
           WHERE m.from_user_id = %s OR m.to_user_id = %s
           ORDER BY LEAST(from_user_id, to_user_id), GREATEST(from_user_id, to_user_id), m.created_at DESC""",
        (user["id"], user["id"])
    )
    result = []
    for m in msgs:
        other_id = m["to_user_id"] if m["from_user_id"] == user["id"] else m["from_user_id"]
        other = query_one("SELECT id, name, handle, avatar, role FROM users WHERE id = %s", (other_id,))
        unread = query_one(
            "SELECT COUNT(*)::int AS cnt FROM messages WHERE from_user_id = %s AND to_user_id = %s AND read = false",
            (other_id, user["id"])
        )
        result.append({
            "userId": other_id,
            "name": other["name"] if other else None,
            "handle": other["handle"] if other else None,
            "avatar": (other["avatar"] if other else None) or "🔥",
            "role": other["role"] if other else None,
            "lastMessage": m["content"],
            "lastMessageAt": m["created_at"].isoformat() if m.get("created_at") else None,
            "unreadCount": unread["cnt"] if unread else 0,
        })
    return result


@router.get("/api/dm/{other_user_id}")
def get_dm_messages(other_user_id: int, user=Depends(get_current_user)):
    msgs = query(
        """SELECT * FROM messages
           WHERE (from_user_id = %s AND to_user_id = %s)
              OR (from_user_id = %s AND to_user_id = %s)
           ORDER BY created_at""",
        (user["id"], other_user_id, other_user_id, user["id"])
    )
    execute(
        "UPDATE messages SET read = true WHERE from_user_id = %s AND to_user_id = %s",
        (other_user_id, user["id"])
    )
    return [
        {**m, "createdAt": m["created_at"].isoformat() if m.get("created_at") else None,
         "reactions": m.get("reactions") or {}}
        for m in msgs
    ]


class DmReactionBody(BaseModel):
    emoji: str


@router.post("/api/dm/{message_id}/react")
def react_to_dm(message_id: int, body: DmReactionBody, user=Depends(get_current_user)):
    import json
    msg = query_one("SELECT * FROM messages WHERE id = %s", (message_id,))
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found")
    if msg["from_user_id"] != user["id"] and msg["to_user_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Not authorized")
    reactions = msg.get("reactions") or {}
    if isinstance(reactions, str):
        reactions = json.loads(reactions)
    emoji = body.emoji
    if emoji in reactions:
        del reactions[emoji]
    else:
        reactions[emoji] = True
    execute(
        "UPDATE messages SET reactions = %s WHERE id = %s",
        (json.dumps(reactions), message_id)
    )
    return {"reactions": reactions}


@router.get("/api/groups/by-host/{host_id}")
def get_group_by_host(host_id: int, user=Depends(get_current_user)):
    group = query_one("SELECT * FROM groups WHERE type = 'match' AND created_by = %s LIMIT 1", (host_id,))
    if not group:
        group = query_one("SELECT * FROM groups WHERE created_by = %s ORDER BY created_at DESC LIMIT 1", (host_id,))
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    members = query("SELECT id FROM group_members WHERE group_id = %s", (group["id"],))
    return {
        "id": group["id"], "name": group["name"], "avatar": group.get("avatar"),
        "type": group["type"], "createdBy": group["created_by"],
        "memberCount": len(members), "isPublic": group.get("is_public"),
    }


@router.get("/api/groups/{group_id}/messages")
def get_group_messages(group_id: int, user=Depends(get_current_user)):
    group = query_one("SELECT * FROM groups WHERE id = %s", (group_id,))
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    cutoff = retention_cutoff(group.get("message_retention_days") or PLAYER_RETENTION_DEFAULT)
    msgs = query(
        """SELECT gm.id, gm.group_id, gm.user_id, gm.content, gm.created_at,
           u.name AS sender_name, u.handle AS sender_handle, u.avatar AS sender_avatar
           FROM group_messages gm LEFT JOIN users u ON gm.user_id = u.id
           WHERE gm.group_id = %s AND gm.created_at >= %s
           ORDER BY gm.created_at""",
        (group_id, cutoff)
    )
    return [
        {**m, "createdAt": m["created_at"].isoformat() if m.get("created_at") else None,
         "senderName": m.get("sender_name"), "senderHandle": m.get("sender_handle"),
         "senderAvatar": m.get("sender_avatar")}
        for m in msgs
    ]


@router.get("/api/groups/{group_id}/members")
def get_group_members(group_id: int, user=Depends(get_current_user)):
    group = query_one("SELECT id FROM groups WHERE id = %s", (group_id,))
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    members = query(
        """SELECT gm.user_id, u.name, u.handle, u.avatar, u.role
           FROM group_members gm LEFT JOIN users u ON gm.user_id = u.id
           WHERE gm.group_id = %s""",
        (group_id,)
    )
    return [
        {"userId": m["user_id"], "name": m["name"], "handle": m["handle"],
         "avatar": m["avatar"] or "🔥", "role": m["role"]}
        for m in members
    ]


@router.delete("/api/groups/{group_id}/members/{member_id}")
def remove_group_member(group_id: int, member_id: int, user=Depends(get_current_user)):
    group = query_one("SELECT * FROM groups WHERE id = %s", (group_id,))
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    if group["created_by"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")
    execute("DELETE FROM group_members WHERE group_id = %s AND user_id = %s", (group_id, member_id))
    return {"success": True}


@router.patch("/api/groups/{group_id}/settings")
def update_group_settings(group_id: int, body: dict, user=Depends(get_current_user)):
    group = query_one("SELECT * FROM groups WHERE id = %s", (group_id,))
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    if group["created_by"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")
    allowed = {"name", "avatar", "is_public", "max_members", "message_retention_days"}
    updates = []
    params = []
    for k, v in body.items():
        col = k
        if k == "isPublic":
            col = "is_public"
        elif k == "maxMembers":
            col = "max_members"
        elif k == "messageRetentionDays":
            col = "message_retention_days"
        if col in allowed:
            updates.append(f"{col} = %s")
            params.append(v)
    if not updates:
        raise HTTPException(status_code=400, detail="Nothing to update")
    params.append(group_id)
    execute(f"UPDATE groups SET {', '.join(updates)} WHERE id = %s", params)
    return {"success": True}


@router.get("/api/groups/{group_id}/requests")
def get_group_requests(group_id: int, user=Depends(get_current_user)):
    group = query_one("SELECT * FROM groups WHERE id = %s", (group_id,))
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    reqs = query(
        "SELECT gjr.*, u.name, u.handle, u.avatar FROM group_join_requests gjr LEFT JOIN users u ON gjr.user_id = u.id WHERE gjr.group_id = %s AND gjr.status = 'pending'",
        (group_id,)
    )
    return [
        {"id": r["id"], "userId": r["user_id"], "groupId": r["group_id"], "status": r["status"],
         "createdAt": r["created_at"].isoformat() if r.get("created_at") else None,
         "name": r.get("name"), "handle": r.get("handle"), "avatar": r.get("avatar") or "🔥"}
        for r in reqs
    ]


@router.post("/api/groups/{group_id}/requests/{req_id}")
def handle_group_request(group_id: int, req_id: int, body: dict, user=Depends(get_current_user)):
    group = query_one("SELECT * FROM groups WHERE id = %s", (group_id,))
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    if group["created_by"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")
    action = body.get("action")
    req = query_one("SELECT * FROM group_join_requests WHERE id = %s AND group_id = %s", (req_id, group_id))
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if action == "accept":
        execute("UPDATE group_join_requests SET status = 'accepted' WHERE id = %s", (req_id,))
        execute("INSERT INTO group_members (group_id, user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (group_id, req["user_id"]))
    elif action == "reject":
        execute("UPDATE group_join_requests SET status = 'rejected' WHERE id = %s", (req_id,))
    else:
        raise HTTPException(status_code=400, detail="action must be 'accept' or 'reject'")
    return {"success": True}


@router.get("/api/notifications")
def get_notifications(user=Depends(get_current_user)):
    notifications = query(
        "SELECT * FROM notifications WHERE user_id = %s ORDER BY created_at DESC LIMIT 50",
        (user["id"],)
    )
    return [
        {**n, "createdAt": n["created_at"].isoformat() if n.get("created_at") else None}
        for n in notifications
    ]
