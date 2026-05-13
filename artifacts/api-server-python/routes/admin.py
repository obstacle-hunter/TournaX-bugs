from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from auth_utils import get_current_user, require_admin, hash_password
from db import query, query_one, execute
from notify import notify
from settings import get_settings, save_settings
from store_items import STORE_ITEMS

router = APIRouter()

EARLY_BIRD_LIMIT = 100


@router.get("/api/admin/stats")
def get_stats(user=Depends(require_admin)):
    players = query_one("SELECT COUNT(*)::int AS cnt FROM users WHERE role = 'player'")
    hosts = query_one("SELECT COUNT(*)::int AS cnt FROM users WHERE role = 'host'")
    matches = query_one("SELECT COUNT(*)::int AS cnt FROM matches")
    pending_deposits = query_one("SELECT COUNT(*)::int AS cnt FROM add_balance_requests WHERE status = 'pending'")
    pending_withdrawals = query_one("SELECT COUNT(*)::int AS cnt FROM withdrawal_requests WHERE status = 'pending'")
    total_balance = query_one("SELECT COALESCE(SUM(balance::numeric),0)::float AS total FROM users")

    return {
        "playerCount": players["cnt"] if players else 0,
        "hostCount": hosts["cnt"] if hosts else 0,
        "matchCount": matches["cnt"] if matches else 0,
        "pendingDeposits": pending_deposits["cnt"] if pending_deposits else 0,
        "pendingWithdrawals": pending_withdrawals["cnt"] if pending_withdrawals else 0,
        "totalBalance": total_balance["total"] if total_balance else 0,
    }


class CreateHostBody(BaseModel):
    email: str
    password: str
    name: str
    game: Optional[str] = None


@router.post("/api/admin/create-host")
def create_host(body: CreateHostBody, user=Depends(require_admin)):
    if not body.email or not body.password or not body.name:
        raise HTTPException(status_code=400, detail="Email, password, and name required")
    existing = query_one("SELECT id FROM users WHERE email = %s", (body.email.lower(),))
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    pw_hash = hash_password(body.password)
    rows = execute(
        "INSERT INTO users (email, password, name, game, role, status, profile_setup, balance) VALUES (%s,%s,%s,%s,'host','active',true,'0') RETURNING *",
        (body.email.lower(), pw_hash, body.name, body.game)
    )
    return rows[0] if rows else {}


class CreateAdminBody(BaseModel):
    email: str
    password: str
    name: str


@router.post("/api/admin/create-admin")
def create_admin(body: CreateAdminBody, user=Depends(require_admin)):
    if not body.email or not body.password or not body.name:
        raise HTTPException(status_code=400, detail="Email, password, and name required")
    existing = query_one("SELECT id FROM users WHERE email = %s", (body.email.lower(),))
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    pw_hash = hash_password(body.password)
    rows = execute(
        "INSERT INTO users (email, password, name, role, status, profile_setup, balance) VALUES (%s,%s,%s,'admin','active',true,'0') RETURNING *",
        (body.email.lower(), pw_hash, body.name)
    )
    return rows[0] if rows else {}


@router.get("/api/admin/players")
def get_players(user=Depends(require_admin)):
    players = query("SELECT * FROM users WHERE role = 'player' ORDER BY created_at DESC")
    return [
        {"id": p["id"], "name": p["name"], "email": p["email"], "handle": p["handle"],
         "avatar": p["avatar"], "game": p["game"], "status": p["status"],
         "balance": float(p["balance"] or 0), "silverCoins": p.get("silver_coins") or 0,
         "trustScore": p.get("trust_score"), "trustTier": p.get("trust_tier"),
         "paidMatchesPlayed": p.get("paid_matches_played") or 0,
         "tournamentWins": p.get("tournament_wins") or 0,
         "createdAt": p["created_at"].isoformat() if p.get("created_at") else None,
         "earlyBird": bool(p.get("early_bird"))}
        for p in players
    ]


@router.patch("/api/admin/players/{player_id}/status")
def update_player_status(player_id: int, body: dict, user=Depends(require_admin)):
    status = body.get("status")
    if status not in ("active", "banned"):
        raise HTTPException(status_code=400, detail="Invalid status")
    execute("UPDATE users SET status = %s WHERE id = %s AND role = 'player'", (status, player_id))
    return {"success": True}


@router.post("/api/admin/players/{player_id}/add-balance")
def admin_add_balance(player_id: int, body: dict, user=Depends(require_admin)):
    amount = float(body.get("amount") or 0)
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be positive")
    execute("UPDATE users SET balance = balance + %s WHERE id = %s", (amount, player_id))
    return {"success": True}


@router.post("/api/admin/players/{player_id}/verify-esports")
def verify_esports(player_id: int, user=Depends(require_admin)):
    execute("UPDATE users SET is_esports_player = true WHERE id = %s", (player_id,))
    try:
        notify(player_id, "esports_verified", "Your Esports verification has been approved!", "/profile")
    except Exception:
        pass
    return {"success": True}


@router.get("/api/admin/finance")
def get_finance(user=Depends(require_admin)):
    deposits = query("SELECT abr.*, u.name AS user_name, u.email AS user_email, u.handle AS user_handle FROM add_balance_requests abr LEFT JOIN users u ON abr.user_id = u.id ORDER BY abr.created_at DESC")
    withdrawals = query("SELECT wr.*, u.name AS user_name, u.email AS user_email, u.handle AS user_handle FROM withdrawal_requests wr LEFT JOIN users u ON wr.user_id = u.id ORDER BY wr.created_at DESC")
    return {
        "deposits": [
            {**d, "amount": float(d["amount"] or 0),
             "createdAt": d["created_at"].isoformat() if d.get("created_at") else None}
            for d in deposits
        ],
        "withdrawals": [
            {**w, "amount": float(w["amount"] or 0),
             "createdAt": w["created_at"].isoformat() if w.get("created_at") else None}
            for w in withdrawals
        ],
    }


@router.patch("/api/admin/finance/deposits/{deposit_id}/approve")
def approve_deposit(deposit_id: int, user=Depends(require_admin)):
    deposit = query_one("SELECT * FROM add_balance_requests WHERE id = %s", (deposit_id,))
    if not deposit:
        raise HTTPException(status_code=404, detail="Deposit not found")
    if deposit["status"] != "pending":
        raise HTTPException(status_code=400, detail="Already processed")
    execute("UPDATE add_balance_requests SET status = 'approved' WHERE id = %s", (deposit_id,))
    execute("UPDATE users SET balance = balance + %s WHERE id = %s", (float(deposit["amount"] or 0), deposit["user_id"]))
    try:
        notify(deposit["user_id"], "deposit_approved", f"Your deposit of {deposit['amount']} GC has been approved!", "/wallet")
    except Exception:
        pass
    return {"success": True}


@router.patch("/api/admin/finance/deposits/{deposit_id}/reject")
def reject_deposit(deposit_id: int, body: dict, user=Depends(require_admin)):
    deposit = query_one("SELECT * FROM add_balance_requests WHERE id = %s", (deposit_id,))
    if not deposit:
        raise HTTPException(status_code=404, detail="Deposit not found")
    if deposit["status"] != "pending":
        raise HTTPException(status_code=400, detail="Already processed")
    execute("UPDATE add_balance_requests SET status = 'rejected' WHERE id = %s", (deposit_id,))
    try:
        notify(deposit["user_id"], "deposit_rejected", "Your deposit request was rejected. Contact support if this is an error.", "/wallet")
    except Exception:
        pass
    return {"success": True}


@router.patch("/api/admin/finance/withdrawals/{withdrawal_id}/approve")
def approve_withdrawal(withdrawal_id: int, user=Depends(require_admin)):
    withdrawal = query_one("SELECT * FROM withdrawal_requests WHERE id = %s", (withdrawal_id,))
    if not withdrawal:
        raise HTTPException(status_code=404, detail="Withdrawal not found")
    if withdrawal["status"] != "pending":
        raise HTTPException(status_code=400, detail="Already processed")
    execute("UPDATE withdrawal_requests SET status = 'approved' WHERE id = %s", (withdrawal_id,))
    try:
        notify(withdrawal["user_id"], "withdrawal_approved", f"Your withdrawal of {withdrawal['amount']} GC has been approved!", "/wallet")
    except Exception:
        pass
    return {"success": True}


@router.patch("/api/admin/finance/withdrawals/{withdrawal_id}/reject")
def reject_withdrawal(withdrawal_id: int, body: dict, user=Depends(require_admin)):
    withdrawal = query_one("SELECT * FROM withdrawal_requests WHERE id = %s", (withdrawal_id,))
    if not withdrawal:
        raise HTTPException(status_code=404, detail="Withdrawal not found")
    if withdrawal["status"] != "pending":
        raise HTTPException(status_code=400, detail="Already processed")
    execute("UPDATE withdrawal_requests SET status = 'rejected' WHERE id = %s", (withdrawal_id,))
    execute("UPDATE users SET balance = balance + %s WHERE id = %s", (float(withdrawal["amount"] or 0), withdrawal["user_id"]))
    try:
        notify(withdrawal["user_id"], "withdrawal_rejected", f"Your withdrawal of {withdrawal['amount']} GC was rejected. Funds have been returned.", "/wallet")
    except Exception:
        pass
    return {"success": True}


@router.get("/api/admin/complaints")
def get_complaints(user=Depends(require_admin)):
    complaints = query(
        """SELECT c.*, u.name AS user_name, u.email AS user_email, u.handle AS user_handle
           FROM complaints c LEFT JOIN users u ON c.user_id = u.id ORDER BY c.created_at DESC"""
    )
    return [
        {**c, "createdAt": c["created_at"].isoformat() if c.get("created_at") else None}
        for c in complaints
    ]


@router.patch("/api/admin/complaints/{complaint_id}")
def update_complaint(complaint_id: int, body: dict, user=Depends(require_admin)):
    status = body.get("status")
    admin_notes = body.get("adminNotes")
    updates = []
    params = []
    if status:
        updates.append("status = %s"); params.append(status)
    if admin_notes:
        updates.append("admin_notes = %s"); params.append(admin_notes)
    if updates:
        params.append(complaint_id)
        execute(f"UPDATE complaints SET {', '.join(updates)} WHERE id = %s", params)
    return {"success": True}


@router.get("/api/admin/hosts-list")
def get_hosts_list(user=Depends(require_admin)):
    hosts = query("SELECT * FROM users WHERE role = 'host'")
    result = []
    for h in hosts:
        count = query_one("SELECT COUNT(*)::int AS cnt FROM matches WHERE host_id = %s", (h["id"],))
        result.append({
            "id": h["id"], "name": h["name"], "email": h["email"], "handle": h["handle"],
            "avatar": h["avatar"], "game": h["game"], "status": h["status"],
            "recommended": h.get("recommended"),
            "hostBadge": h.get("host_badge"), "hostRatingAvg": float(h.get("host_rating_avg") or 0),
            "hostRatingCount": h.get("host_rating_count") or 0, "matchCount": count["cnt"] if count else 0,
            "createdAt": h["created_at"].isoformat() if h.get("created_at") else None,
        })
    return result


@router.patch("/api/admin/hosts/{host_id}/status")
def update_host_status(host_id: int, body: dict, user=Depends(require_admin)):
    status = body.get("status")
    if status not in ("active", "banned"):
        raise HTTPException(status_code=400, detail="Invalid status")
    execute("UPDATE users SET status = %s WHERE id = %s AND role = 'host'", (status, host_id))
    return {"success": True}


@router.get("/api/admin/referrals")
def get_referrals(user=Depends(require_admin)):
    referrals = query("SELECT * FROM referrals ORDER BY created_at DESC")
    result = []
    for r in referrals:
        referrer = query_one("SELECT name, handle, email FROM users WHERE id = %s", (r["referrer_id"],))
        referred = query_one("SELECT name, handle, email FROM users WHERE id = %s", (r["referred_id"],))
        result.append({
            "id": r["id"], "referrerId": r["referrer_id"],
            "referrerName": (referrer.get("name") or referrer.get("email") or "Unknown") if referrer else "Unknown",
            "referrerHandle": referrer.get("handle") if referrer else None,
            "referredId": r["referred_id"],
            "referredName": (referred.get("name") or referred.get("email") or "Unknown") if referred else "Unknown",
            "referredHandle": referred.get("handle") if referred else None,
            "completed": r.get("completed"), "referrerRewarded": r.get("referrer_rewarded"),
            "createdAt": r["created_at"].isoformat() if r.get("created_at") else None,
        })
    return result


@router.get("/api/admin/leaderboard-ctrl")
def get_leaderboard_ctrl(user=Depends(require_admin)):
    settings = get_settings()
    players = query(
        "SELECT id, name, handle, avatar, game, trust_score, tournament_wins FROM users WHERE role = 'player' ORDER BY trust_score DESC NULLS LAST LIMIT 50"
    )
    return {"featuredPlayerIds": settings["featuredPlayerIds"], "players": players}


@router.post("/api/admin/leaderboard-ctrl/feature/{player_id}")
def toggle_featured(player_id: int, user=Depends(require_admin)):
    settings = get_settings()
    ids = settings["featuredPlayerIds"]
    if player_id in ids:
        ids.remove(player_id)
    else:
        ids.append(player_id)
    save_settings(settings)
    return {"success": True, "featured": player_id in ids}


@router.post("/api/admin/leaderboard-ctrl/reset")
def reset_featured(user=Depends(require_admin)):
    settings = get_settings()
    settings["featuredPlayerIds"] = []
    save_settings(settings)
    return {"success": True}


@router.get("/api/admin/store")
def get_store_admin(user=Depends(require_admin)):
    settings = get_settings()
    return [
        {**item, "cost": settings["storePriceOverrides"].get(item["id"], item["cost"]), "originalCost": item["cost"]}
        for item in STORE_ITEMS
    ]


@router.patch("/api/admin/store/{item_id}/price")
def update_store_price(item_id: str, body: dict, user=Depends(require_admin)):
    item = next((i for i in STORE_ITEMS if i["id"] == item_id), None)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    price = int(body.get("price", -1))
    if price < 0:
        raise HTTPException(status_code=400, detail="Invalid price")
    settings = get_settings()
    settings["storePriceOverrides"][item_id] = price
    save_settings(settings)
    return {"success": True}


@router.get("/api/admin/settings")
def get_admin_settings(user=Depends(require_admin)):
    return get_settings()


@router.post("/api/admin/settings")
def update_admin_settings(body: dict, user=Depends(require_admin)):
    settings = get_settings()
    if "platformFeePercent" in body:
        fee = float(body["platformFeePercent"])
        if fee < 0 or fee > 50:
            raise HTTPException(status_code=400, detail="Fee must be between 0 and 50")
        settings["platformFeePercent"] = fee
    save_settings(settings)
    return {"success": True, "settings": settings}


@router.get("/api/admin/early-bird/count")
def early_bird_count(user=Depends(require_admin)):
    row = query_one("SELECT COUNT(*)::int AS cnt FROM users WHERE early_bird = true")
    count = row["cnt"] if row else 0
    return {"count": count, "limit": EARLY_BIRD_LIMIT, "remaining": EARLY_BIRD_LIMIT - count}


@router.post("/api/admin/players/{player_id}/early-bird")
def grant_early_bird(player_id: int, user=Depends(require_admin)):
    player = query_one("SELECT id, role, early_bird, name FROM users WHERE id = %s", (player_id,))
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    if player["role"] != "player":
        raise HTTPException(status_code=400, detail="Only players can receive the Early Bird badge")
    if player.get("early_bird"):
        raise HTTPException(status_code=400, detail="Player already has the Early Bird badge")
    count_row = query_one("SELECT COUNT(*)::int AS cnt FROM users WHERE early_bird = true")
    if count_row and count_row["cnt"] >= EARLY_BIRD_LIMIT:
        raise HTTPException(status_code=400, detail=f"Early Bird limit of {EARLY_BIRD_LIMIT} has been reached")
    execute("UPDATE users SET early_bird = true WHERE id = %s", (player_id,))
    return {"success": True, "message": f"Early Bird badge granted to {player.get('name') or 'player'}"}


@router.delete("/api/admin/players/{player_id}/early-bird")
def revoke_early_bird(player_id: int, user=Depends(require_admin)):
    execute("UPDATE users SET early_bird = false WHERE id = %s", (player_id,))
    return {"success": True}


@router.get("/api/admin/banned")
def get_banned(user=Depends(require_admin)):
    banned = query("SELECT * FROM users WHERE status = 'banned' ORDER BY created_at DESC")
    return [
        {"id": u["id"], "name": u["name"], "email": u["email"], "handle": u["handle"],
         "avatar": u["avatar"], "role": u["role"], "trustScore": u.get("trust_score"),
         "createdAt": u["created_at"].isoformat() if u.get("created_at") else None}
        for u in banned
    ]


@router.post("/api/admin/players/{player_id}/unban")
def unban_player(player_id: int, user=Depends(require_admin)):
    execute("UPDATE users SET status = 'active' WHERE id = %s", (player_id,))
    return {"success": True}


@router.post("/api/host-applications")
def submit_host_application(body: dict, user=Depends(get_current_user)):
    if user["role"] != "player":
        raise HTTPException(status_code=403, detail="Only players can apply to become a host")
    experience = (body.get("experience") or "").strip()
    if not experience:
        raise HTTPException(status_code=400, detail="Hosting experience is required")
    existing = query(
        "SELECT id FROM host_applications WHERE user_id = %s AND status = 'pending'",
        (user["id"],)
    )
    if existing:
        raise HTTPException(status_code=400, detail="You already have a pending application")

    import json
    proof_images = body.get("proofImages") or []
    rows = execute(
        """INSERT INTO host_applications (user_id, handle, name, game_ign, phone_number, experience, previous_hosting, proof_images, status)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'pending') RETURNING *""",
        (user["id"], user.get("handle") or "", user.get("name"), body.get("gameIgn"),
         body.get("phoneNumber"), experience, body.get("previousHosting"),
         json.dumps(proof_images if isinstance(proof_images, list) else []))
    )
    admins = query("SELECT id FROM users WHERE role = 'admin'")
    for a in admins:
        try:
            notify(a["id"], "host_application", f"New host application from @{user.get('handle') or user.get('name')}", "/admin/host-applications")
        except Exception:
            pass
    return rows[0] if rows else {}


@router.get("/api/host-applications/my")
def my_host_application(user=Depends(get_current_user)):
    apps = query("SELECT * FROM host_applications WHERE user_id = %s ORDER BY created_at DESC", (user["id"],))
    return apps[0] if apps else None


@router.get("/api/admin/host-applications")
def get_host_applications(status: Optional[str] = Query(None), user=Depends(require_admin)):
    apps = query("SELECT * FROM host_applications ORDER BY created_at DESC")
    if status and status != "all":
        apps = [a for a in apps if a["status"] == status]
    result = []
    for a in apps:
        u = query_one(
            "SELECT id, name, email, handle, avatar, game, trust_score FROM users WHERE id = %s",
            (a["user_id"],)
        )
        result.append({
            **a,
            "proofImages": a.get("proof_images") or [],
            "userName": u.get("name") if u else None,
            "userEmail": u.get("email") if u else None,
            "userAvatar": u.get("avatar") if u else None,
            "userGame": u.get("game") if u else None,
            "userTrustScore": u.get("trust_score") if u else None,
        })
    return result


@router.patch("/api/admin/host-applications/{app_id}/approve")
def approve_host_application(app_id: int, user=Depends(require_admin)):
    app = query_one("SELECT * FROM host_applications WHERE id = %s", (app_id,))
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    if app["status"] != "pending":
        raise HTTPException(status_code=400, detail="Application already processed")
    execute("UPDATE host_applications SET status = 'approved', updated_at = NOW() WHERE id = %s", (app_id,))
    execute("UPDATE users SET role = 'host', status = 'active' WHERE id = %s", (app["user_id"],))
    try:
        notify(app["user_id"], "host_approved", "Congratulations! Your host application has been approved. You are now a host! 🎉", "/profile")
    except Exception:
        pass
    return {"success": True}


@router.get("/api/admin/earnings")
def get_earnings(user=Depends(require_admin)):
    rows = query("SELECT SUM(CAST(entry_fee AS float) * filled_slots * 0.10)::float AS total FROM matches WHERE status = 'completed'")
    total = rows[0]["total"] if rows and rows[0]["total"] else 0.0
    monthly = query(
        "SELECT DATE_TRUNC('month', created_at)::text AS month, SUM(CAST(entry_fee AS float) * filled_slots * 0.10)::float AS amount FROM matches WHERE status = 'completed' GROUP BY month ORDER BY month DESC LIMIT 12"
    )
    return {"total": total, "monthly": monthly}


@router.get("/api/admin/platform-earnings")
def get_platform_earnings(user=Depends(require_admin)):
    rows = query("SELECT SUM(CAST(entry_fee AS float) * filled_slots * 0.10)::float AS total FROM matches WHERE status = 'completed'")
    total = rows[0]["total"] if rows and rows[0]["total"] else 0.0
    return {"totalEarnings": total}


@router.post("/api/admin/broadcast")
def broadcast_message(body: dict, user=Depends(require_admin)):
    message = (body.get("message") or "").strip()
    link = body.get("link") or "/notifications"
    if not message:
        raise HTTPException(status_code=400, detail="Message required")
    target_role = body.get("role")
    if target_role:
        users = query("SELECT id FROM users WHERE role = %s AND status = 'active'", (target_role,))
    else:
        users = query("SELECT id FROM users WHERE status = 'active'")
    for u in users:
        try:
            notify(u["id"], "broadcast", message, link)
        except Exception:
            pass
    return {"success": True, "sentTo": len(users)}


@router.get("/api/admin/hosts/{host_id}")
def get_host_detail(host_id: int, user=Depends(require_admin)):
    h = query_one("SELECT * FROM users WHERE id = %s AND role = 'host'", (host_id,))
    if not h:
        raise HTTPException(status_code=404, detail="Host not found")
    return {
        "id": h["id"], "name": h["name"], "email": h["email"], "handle": h["handle"],
        "avatar": h["avatar"], "game": h["game"], "status": h["status"],
        "hostRatingAvg": float(h.get("host_rating_avg") or 0), "hostRatingCount": h.get("host_rating_count") or 0,
        "hostBadge": h.get("host_badge") or "New Host", "recommended": h.get("recommended"),
        "trustScore": h.get("trust_score"), "trustTier": h.get("trust_tier"),
        "createdAt": h["created_at"].isoformat() if h.get("created_at") else None,
    }


@router.patch("/api/admin/hosts/{host_id}/recommend")
def toggle_recommend_host(host_id: int, body: dict, user=Depends(require_admin)):
    recommended = bool(body.get("recommended"))
    execute("UPDATE users SET recommended = %s WHERE id = %s AND role = 'host'", (recommended, host_id))
    return {"success": True}


@router.delete("/api/admin/matches/{match_id}")
def delete_match(match_id: int, user=Depends(require_admin)):
    match = query_one("SELECT * FROM matches WHERE id = %s", (match_id,))
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    execute("DELETE FROM matches WHERE id = %s", (match_id,))
    return {"success": True}


@router.get("/api/admin/players/{player_id}")
def get_player_detail(player_id: int, user=Depends(require_admin)):
    p = query_one("SELECT * FROM users WHERE id = %s", (player_id,))
    if not p:
        raise HTTPException(status_code=404, detail="Player not found")
    return {
        "id": p["id"], "name": p["name"], "email": p["email"], "handle": p["handle"],
        "avatar": p["avatar"], "game": p["game"], "status": p["status"],
        "balance": float(p["balance"] or 0), "silverCoins": p.get("silver_coins") or 0,
        "trustScore": p.get("trust_score"), "trustTier": p.get("trust_tier"),
        "paidMatchesPlayed": p.get("paid_matches_played") or 0,
        "tournamentWins": p.get("tournament_wins") or 0,
        "createdAt": p["created_at"].isoformat() if p.get("created_at") else None,
    }


@router.post("/api/admin/players/{player_id}/set-balance")
def set_player_balance(player_id: int, body: dict, user=Depends(require_admin)):
    amount = float(body.get("amount") or 0)
    if amount < 0:
        raise HTTPException(status_code=400, detail="Amount cannot be negative")
    execute("UPDATE users SET balance = %s WHERE id = %s", (amount, player_id))
    return {"success": True}


@router.get("/api/admin/games")
def admin_list_games(user=Depends(require_admin)):
    games = query("SELECT * FROM games ORDER BY name")
    result = []
    for g in games:
        modes = query("SELECT * FROM game_modes WHERE game_id = %s ORDER BY name", (g["id"],))
        result.append({
            "id": g["id"], "name": g["name"],
            "modes": [{"id": m["id"], "name": m["name"], "teamSize": m.get("team_size")} for m in modes],
        })
    return result


@router.post("/api/admin/games")
def create_game(body: dict, user=Depends(require_admin)):
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Game name required")
    rows = execute("INSERT INTO games (name) VALUES (%s) RETURNING *", (name,))
    return rows[0] if rows else {}


@router.delete("/api/admin/games/{game_id}")
def delete_game(game_id: int, user=Depends(require_admin)):
    execute("DELETE FROM game_modes WHERE game_id = %s", (game_id,))
    execute("DELETE FROM games WHERE id = %s", (game_id,))
    return {"success": True}


@router.patch("/api/admin/games/{game_id}")
def update_game(game_id: int, body: dict, user=Depends(require_admin)):
    name = (body.get("name") or "").strip()
    if name:
        execute("UPDATE games SET name = %s WHERE id = %s", (name, game_id))
    return {"success": True}


@router.post("/api/admin/games/{game_id}/modes")
def add_game_mode(game_id: int, body: dict, user=Depends(require_admin)):
    name = (body.get("name") or "").strip()
    team_size = body.get("teamSize") or body.get("team_size") or 1
    if not name:
        raise HTTPException(status_code=400, detail="Mode name required")
    rows = execute(
        "INSERT INTO game_modes (game_id, name, team_size) VALUES (%s,%s,%s) RETURNING *",
        (game_id, name, team_size)
    )
    return rows[0] if rows else {}


@router.patch("/api/admin/games/{game_id}/modes/{mode_id}")
def update_game_mode(game_id: int, mode_id: int, body: dict, user=Depends(require_admin)):
    name = (body.get("name") or "").strip()
    team_size = body.get("teamSize") or body.get("team_size")
    updates = []
    params = []
    if name:
        updates.append("name = %s"); params.append(name)
    if team_size is not None:
        updates.append("team_size = %s"); params.append(team_size)
    if updates:
        params.append(mode_id)
        params.append(game_id)
        execute(f"UPDATE game_modes SET {', '.join(updates)} WHERE id = %s AND game_id = %s", params)
    return {"success": True}


@router.delete("/api/admin/games/{game_id}/modes/{mode_id}")
def delete_game_mode(game_id: int, mode_id: int, user=Depends(require_admin)):
    execute("DELETE FROM game_modes WHERE id = %s AND game_id = %s", (mode_id, game_id))
    return {"success": True}


@router.patch("/api/admin/host-applications/{app_id}/reject")
def reject_host_application(app_id: int, body: dict, user=Depends(require_admin)):
    app = query_one("SELECT * FROM host_applications WHERE id = %s", (app_id,))
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    if app["status"] != "pending":
        raise HTTPException(status_code=400, detail="Application already processed")
    notes = (body.get("notes") or "").strip() or None
    execute("UPDATE host_applications SET status = 'rejected', admin_notes = %s, updated_at = NOW() WHERE id = %s", (notes, app_id))
    try:
        notify(app["user_id"], "host_rejected", "Your host application was not approved at this time. You may apply again later.", "/profile")
    except Exception:
        pass
    return {"success": True}
