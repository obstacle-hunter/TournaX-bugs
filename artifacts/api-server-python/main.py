import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import socketio

from socket_mgr import sio
import notify as notify_module
notify_module.set_sio(sio)

from routes import (
    health, auth, matches, users, wallet, admin,
    auctions, groups, games, leaderboard, posts,
    push, referral, storage, store, ai,
)

app = FastAPI(title="TournaX API", docs_url="/api/docs")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in [
    health, auth, matches, users, wallet, admin,
    auctions, groups, games, leaderboard, posts,
    push, referral, storage, store, ai,
]:
    app.include_router(module.router)


def seed_defaults():
    from db import query_one, execute
    from auth_utils import hash_password

    DEFAULT_GAMES = [
        {"name": "BGMI", "modes": [{"name": "Solo", "teamSize": 1}, {"name": "Duo", "teamSize": 2}, {"name": "Squad", "teamSize": 4}]},
        {"name": "Free Fire", "modes": [{"name": "Solo", "teamSize": 1}, {"name": "Duo", "teamSize": 2}, {"name": "Squad", "teamSize": 4}]},
        {"name": "COD Mobile", "modes": [{"name": "Solo", "teamSize": 1}, {"name": "Duo", "teamSize": 2}, {"name": "Squad", "teamSize": 4}]},
        {"name": "Valorant", "modes": [{"name": "Solo", "teamSize": 1}, {"name": "Team", "teamSize": 5}]},
        {"name": "PUBG PC", "modes": [{"name": "Solo", "teamSize": 1}, {"name": "Duo", "teamSize": 2}, {"name": "Squad", "teamSize": 4}]},
        {"name": "Clash Royale", "modes": [{"name": "1v1", "teamSize": 1}, {"name": "2v2", "teamSize": 2}]},
        {"name": "Clash of Clans", "modes": [{"name": "Clan War", "teamSize": 10}, {"name": "Builder Base", "teamSize": 1}]},
        {"name": "Pokemon Unite", "modes": [{"name": "Solo", "teamSize": 1}, {"name": "Team", "teamSize": 5}]},
        {"name": "Mobile Legends", "modes": [{"name": "Solo", "teamSize": 1}, {"name": "Team", "teamSize": 5}]},
        {"name": "Minecraft", "modes": [{"name": "Solo", "teamSize": 1}, {"name": "Team", "teamSize": 4}]},
    ]

    DEFAULT_ACCOUNTS = [
        {
            "email": "samayuesugi@gmail.com",
            "password": os.environ.get("DEFAULT_ADMIN_PASSWORD", "SmityXmr@0816"),
            "name": "Admin",
            "handle": "samay_uesugi",
            "avatar": "👑",
            "role": "admin",
        },
        {
            "email": "player@tournax.com",
            "password": "Player@123",
            "name": "Demo Player",
            "handle": "demo_player",
            "avatar": "🎮",
            "role": "player",
            "game": "BGMI",
            "balance": "500",
        },
    ]

    for game in DEFAULT_GAMES:
        existing = query_one("SELECT id FROM games WHERE name = %s", (game["name"],))
        if not existing:
            rows = execute("INSERT INTO games (name) VALUES (%s) RETURNING *", (game["name"],))
            if rows:
                game_id = rows[0]["id"]
                for mode in game["modes"]:
                    execute(
                        "INSERT INTO game_modes (game_id, name, team_size) VALUES (%s, %s, %s)",
                        (game_id, mode["name"], mode["teamSize"])
                    )
            print(f"[seed] Created game: {game['name']}")

    for account in DEFAULT_ACCOUNTS:
        existing = query_one("SELECT id FROM users WHERE email = %s", (account["email"],))
        if not existing:
            import random
            referral_code = f"Tx-{account['handle']}{str(random.randint(0, 999)).zfill(3)}"
            pw_hash = hash_password(account["password"])
            execute(
                """INSERT INTO users
                   (email, password, name, handle, avatar, role, game, status, profile_setup, balance,
                    followers_count, following_count, referral_code)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,'active',true,%s,0,0,%s)""",
                (
                    account["email"], pw_hash, account["name"], account["handle"],
                    account["avatar"], account["role"], account.get("game"),
                    account.get("balance", "0"), referral_code,
                )
            )
            print(f"[seed] Created default {account['role']} account: {account['email']}")


@app.on_event("startup")
def startup_event():
    try:
        seed_defaults()
    except Exception as e:
        print(f"[seed] Skipped: {e}")

    import threading

    def match_reminder_loop():
        import time
        from datetime import datetime, timedelta
        from db import query, execute
        from notify import notify as do_notify
        while True:
            try:
                now = datetime.utcnow()
                window_start = now + timedelta(minutes=14)
                window_end = now + timedelta(minutes=31)
                matches = query(
                    """SELECT id, code, game, start_time FROM matches
                       WHERE status='upcoming' AND reminder_sent_at IS NULL
                       AND start_time >= %s AND start_time <= %s""",
                    (window_start, window_end)
                )
                for match in matches:
                    participants = query(
                        "SELECT user_id FROM match_participants WHERE match_id = %s",
                        (match["id"],)
                    )
                    minutes_left = round((match["start_time"] - now).total_seconds() / 60)
                    msg = f"⏰ {match['game']} match ({match['code']}) starts in ~{minutes_left} minutes! Get ready."
                    for p in participants:
                        try:
                            import asyncio
                            asyncio.run(do_notify(p["user_id"], "match_reminder", msg, f"/matches/{match['id']}"))
                        except Exception:
                            pass
                    execute(
                        "UPDATE matches SET reminder_sent_at = NOW() WHERE id = %s",
                        (match["id"],)
                    )
            except Exception as ex:
                print(f"[reminder] Error: {ex}")
            time.sleep(5 * 60)

    t = threading.Thread(target=match_reminder_loop, daemon=True)
    t.start()


socket_app = socketio.ASGIApp(sio, other_asgi_app=app, socketio_path="/socket.io")

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run(socket_app, host="0.0.0.0", port=port, log_level="info")
