import json
import random
import string
import math
from datetime import datetime, date, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, List
from auth_utils import get_current_user, require_admin
from db import query, query_one, execute, execute_transaction
from notify import notify

router = APIRouter()


# ── Helpers ─────────────────────────────────────────────────────────────────

def generate_code() -> str:
    chars = string.ascii_uppercase + string.digits
    return "TX" + "".join(random.choices(chars, k=6))


def get_trust_tier(score: int) -> str:
    if score < 300: return "Risky"
    if score < 500: return "Beginner"
    if score < 700: return "Trusted"
    if score < 900: return "Veteran"
    return "Elite"


def get_host_badge(matches_hosted: int, avg_rating: float) -> str:
    if matches_hosted < 5: return "New Host"
    if avg_rating < 3: return "Flagged Host"
    if matches_hosted >= 50 and avg_rating >= 4.8: return "Elite Organizer"
    if matches_hosted >= 20 and avg_rating >= 4.5: return "Trusted Organizer"
    if matches_hosted >= 5 and avg_rating >= 4: return "Verified Organizer"
    return "New Host"


def calc_elo_change(rank: int, total_players: int) -> int:
    if total_players <= 1: return 0
    pct = rank / total_players
    if rank == 1: return 40
    if pct <= 0.1: return 25
    if pct <= 0.25: return 15
    if pct <= 0.5: return 5
    if rank == total_players: return -25
    return -10


def get_elo_tier(elo: int) -> str:
    if elo >= 2600: return "Pro"
    if elo >= 2200: return "Diamond"
    if elo >= 1800: return "Platinum"
    if elo >= 1400: return "Gold"
    if elo >= 1000: return "Silver"
    return "Bronze"


def serialize_match(match: dict, user_id: Optional[int] = None) -> dict:
    host = query_one("SELECT * FROM users WHERE id = %s", (match["host_id"],))
    is_following_host = False
    is_joined = False
    has_reviewed = False

    if user_id:
        follow = query_one("SELECT id FROM follows WHERE follower_id = %s AND following_id = %s", (user_id, match["host_id"]))
        is_following_host = bool(follow)
        participation = query_one("SELECT id FROM match_participants WHERE match_id = %s AND user_id = %s", (match["id"], user_id))
        is_joined = bool(participation)
        if match["status"] == "completed" and is_joined:
            existing_review = query_one("SELECT id FROM host_ratings WHERE match_id = %s AND rater_id = %s", (match["id"], user_id))
            has_reviewed = bool(existing_review)

    entry_fee = float(match.get("entry_fee") or 0)
    showcase_prize_pool = float(match.get("showcase_prize_pool") or 0)
    host_contribution = float(match.get("host_contribution") or 0)
    host_stake = float(match.get("host_stake") or 0)
    host_commission_percent = float(match.get("host_commission_percent") or 10)
    escrow_balance = float(match.get("escrow_balance") or 0)
    filled_slots = match.get("filled_slots") or 0

    entry_fee_pool = filled_slots * entry_fee
    host_percent = host_commission_percent / 100
    platform_percent = 0.05
    winners_percent = max(0.0, 1.0 - host_percent - platform_percent)
    live_prize_pool = entry_fee_pool * winners_percent + host_contribution
    host_cut = entry_fee_pool * host_percent
    platform_cut = entry_fee_pool * platform_percent
    total_pool = entry_fee_pool + host_contribution

    host_rating = float(host.get("host_rating_avg") or 0) if host else None
    host_review_count = host.get("host_rating_count") or 0 if host else 0

    reward_distribution = None
    if match.get("reward_distribution"):
        try:
            reward_distribution = json.loads(match["reward_distribution"])
        except Exception:
            pass

    result_screenshot_urls = []
    if match.get("result_screenshot_urls"):
        try:
            result_screenshot_urls = json.loads(match["result_screenshot_urls"])
        except Exception:
            pass

    custom_rules = []
    if match.get("custom_rules"):
        try:
            custom_rules = json.loads(match["custom_rules"])
        except Exception:
            pass

    start_time_val = match.get("start_time")
    start_time_str = start_time_val.isoformat() if hasattr(start_time_val, "isoformat") else str(start_time_val) if start_time_val else None

    screenshot_uploaded_at = match.get("screenshot_uploaded_at")
    prize_distributed_at = match.get("prize_distributed_at")

    result = {
        "id": match["id"],
        "code": match["code"],
        "game": match["game"],
        "mode": match["mode"],
        "category": match.get("category"),
        "map": match.get("map"),
        "isEsportsOnly": bool(match.get("is_esports_only")),
        "teamSize": match.get("team_size"),
        "entryFee": entry_fee,
        "showcasePrizePool": showcase_prize_pool,
        "hostContribution": host_contribution,
        "hostStake": host_stake,
        "hostCommissionPercent": host_commission_percent,
        "escrowBalance": escrow_balance,
        "escrowStatus": match.get("escrow_status") or "pending",
        "prizeDistributedAt": prize_distributed_at.isoformat() if hasattr(prize_distributed_at, "isoformat") else str(prize_distributed_at) if prize_distributed_at else None,
        "minTrustScore": match.get("min_trust_score") or 0,
        "livePrizePool": live_prize_pool,
        "hostCut": host_cut,
        "platformCut": platform_cut,
        "totalPool": total_pool,
        "winnersPercent": round(winners_percent * 100),
        "hostPercent": round(host_percent * 100),
        "startTime": start_time_str,
        "status": match["status"],
        "slots": match.get("slots"),
        "filledSlots": filled_slots,
        "hostId": match["host_id"],
        "hostHandle": host["handle"] if host else "@host",
        "hostName": host["name"] if host else "Host",
        "hostAvatar": host.get("avatar") if host else "🛡️",
        "hostFollowers": host.get("followers_count") or 0 if host else 0,
        "hostRating": host_rating,
        "hostReviewCount": host_review_count,
        "hostBadge": host.get("host_badge") or "New Host" if host else "New Host",
        "isFollowingHost": is_following_host,
        "isRecommended": not is_following_host and bool(host.get("recommended")) if host else False,
        "isJoined": is_joined,
        "roomReleased": bool(match.get("room_released")),
        "description": match.get("description"),
        "thumbnailImage": match.get("thumbnail_image"),
        "hasReviewed": has_reviewed,
        "rewardDistribution": reward_distribution,
        "resultScreenshotUrls": result_screenshot_urls,
        "screenshotUploadedAt": screenshot_uploaded_at.isoformat() if hasattr(screenshot_uploaded_at, "isoformat") else str(screenshot_uploaded_at) if screenshot_uploaded_at else None,
        "streamLink": match.get("stream_link"),
        "customRules": custom_rules,
        "groupId": match.get("group_id"),
    }

    if is_joined and match.get("room_released"):
        result["roomId"] = match.get("room_id")
        result["roomPassword"] = match.get("room_password")

    return result


# ── List Matches ─────────────────────────────────────────────────────────────

@router.get("/api/matches")
def list_matches(
    search: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    game: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    teamSize: Optional[int] = Query(None),
    map: Optional[str] = Query(None, alias="map"),
    paid: Optional[str] = Query(None),
    user=Depends(get_current_user),
):
    conds = []
    params = []

    if status and status != "all":
        conds.append("status = %s")
        params.append(status)

    if game:
        conds.append("LOWER(game) = LOWER(%s)")
        params.append(game)
    elif user.get("game") and user.get("role") == "player":
        conds.append("LOWER(game) = LOWER(%s)")
        params.append(user["game"])

    if category:
        conds.append("LOWER(category) = LOWER(%s)")
        params.append(category)
    if teamSize:
        conds.append("team_size = %s")
        params.append(teamSize)
    if map:
        conds.append("LOWER(map) = LOWER(%s)")
        params.append(map)
    if paid == "free":
        conds.append("entry_fee = '0'")
    elif paid == "paid":
        conds.append("CAST(entry_fee AS NUMERIC) > 0")
    if search:
        conds.append("(code ILIKE %s OR game ILIKE %s OR mode ILIKE %s OR category ILIKE %s)")
        pat = f"%{search}%"
        params += [pat, pat, pat, pat]

    if user.get("role") == "player":
        follows = query("SELECT following_id FROM follows WHERE follower_id = %s", (user["id"],))
        followed_ids = [f["following_id"] for f in follows]
        recommended = query("SELECT id FROM users WHERE role='host' AND recommended=true")
        recommended_ids = [r["id"] for r in recommended]
        allowed_ids = list(set(followed_ids + recommended_ids))
        if allowed_ids:
            id_list = ",".join(str(i) for i in allowed_ids)
            conds.append(f"host_id IN ({id_list})")

        if not user.get("is_esports_player"):
            conds.append("is_esports_only = false")

    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    matches = query(f"SELECT * FROM matches {where} ORDER BY created_at", params)
    return [serialize_match(m, user["id"]) for m in matches]


# ── Create Match ─────────────────────────────────────────────────────────────

class CreateMatchBody(BaseModel):
    game: Optional[str] = None
    mode: str
    teamSize: Optional[int] = 1
    entryFee: Optional[float] = 0
    slots: Optional[int] = 100
    startTime: str
    showcasePrizePool: Optional[float] = 0
    description: Optional[str] = None
    thumbnailImage: Optional[str] = None
    hostContribution: Optional[float] = 0
    hostStake: Optional[float] = 0
    minTrustScore: Optional[int] = 0
    category: Optional[str] = None
    map: Optional[str] = None
    rewardDistribution: Optional[dict] = None
    isEsportsOnly: Optional[bool] = False
    streamLink: Optional[str] = None
    customRules: Optional[list] = None


@router.post("/api/matches")
def create_match(body: CreateMatchBody, user=Depends(get_current_user)):
    if user["role"] not in ("host", "admin"):
        raise HTTPException(status_code=403, detail="Only hosts can create matches")

    resolved_game = body.game or user.get("game")
    if not resolved_game or not body.mode or not body.startTime:
        raise HTTPException(status_code=400, detail="game, mode, and startTime are required")

    team_size = int(body.teamSize or 1)
    slots = int(body.slots or 100)
    entry_fee = float(body.entryFee or 0)
    contribution = float(body.hostContribution or 0)
    host_stake = float(body.hostStake or contribution)
    min_trust = int(body.minTrustScore or 0)

    if not (1 <= team_size <= 100):
        raise HTTPException(status_code=400, detail="teamSize must be between 1 and 100")
    if not (2 <= slots <= 10000):
        raise HTTPException(status_code=400, detail="slots must be between 2 and 10000")
    if entry_fee < 0:
        raise HTTPException(status_code=400, detail="entryFee must be non-negative")
    if not (0 <= min_trust <= 1000):
        raise HTTPException(status_code=400, detail="minTrustScore must be between 0 and 1000")

    try:
        start_time = datetime.fromisoformat(body.startTime.replace("Z", "+00:00"))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid startTime")
    if start_time <= datetime.now(start_time.tzinfo):
        raise HTTPException(status_code=400, detail="startTime must be in the future")

    if host_stake > 0:
        host_balance = float(user.get("balance") or 0)
        if host_balance < host_stake:
            raise HTTPException(status_code=400, detail=f"Insufficient balance. You have {int(host_balance)} GC but tried to stake {int(host_stake)} GC.")

    code = generate_code()
    showcase = float(body.showcasePrizePool or 0)

    def txn(cur):
        if host_stake > 0:
            cur.execute("UPDATE users SET balance = balance - %s WHERE id = %s", (host_stake, user["id"]))
        cur.execute(
            """INSERT INTO matches (code, game, mode, team_size, entry_fee, slots, host_id, start_time, status,
               filled_slots, showcase_prize_pool, host_contribution, host_stake, escrow_balance,
               host_commission_percent, escrow_status, min_trust_score, room_released, description,
               thumbnail_image, category, map, reward_distribution, is_esports_only, stream_link, custom_rules)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'upcoming',0,%s,%s,%s,%s,'10',%s,%s,false,%s,%s,%s,%s,%s,%s,%s,%s)
               RETURNING *""",
            (code, resolved_game, body.mode, team_size, str(entry_fee), slots, user["id"],
             body.startTime, str(showcase), str(contribution), str(host_stake), str(host_stake),
             "locked" if host_stake > 0 else "pending",
             min_trust,
             body.description.strip() if body.description else None,
             body.thumbnailImage.strip() if body.thumbnailImage else None,
             body.category.strip() if body.category else None,
             body.map.strip() if body.map else None,
             json.dumps(body.rewardDistribution) if body.rewardDistribution else None,
             bool(body.isEsportsOnly),
             body.streamLink.strip() if body.streamLink else None,
             json.dumps(body.customRules) if body.customRules else None,
             )
        )
        match_row = cur.fetchone()
        match_id = match_row["id"]
        if host_stake > 0:
            cur.execute(
                "INSERT INTO match_escrow_transactions (match_id, user_id, type, amount) VALUES (%s,%s,'host_stake',%s)",
                (match_id, user["id"], str(host_stake))
            )
        return match_row

    match = execute_transaction(txn)
    if isinstance(match, dict):
        match_id = match["id"]
    else:
        match_id = match[0]
        match = query_one("SELECT * FROM matches WHERE id = %s", (match_id,))

    try:
        group_rows = execute(
            "INSERT INTO groups (name, avatar, type, created_by, max_members, message_retention_days, is_public) VALUES (%s,'🎮','match',%s,%s,3,false) RETURNING id",
            (f"Match {code}", user["id"], slots + 1)
        )
        if group_rows:
            group_id = group_rows[0]["id"]
            execute("INSERT INTO group_members (group_id, user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (group_id, user["id"]))
            execute("UPDATE matches SET group_id = %s WHERE id = %s", (group_id, match_id))
            match = query_one("SELECT * FROM matches WHERE id = %s", (match_id,))
    except Exception:
        pass

    try:
        from socket_mgr import sio
        import asyncio
        asyncio.get_event_loop().run_until_complete(sio.emit("match:new", {"id": match_id}))
    except Exception:
        pass

    serialized = serialize_match(match, user["id"])

    followers = query("SELECT follower_id FROM follows WHERE following_id = %s", (user["id"],))
    host_name = user.get("name") or f"@{user.get('handle')}"
    fee_text = f"Entry: {int(entry_fee)} GC" if entry_fee > 0 else "Free Entry"
    notif_msg = f"🎮 {host_name} ne ek naya match banaya! {resolved_game} · {fee_text} · Prize: {int(showcase)} GC"
    for f in followers:
        try:
            notify(f["follower_id"], "host_match_new", notif_msg, f"/matches/{match_id}")
        except Exception:
            pass

    return serialized


# ── Get Match ─────────────────────────────────────────────────────────────────

@router.get("/api/matches/{match_id}")
def get_match(match_id: int, user=Depends(get_current_user)):
    match = query_one("SELECT * FROM matches WHERE id = %s", (match_id,))
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    serialized = serialize_match(match, user["id"])
    if match["host_id"] == user["id"] or user["role"] == "admin":
        serialized["roomId"] = match.get("room_id")
        serialized["roomPassword"] = match.get("room_password")
    return serialized


# ── Delete Match ─────────────────────────────────────────────────────────────

@router.delete("/api/matches/{match_id}")
def delete_match(match_id: int, user=Depends(get_current_user)):
    match = query_one("SELECT * FROM matches WHERE id = %s", (match_id,))
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    if match["host_id"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Unauthorized")
    if match["status"] == "completed":
        raise HTTPException(status_code=400, detail="Cannot delete a completed match")

    entry_fee = float(match.get("entry_fee") or 0)
    team_size = match.get("team_size") or 1
    host_stake = float(match.get("host_stake") or 0)

    def txn(cur):
        cur.execute("SELECT * FROM match_participants WHERE match_id = %s", (match_id,))
        participants = cur.fetchall()
        refund = entry_fee * team_size
        for p in participants:
            uid = p["user_id"]
            cur.execute("UPDATE users SET balance = balance + %s WHERE id = %s", (refund, uid))
            if refund > 0:
                cur.execute(
                    "INSERT INTO match_escrow_transactions (match_id, user_id, type, amount) VALUES (%s,%s,'refund',%s)",
                    (match_id, uid, str(refund))
                )
        if host_stake > 0:
            cur.execute("UPDATE users SET balance = balance + %s WHERE id = %s", (host_stake, match["host_id"]))
            cur.execute(
                "INSERT INTO match_escrow_transactions (match_id, user_id, type, amount) VALUES (%s,%s,'refund',%s)",
                (match_id, match["host_id"], str(host_stake))
            )
        cur.execute("DELETE FROM match_players WHERE match_id = %s", (match_id,))
        cur.execute("DELETE FROM match_participants WHERE match_id = %s", (match_id,))
        cur.execute("DELETE FROM matches WHERE id = %s", (match_id,))

    execute_transaction(txn)

    try:
        from socket_mgr import sio
        import asyncio
        asyncio.get_event_loop().run_until_complete(sio.emit("match:deleted", {"id": match_id}))
    except Exception:
        pass

    return {"success": True, "message": "Match deleted and refunds processed"}


# ── Join Match ─────────────────────────────────────────────────────────────────

class JoinMatchBody(BaseModel):
    teamName: Optional[str] = None
    players: Optional[list] = None
    uid: Optional[str] = None


@router.post("/api/matches/{match_id}/join")
def join_match(match_id: int, body: JoinMatchBody, user=Depends(get_current_user)):
    match = query_one("SELECT * FROM matches WHERE id = %s", (match_id,))
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    if match["status"] != "upcoming":
        raise HTTPException(status_code=400, detail="Match is not joinable")

    min_trust = match.get("min_trust_score") or 0
    user_trust = user.get("trust_score") or 500
    if min_trust > user_trust:
        raise HTTPException(status_code=403, detail=f"This match requires {min_trust}+ Trust Score. Your score is {user_trust}.")

    existing = query_one("SELECT id FROM match_participants WHERE match_id = %s AND user_id = %s", (match_id, user["id"]))
    if existing:
        raise HTTPException(status_code=400, detail="Already joined")

    team_size = match.get("team_size") or 1
    players = body.players
    if team_size > 1:
        if not players or len(players) != team_size:
            raise HTTPException(status_code=400, detail=f"Provide exactly {team_size} players to join.")
        if any(not p.get("ign") or not p.get("uid") for p in players):
            raise HTTPException(status_code=400, detail="All players must have an IGN and UID.")

    entry_fee = float(match.get("entry_fee") or 0)
    total_fee = entry_fee * (team_size if team_size > 1 else 1)
    today = date.today().isoformat()

    submitted_uids = [str(p["uid"]).strip() for p in players] if players else ([str(body.uid or user.get("game_uid") or "").strip()] if (body.uid or user.get("game_uid")) else [])

    def txn(cur):
        if submitted_uids:
            cur.execute("SELECT uid FROM match_players WHERE match_id = %s", (match_id,))
            taken = {str(row["uid"]).strip() for row in cur.fetchall()}
            for uid in submitted_uids:
                if uid and uid in taken:
                    raise HTTPException(status_code=400, detail=f'UID "{uid}" is already registered in this match.')

        cur.execute(
            "UPDATE users SET balance = balance - %s WHERE id = %s AND balance >= %s RETURNING balance",
            (total_fee, user["id"], total_fee)
        )
        if not cur.fetchone():
            raise HTTPException(status_code=400, detail="Insufficient balance")

        cur.execute(
            f"""UPDATE matches SET filled_slots = filled_slots + {team_size},
                escrow_balance = escrow_balance + %s
                WHERE id = %s AND filled_slots + {team_size} <= slots
                RETURNING filled_slots""",
            (total_fee, match_id)
        )
        slot_result = cur.fetchone()
        if not slot_result:
            raise HTTPException(status_code=400, detail="Match is full")

        new_filled = slot_result["filled_slots"]
        team_number = math.ceil(new_filled / team_size)

        cur.execute(
            "INSERT INTO match_participants (match_id, user_id, team_name, team_number) VALUES (%s,%s,%s,%s) RETURNING id",
            (match_id, user["id"], body.teamName, team_number)
        )
        participant_id = cur.fetchone()["id"]

        player_list = players or [{"ign": user.get("name") or user.get("email"), "uid": user.get("game_uid") or f"user-{user['id']}"}]
        for i, pl in enumerate(player_list):
            cur.execute(
                "INSERT INTO match_players (participant_id, match_id, ign, uid, position) VALUES (%s,%s,%s,%s,%s)",
                (participant_id, match_id, pl["ign"], pl["uid"], i + 1)
            )

        if total_fee > 0:
            cur.execute(
                "INSERT INTO match_escrow_transactions (match_id, user_id, type, amount) VALUES (%s,%s,'entry_fee',%s)",
                (match_id, user["id"], str(total_fee))
            )

        cur.execute(
            "SELECT trust_score FROM users WHERE id = %s", (user["id"],)
        )
        current_trust = cur.fetchone()
        current_score = int(current_trust["trust_score"] or 500) if current_trust else 500
        new_score = max(0, min(1000, current_score + 10))
        cur.execute("UPDATE users SET trust_score = %s, trust_tier = %s WHERE id = %s",
                    (new_score, get_trust_tier(new_score), user["id"]))
        cur.execute("INSERT INTO trust_score_events (user_id, event_type, point_change, reason, match_id) VALUES (%s,'match_joined',10,'Joined a tournament match',%s)",
                    (user["id"], match_id))

        if total_fee > 0:
            new_score2 = max(0, min(1000, new_score + 30))
            cur.execute("UPDATE users SET trust_score = %s, trust_tier = %s WHERE id = %s",
                        (new_score2, get_trust_tier(new_score2), user["id"]))
            cur.execute("INSERT INTO trust_score_events (user_id, event_type, point_change, reason, match_id) VALUES (%s,'match_fee_paid',30,'Entry fee paid on time',%s)",
                        (user["id"], match_id))

            cur.execute(
                "UPDATE users SET paid_matches_played = paid_matches_played + 1 WHERE id = %s RETURNING paid_matches_played",
                (user["id"],)
            )
            paid_row = cur.fetchone()
            new_paid = paid_row["paid_matches_played"] if paid_row else 0

            cur.execute(
                f"""UPDATE users SET
                    daily_paid_matches = CASE WHEN daily_task_date = '{today}' THEN daily_paid_matches + 1 ELSE 1 END,
                    daily_wins = CASE WHEN daily_task_date = '{today}' THEN daily_wins ELSE 0 END,
                    daily_task_date = '{today}'
                    WHERE id = %s RETURNING daily_paid_matches""",
                (user["id"],)
            )
            daily_row = cur.fetchone()
            today_paid = daily_row["daily_paid_matches"] if daily_row else 0
            if today_paid == 3:
                cur.execute("UPDATE users SET silver_coins = silver_coins + 10 WHERE id = %s", (user["id"],))

            if new_paid == 5:
                cur.execute(
                    "SELECT * FROM referrals WHERE referred_id = %s AND completed = false",
                    (user["id"],)
                )
                referral = cur.fetchone()
                if referral:
                    cur.execute("UPDATE referrals SET completed=true, referrer_rewarded=true WHERE id = %s", (referral["id"],))
                    cur.execute("UPDATE users SET balance = balance + 3 WHERE id = %s", (referral["referrer_id"],))
                    from datetime import date, timedelta
                    bonus_until = (date.today() + timedelta(days=5)).isoformat()
                    cur.execute("UPDATE users SET referral_bonus_until = %s WHERE id = %s", (bonus_until, user["id"]))
        else:
            cur.execute(
                f"""UPDATE users SET
                    daily_wins = CASE WHEN daily_task_date = '{today}' THEN daily_wins + 1 ELSE 1 END,
                    daily_paid_matches = CASE WHEN daily_task_date = '{today}' THEN daily_paid_matches ELSE 0 END,
                    daily_task_date = '{today}'
                    WHERE id = %s RETURNING daily_wins""",
                (user["id"],)
            )
            daily_row = cur.fetchone()
            today_free = daily_row["daily_wins"] if daily_row else 0
            if today_free == 3:
                cur.execute("UPDATE users SET silver_coins = silver_coins + 10 WHERE id = %s", (user["id"],))

    execute_transaction(txn)

    if match.get("group_id"):
        execute("INSERT INTO group_members (group_id, user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (match["group_id"], user["id"]))

    try:
        from socket_mgr import sio
        import asyncio
        asyncio.get_event_loop().run_until_complete(sio.emit("match:updated", {"id": match_id}))
    except Exception:
        pass

    try:
        notify(match["host_id"], "match_join", f"A player joined your match {match['code']}! 🎮", f"/matches/{match_id}")
    except Exception:
        pass

    return {"success": True, "message": "Joined successfully! Check the Room tab for credentials.", "groupId": match.get("group_id")}


# ── Room credentials ──────────────────────────────────────────────────────────

class RoomBody(BaseModel):
    roomId: Optional[str] = None
    roomPassword: Optional[str] = None


@router.put("/api/matches/{match_id}/room")
def set_room(match_id: int, body: RoomBody, user=Depends(get_current_user)):
    match = query_one("SELECT * FROM matches WHERE id = %s", (match_id,))
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    if match["host_id"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Unauthorized")
    execute("UPDATE matches SET room_id = %s, room_password = %s, room_released = true WHERE id = %s",
            (body.roomId, body.roomPassword, match_id))
    participants = query("SELECT user_id FROM match_participants WHERE match_id = %s", (match_id,))
    room_label = match["code"] or f"Match #{match_id}"
    msg = f"🎮 Room is ready for \"{room_label}\"! Room ID: {body.roomId}"
    if body.roomPassword:
        msg += f" | Password: {body.roomPassword}"
    msg += " — Join now!"
    for p in participants:
        try:
            notify(p["user_id"], "room_ready", msg, f"/matches/{match_id}")
        except Exception:
            pass
    try:
        from socket_mgr import sio
        import asyncio
        asyncio.get_event_loop().run_until_complete(sio.emit("match:updated", {"id": match_id}))
    except Exception:
        pass
    return {"success": True, "message": "Room credentials updated"}


# ── Go Live ──────────────────────────────────────────────────────────────────

@router.post("/api/matches/{match_id}/go-live")
def go_live(match_id: int, user=Depends(get_current_user)):
    match = query_one("SELECT * FROM matches WHERE id = %s", (match_id,))
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    if match["host_id"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Unauthorized")
    execute("UPDATE matches SET status='live', escrow_status='locked' WHERE id = %s", (match_id,))
    try:
        from socket_mgr import sio
        import asyncio
        asyncio.get_event_loop().run_until_complete(sio.emit("match:updated", {"id": match_id}))
    except Exception:
        pass
    participants = query("SELECT user_id FROM match_participants WHERE match_id = %s", (match_id,))
    for p in participants:
        try:
            notify(p["user_id"], "match_live", f"Match {match['code']} has gone LIVE! 🔴 Get ready to play.", f"/matches/{match_id}")
        except Exception:
            pass
    return {"success": True, "message": "Match is now live"}


# ── Submit Result ─────────────────────────────────────────────────────────────

class ResultEntry(BaseModel):
    participantId: int
    rank: int
    reward: float
    kills: Optional[int] = None


class SubmitResultBody(BaseModel):
    results: List[ResultEntry]
    screenshotUrls: Optional[List[str]] = None


@router.post("/api/matches/{match_id}/submit-result")
def submit_result(match_id: int, body: SubmitResultBody, user=Depends(get_current_user)):
    match = query_one("SELECT * FROM matches WHERE id = %s", (match_id,))
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    if match["host_id"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Unauthorized")
    if match["status"] == "completed":
        raise HTTPException(status_code=400, detail="Result already submitted")
    if not body.results:
        raise HTTPException(status_code=400, detail="Results are required")
    if any(r.reward < 0 for r in body.results):
        raise HTTPException(status_code=400, detail="All reward values must be non-negative numbers")

    entry_fee_num = float(match.get("entry_fee") or 0)
    host_stake_num = float(match.get("host_stake") or 0)
    escrow_balance_num = float(match.get("escrow_balance") or 0)
    filled_slots = match.get("filled_slots") or 0
    entry_fee_pool = filled_slots * entry_fee_num
    host_percent = float(match.get("host_commission_percent") or 10) / 100
    platform_percent = 0.05
    max_winners_pool = max(0.0, entry_fee_pool - entry_fee_pool * host_percent - entry_fee_pool * platform_percent)
    host_cut = round(entry_fee_pool * host_percent, 2)
    platform_cut = round(entry_fee_pool * platform_percent, 2)
    total_reward = sum(r.reward for r in body.results)

    if total_reward > max_winners_pool + 0.01:
        raise HTTPException(status_code=400, detail=f"Total rewards ({total_reward} GC) exceed the winners pool ({round(max_winners_pool, 2)} GC)")
    if total_reward + host_cut + platform_cut + host_stake_num > escrow_balance_num + 0.01:
        raise HTTPException(status_code=400, detail="Escrow balance is not enough for this distribution")

    today = date.today().isoformat()
    total_players = filled_slots or len(body.results)

    def txn(cur):
        for r in body.results:
            cur.execute(
                "UPDATE match_participants SET rank=%s, reward=%s, kills=%s WHERE id=%s",
                (r.rank, str(r.reward), r.kills, r.participantId)
            )
            if r.reward > 0:
                cur.execute(
                    f"""UPDATE users SET
                        balance = balance + %s,
                        tournament_wins = tournament_wins + 1,
                        daily_tournament_wins = CASE WHEN daily_task_date = '{today}' THEN daily_tournament_wins + 1 ELSE 1 END,
                        daily_task_date = '{today}'
                        WHERE id = (SELECT user_id FROM match_participants WHERE id = %s)
                        RETURNING id, daily_tournament_wins""",
                    (r.reward, r.participantId)
                )
                win_row = cur.fetchone()
                if win_row:
                    cur.execute(
                        "INSERT INTO match_escrow_transactions (match_id, user_id, type, amount) VALUES (%s,%s,'prize_payout',%s)",
                        (match_id, win_row["id"], str(r.reward))
                    )
                    if win_row.get("daily_tournament_wins") == 5:
                        cur.execute("UPDATE users SET silver_coins = silver_coins + 10 WHERE id = %s", (win_row["id"],))

        cur.execute("SELECT user_id FROM match_participants WHERE match_id = %s", (match_id,))
        participants = cur.fetchall()
        for p in participants:
            cur.execute("SELECT trust_score FROM users WHERE id = %s", (p["user_id"],))
            ts_row = cur.fetchone()
            current = int(ts_row["trust_score"] or 500) if ts_row else 500
            new_score = max(0, min(1000, current + 50))
            cur.execute("UPDATE users SET trust_score = %s, trust_tier = %s WHERE id = %s",
                        (new_score, get_trust_tier(new_score), p["user_id"]))
            cur.execute("INSERT INTO trust_score_events (user_id, event_type, point_change, reason, match_id) VALUES (%s,'match_completed',50,'Completed match without dispute',%s)",
                        (p["user_id"], match_id))

        for r in body.results:
            cur.execute("SELECT user_id FROM match_participants WHERE id = %s", (r.participantId,))
            part_row = cur.fetchone()
            if not part_row:
                continue
            delta = calc_elo_change(r.rank, total_players)
            cur.execute(
                """UPDATE users SET
                   elo = GREATEST(0, elo + %s),
                   elo_tier = CASE
                     WHEN GREATEST(0, elo + %s) >= 2600 THEN 'Pro'
                     WHEN GREATEST(0, elo + %s) >= 2200 THEN 'Diamond'
                     WHEN GREATEST(0, elo + %s) >= 1800 THEN 'Platinum'
                     WHEN GREATEST(0, elo + %s) >= 1400 THEN 'Gold'
                     WHEN GREATEST(0, elo + %s) >= 1000 THEN 'Silver'
                     ELSE 'Bronze'
                   END
                   WHERE id = %s""",
                (delta, delta, delta, delta, delta, delta, part_row["user_id"])
            )

        if host_cut > 0:
            cur.execute("UPDATE users SET balance = balance + %s WHERE id = %s", (host_cut, match["host_id"]))
            cur.execute(
                "INSERT INTO host_earnings (host_id, match_id, match_code, amount) VALUES (%s,%s,%s,%s)",
                (match["host_id"], match_id, match["code"], str(host_cut))
            )
            cur.execute(
                "INSERT INTO match_escrow_transactions (match_id, user_id, type, amount) VALUES (%s,%s,'host_commission',%s)",
                (match_id, match["host_id"], str(host_cut))
            )

        if platform_cut > 0:
            cur.execute(
                "INSERT INTO platform_earnings (host_id, match_id, match_code, amount) VALUES (%s,%s,%s,%s)",
                (match["host_id"], match_id, match["code"], str(platform_cut))
            )
            cur.execute(
                "INSERT INTO match_escrow_transactions (match_id, type, amount) VALUES (%s,'platform_fee',%s)",
                (match_id, str(platform_cut))
            )

        if host_stake_num > 0:
            cur.execute("UPDATE users SET balance = balance + %s WHERE id = %s", (host_stake_num, match["host_id"]))
            cur.execute(
                "INSERT INTO match_escrow_transactions (match_id, user_id, type, amount) VALUES (%s,%s,'host_stake',%s)",
                (match_id, match["host_id"], str(host_stake_num))
            )

        screenshot_urls = json.dumps(body.screenshotUrls or [])
        now = datetime.utcnow()
        cur.execute(
            """UPDATE matches SET status='completed', result_screenshot_urls=%s,
               screenshot_uploaded_at=%s, escrow_balance='0', escrow_status='distributed', prize_distributed_at=%s
               WHERE id=%s""",
            (screenshot_urls, now if body.screenshotUrls else None, now, match_id)
        )

    execute_transaction(txn)

    participants = query("SELECT user_id, reward FROM match_participants WHERE match_id = %s", (match_id,))
    for p in participants:
        reward = float(p.get("reward") or 0)
        msg = (f"Match {match['code']} results are in! You won {reward} GC 🏆"
               if reward > 0
               else f"Match {match['code']} results are in. Better luck next time! 💪")
        try:
            notify(p["user_id"], "match_result", msg, f"/matches/{match_id}")
        except Exception:
            pass

    return {"success": True, "message": "Result submitted and rewards distributed!"}


# ── Get Players ──────────────────────────────────────────────────────────────

@router.get("/api/matches/{match_id}/players")
def get_players(match_id: int, user=Depends(get_current_user)):
    match = query_one("SELECT * FROM matches WHERE id = %s", (match_id,))
    can_see_full = match and (user["role"] == "admin" or user["id"] == match.get("host_id"))

    participants = query(
        "SELECT * FROM match_participants WHERE match_id = %s ORDER BY team_number",
        (match_id,)
    )
    result = []
    for p in participants:
        players = query("SELECT * FROM match_players WHERE participant_id = %s ORDER BY position", (p["id"],))
        user_info = query_one(
            "SELECT trust_score, trust_tier, name, avatar, handle FROM users WHERE id = %s",
            (p["user_id"],)
        )
        result.append({
            "id": p["id"],
            "userId": p["user_id"],
            "teamName": p.get("team_name"),
            "teamNumber": p.get("team_number"),
            "rank": p.get("rank"),
            "reward": float(p["reward"] or 0) if p.get("reward") else None,
            "trustScore": user_info["trust_score"] if user_info else 500,
            "trustTier": user_info["trust_tier"] if user_info else "Trusted",
            "userName": user_info["name"] if user_info else None,
            "userAvatar": user_info["avatar"] if user_info else None,
            "userHandle": user_info["handle"] if (user_info and can_see_full) else None,
            "players": [
                {
                    "ign": pl["ign"],
                    "uid": pl["uid"] if can_see_full else ("•" * max(0, len(str(pl["uid"] or "")) - 4) + str(pl["uid"] or "")[-4:]) if pl.get("uid") else "—",
                    "position": pl["position"],
                }
                for pl in players
            ],
            "kills": p.get("kills"),
        })
    return result


# ── Leaderboard update ───────────────────────────────────────────────────────

@router.put("/api/matches/{match_id}/leaderboard")
def update_leaderboard(match_id: int, body: dict, user=Depends(get_current_user)):
    entries = body.get("entries") or []
    if not entries:
        raise HTTPException(status_code=400, detail="entries array is required")
    match = query_one("SELECT * FROM matches WHERE id = %s", (match_id,))
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    if user["id"] != match["host_id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Only the host can update the leaderboard")
    for entry in entries:
        execute(
            "UPDATE match_participants SET kills=%s, rank=%s WHERE id=%s AND match_id=%s",
            (entry.get("kills"), entry.get("rank"), entry["participantId"], match_id)
        )
    try:
        from socket_mgr import sio
        import asyncio
        asyncio.get_event_loop().run_until_complete(sio.emit("match:leaderboard", {"matchId": match_id}))
    except Exception:
        pass
    return {"success": True}


# ── Kick participant ─────────────────────────────────────────────────────────

@router.delete("/api/matches/{match_id}/participants/{participant_id}")
def kick_participant(match_id: int, participant_id: int, user=Depends(get_current_user)):
    match = query_one("SELECT * FROM matches WHERE id = %s", (match_id,))
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    if user["id"] != match["host_id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Only the host can remove players")
    if match["status"] == "completed":
        raise HTTPException(status_code=400, detail="Cannot kick players from a completed match")

    participant = query_one("SELECT * FROM match_participants WHERE id=%s AND match_id=%s", (participant_id, match_id))
    if not participant:
        raise HTTPException(status_code=404, detail="Participant not found")

    entry_fee = float(match.get("entry_fee") or 0)
    team_size = match.get("team_size") or 1
    refund = entry_fee * team_size

    def txn(cur):
        if refund > 0:
            cur.execute("UPDATE users SET balance = balance + %s WHERE id = %s", (refund, participant["user_id"]))
            cur.execute("INSERT INTO match_escrow_transactions (match_id, user_id, type, amount) VALUES (%s,%s,'refund',%s)",
                        (match_id, participant["user_id"], str(refund)))
        cur.execute("DELETE FROM match_players WHERE participant_id = %s", (participant_id,))
        cur.execute("DELETE FROM match_participants WHERE id = %s", (participant_id,))
        cur.execute(
            "UPDATE matches SET filled_slots = GREATEST(0, filled_slots - %s), escrow_balance = GREATEST(0, escrow_balance - %s) WHERE id = %s",
            (team_size, refund, match_id)
        )

    execute_transaction(txn)
    try:
        from socket_mgr import sio
        import asyncio
        asyncio.get_event_loop().run_until_complete(sio.emit("match:updated", {"id": match_id}))
    except Exception:
        pass
    return {"success": True, "message": "Player kicked and entry fee refunded"}


# ── Player match history ─────────────────────────────────────────────────────

@router.get("/api/players/{user_id}/matches")
def player_matches(user_id: int, user=Depends(get_current_user)):
    parts = query("SELECT match_id FROM match_participants WHERE user_id = %s", (user_id,))
    result = []
    for p in parts:
        m = query_one("SELECT * FROM matches WHERE id = %s", (p["match_id"],))
        if m:
            result.append(serialize_match(m, user["id"]))
    return result


# ── My Matches ────────────────────────────────────────────────────────────────

@router.get("/api/my-matches")
def my_matches(user=Depends(get_current_user)):
    if user["role"] in ("host", "admin"):
        hosted = query("SELECT * FROM matches WHERE host_id = %s", (user["id"],))
        serialized = [serialize_match(m, user["id"]) for m in hosted]
        return {
            "participated": [m for m in serialized if m["status"] != "completed"],
            "history": [m for m in serialized if m["status"] == "completed"],
        }

    parts = query("SELECT match_id FROM match_participants WHERE user_id = %s", (user["id"],))
    all_matches = []
    for p in parts:
        m = query_one("SELECT * FROM matches WHERE id = %s", (p["match_id"],))
        if m:
            all_matches.append(serialize_match(m, user["id"]))
    return {
        "participated": [m for m in all_matches if m["status"] != "completed"],
        "history": [m for m in all_matches if m["status"] == "completed"],
    }


# ── Review Match Host ─────────────────────────────────────────────────────────

class ReviewBody(BaseModel):
    rating: Optional[int] = None
    overallRating: Optional[int] = None
    comment: Optional[str] = None
    prizeOnTime: Optional[bool] = True
    roomCodeOnTime: Optional[bool] = True


def recompute_host_rating(cur, host_id: int):
    cur.execute("SELECT overall_rating FROM host_ratings WHERE host_id = %s", (host_id,))
    ratings = cur.fetchall()
    avg_rating = (sum(r["overall_rating"] for r in ratings) / len(ratings)) if ratings else 0.0
    cur.execute("SELECT COUNT(*)::int AS cnt FROM matches WHERE host_id = %s AND status='completed'", (host_id,))
    hosted_count = cur.fetchone()
    hosted = hosted_count["cnt"] if hosted_count else 0
    badge = get_host_badge(hosted, avg_rating)
    cur.execute(
        "UPDATE users SET host_rating_avg=%s, host_rating_count=%s, host_badge=%s WHERE id=%s",
        (round(avg_rating, 2), len(ratings), badge, host_id)
    )


@router.post("/api/matches/{match_id}/review")
def review_match(match_id: int, body: ReviewBody, user=Depends(get_current_user)):
    if user["role"] != "player":
        raise HTTPException(status_code=403, detail="Only players can review hosts")
    match = query_one("SELECT * FROM matches WHERE id = %s", (match_id,))
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    if match["status"] != "completed":
        raise HTTPException(status_code=400, detail="Can only review completed matches")
    participation = query_one("SELECT id FROM match_participants WHERE match_id=%s AND user_id=%s", (match_id, user["id"]))
    if not participation:
        raise HTTPException(status_code=403, detail="You did not participate in this match")
    existing = query_one("SELECT id FROM host_ratings WHERE match_id=%s AND rater_id=%s", (match_id, user["id"]))
    if existing:
        raise HTTPException(status_code=400, detail="You have already reviewed this match")

    parsed_rating = int(body.overallRating or body.rating or 0)
    if not (1 <= parsed_rating <= 5):
        raise HTTPException(status_code=400, detail="Rating must be between 1 and 5")

    def txn(cur):
        cur.execute(
            "INSERT INTO host_ratings (match_id, rater_id, host_id, prize_on_time, room_code_on_time, overall_rating) VALUES (%s,%s,%s,%s,%s,%s)",
            (match_id, user["id"], match["host_id"], body.prizeOnTime is not False, body.roomCodeOnTime is not False, parsed_rating)
        )
        cur.execute(
            "INSERT INTO host_reviews (match_id, reviewer_id, host_id, rating, comment) VALUES (%s,%s,%s,%s,%s)",
            (match_id, user["id"], match["host_id"], parsed_rating, (body.comment or "").strip() or None)
        )
        recompute_host_rating(cur, match["host_id"])

    execute_transaction(txn)
    return {"success": True}


# ── Bracket ───────────────────────────────────────────────────────────────────

@router.get("/api/matches/{match_id}/bracket")
def get_bracket(match_id: int, user=Depends(get_current_user)):
    bracket = query_one("SELECT * FROM tournament_brackets WHERE match_id = %s", (match_id,))
    if not bracket:
        raise HTTPException(status_code=404, detail="No bracket found")
    return {"matchId": bracket["match_id"], "bracketData": json.loads(bracket["bracket_data"])}


@router.post("/api/matches/{match_id}/bracket")
def create_bracket(match_id: int, user=Depends(get_current_user)):
    match = query_one("SELECT * FROM matches WHERE id = %s", (match_id,))
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    if match["host_id"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")
    if not match.get("is_esports_only"):
        raise HTTPException(status_code=400, detail="Brackets are only for esports matches")
    existing = query_one("SELECT id FROM tournament_brackets WHERE match_id = %s", (match_id,))
    if existing:
        raise HTTPException(status_code=400, detail="Bracket already exists")
    teams = query("SELECT * FROM match_participants WHERE match_id = %s ORDER BY team_number", (match_id,))
    if len(teams) < 2:
        raise HTTPException(status_code=400, detail="Need at least 2 teams to create a bracket")

    team_names = [t.get("team_name") or f"Team {t['team_number']}" for t in teams]
    n = len(team_names)
    slots = 1
    while slots < n:
        slots *= 2
    total_rounds = int(math.log2(slots))
    round_names = ["Round of 16", "Quarter-Final", "Semi-Final", "Final"]
    rounds = []
    for r in range(total_rounds):
        match_count = slots // (2 ** (r + 1))
        name = round_names[-(total_rounds - r)] if (total_rounds - r) <= len(round_names) else f"Round {r + 1}"
        match_list = []
        for i in range(match_count):
            t1 = team_names[i * 2] if r == 0 and i * 2 < len(team_names) else None
            t2 = team_names[i * 2 + 1] if r == 0 and i * 2 + 1 < len(team_names) else None
            winner = t1 if (t1 and not t2) else None
            match_list.append({"id": f"r{r+1}m{i+1}", "team1": t1, "team2": t2, "winner": winner})
        rounds.append({"name": name, "roundNumber": r + 1, "matches": match_list})

    bracket_data = {"rounds": rounds}
    execute(
        "INSERT INTO tournament_brackets (match_id, bracket_data) VALUES (%s,%s)",
        (match_id, json.dumps(bracket_data))
    )
    return {"matchId": match_id, "bracketData": bracket_data}


@router.put("/api/matches/{match_id}/bracket")
def update_bracket(match_id: int, body: dict, user=Depends(get_current_user)):
    match = query_one("SELECT * FROM matches WHERE id = %s", (match_id,))
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    if match["host_id"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")
    bracket_data = body.get("bracketData")
    if not bracket_data:
        raise HTTPException(status_code=400, detail="bracketData required")
    execute(
        "UPDATE tournament_brackets SET bracket_data=%s, updated_at=NOW() WHERE match_id=%s",
        (json.dumps(bracket_data), match_id)
    )
    return {"matchId": match_id, "bracketData": bracket_data}


# ── Admin Matches ─────────────────────────────────────────────────────────────

@router.get("/api/admin/matches")
def admin_matches(status: Optional[str] = Query(None), user=Depends(require_admin)):
    if status and status != "all":
        matches = query("SELECT * FROM matches WHERE status = %s", (status,))
    else:
        matches = query("SELECT * FROM matches")
    return [serialize_match(m, user["id"]) for m in matches]
