import os
import re
import random
import time
from datetime import date, datetime, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from auth_utils import get_current_user, create_token, hash_password, verify_password, JWT_SECRET
from db import query, query_one, execute
from email_utils import send_otp_email
from jose import jwt as jose_jwt

router = APIRouter()

# In-memory OTP store: key -> {otp, expiry, attempts, type, pending_data}
otp_store: dict = {}


def get_app_base_url() -> str:
    if os.environ.get("APP_URL"):
        return os.environ["APP_URL"]
    if os.environ.get("REPLIT_DEV_DOMAIN"):
        return f"https://{os.environ['REPLIT_DEV_DOMAIN']}"
    return "http://localhost:3000"


def otp_key(email: str, type_: str) -> str:
    return f"{type_}:{email.lower()}"


def generate_otp() -> str:
    return str(random.randint(100000, 999999))


def clean_expired_otps():
    now = time.time() * 1000
    expired = [k for k, v in otp_store.items() if v["expiry"] < now]
    for k in expired:
        del otp_store[k]


def get_today() -> str:
    return date.today().isoformat()


def get_yesterday() -> str:
    return (date.today() - timedelta(days=1)).isoformat()


def compute_new_streak(last_login: Optional[str], current: int) -> int:
    yesterday = get_yesterday()
    if last_login == yesterday:
        return current + 1
    return 1


def trust_tier_from_score(score: int) -> str:
    if score < 300:
        return "Risky"
    elif score < 500:
        return "Beginner"
    elif score < 700:
        return "Trusted"
    elif score < 900:
        return "Veteran"
    return "Elite"


def gift_streak_reward_if_needed(user_id: int, new_streak: int):
    if new_streak == 15:
        existing = query(
            "SELECT id FROM user_cosmetics WHERE user_id = %s AND item_id = 'banner-rainfall'",
            (user_id,)
        )
        if not existing:
            execute(
                "INSERT INTO user_cosmetics (user_id, item_id, category) VALUES (%s,'banner-rainfall','banner_animation') ON CONFLICT DO NOTHING",
                (user_id,)
            )


def serialize_user(user: dict) -> dict:
    today = get_today()
    referral_bonus_until = user.get("referral_bonus_until")
    return {
        "id": user["id"],
        "email": user["email"],
        "name": user.get("name"),
        "handle": user.get("handle"),
        "avatar": user.get("avatar") or "🔥",
        "game": user.get("game"),
        "gameUid": user.get("game_uid"),
        "role": user.get("role"),
        "balance": float(user.get("balance") or 0),
        "silverCoins": user.get("silver_coins") or 0,
        "status": user.get("status"),
        "profileSetup": user.get("profile_setup"),
        "followersCount": user.get("followers_count") or 0,
        "followingCount": user.get("following_count") or 0,
        "instagram": user.get("instagram"),
        "discord": user.get("discord"),
        "x": user.get("x"),
        "youtube": user.get("youtube"),
        "twitch": user.get("twitch"),
        "referralCode": user.get("referral_code"),
        "referralBonusActive": bool(referral_bonus_until and str(referral_bonus_until) >= today),
        "referralBonusUntil": str(referral_bonus_until) if referral_bonus_until else None,
        "paidMatchesPlayed": user.get("paid_matches_played") or 0,
        "equippedFrame": user.get("equipped_frame"),
        "equippedBadge": user.get("equipped_badge"),
        "equippedHandleColor": user.get("equipped_handle_color"),
        "isEsportsPlayer": bool(user.get("is_esports_player")),
        "trustScore": user.get("trust_score") or 500,
        "trustTier": user.get("trust_tier") or "Trusted",
        "hostRatingAvg": float(user.get("host_rating_avg") or 0),
        "hostRatingCount": user.get("host_rating_count") or 0,
        "hostBadge": user.get("host_badge") or "New Host",
        "bio": user.get("bio"),
        "ingameRole": user.get("ingame_role"),
        "profileAnimation": user.get("profile_animation"),
        "profileColor": user.get("profile_color"),
        "gameIgn": user.get("game_ign"),
        "tournamentWins": user.get("tournament_wins") or 0,
        "state": user.get("state"),
        "city": user.get("city"),
        "loginStreak": user.get("login_streak") or 0,
        "maxStreak": user.get("max_streak") or 0,
    }


class SendRegisterOtpBody(BaseModel):
    email: str
    password: str
    referralCode: Optional[str] = None


@router.post("/api/auth/send-register-otp")
def send_register_otp(body: SendRegisterOtpBody):
    clean_expired_otps()
    if not body.email or not body.password:
        raise HTTPException(status_code=400, detail="Email and password required")
    if len(body.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    existing = query_one("SELECT id FROM users WHERE email = %s", (body.email.lower(),))
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    if body.referralCode and body.referralCode.strip():
        found = query_one("SELECT id FROM users WHERE LOWER(referral_code) = LOWER(%s)", (body.referralCode.strip(),))
        if not found:
            raise HTTPException(status_code=400, detail="Invalid referral code")

    otp = generate_otp()
    password_hash = hash_password(body.password)
    key = otp_key(body.email, "register")

    otp_store[key] = {
        "otp": otp,
        "expiry": (time.time() + 10 * 60) * 1000,
        "attempts": 0,
        "type": "register",
        "pending_data": {
            "email": body.email.lower(),
            "password_hash": password_hash,
            "referral_code": body.referralCode.strip() if body.referralCode else None,
        },
    }

    try:
        send_otp_email(body.email, otp, "register")
    except Exception:
        del otp_store[key]
        raise HTTPException(status_code=500, detail="Failed to send OTP email. Please try again.")

    return {"success": True, "message": "OTP sent to your email"}


class VerifyRegisterBody(BaseModel):
    email: str
    otp: str


@router.post("/api/auth/verify-register")
def verify_register(body: VerifyRegisterBody):
    if not body.email or not body.otp:
        raise HTTPException(status_code=400, detail="Email and OTP required")

    key = otp_key(body.email, "register")
    entry = otp_store.get(key)

    if not entry:
        raise HTTPException(status_code=400, detail="OTP not found or expired. Please request a new one.")
    if time.time() * 1000 > entry["expiry"]:
        del otp_store[key]
        raise HTTPException(status_code=400, detail="OTP expired. Please request a new one.")
    if entry["attempts"] >= 3:
        del otp_store[key]
        raise HTTPException(status_code=400, detail="Too many incorrect attempts. Please request a new OTP.")
    if entry["otp"] != body.otp.strip():
        entry["attempts"] += 1
        remaining = 3 - entry["attempts"]
        if remaining == 0:
            del otp_store[key]
            raise HTTPException(status_code=400, detail="Incorrect OTP. OTP has been invalidated after 3 failed attempts.")
        raise HTTPException(status_code=400, detail=f"Incorrect OTP. {remaining} attempt{'s' if remaining != 1 else ''} remaining.")

    pending = entry.get("pending_data")
    if not pending:
        del otp_store[key]
        raise HTTPException(status_code=400, detail="Invalid session. Please try again.")

    del otp_store[key]

    existing_user = query_one("SELECT id FROM users WHERE email = %s", (pending["email"],))
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")

    referrer = None
    if pending.get("referral_code"):
        referrer = query_one(
            "SELECT id FROM users WHERE LOWER(referral_code) = LOWER(%s)", (pending["referral_code"],)
        )

    rows = execute(
        "INSERT INTO users (email, password, role, status, profile_setup, balance) VALUES (%s,%s,'player','active',false,'0') RETURNING *",
        (pending["email"], pending["password_hash"])
    )
    user = rows[0] if rows else None
    if not user:
        raise HTTPException(status_code=500, detail="Failed to create user")

    referral_code = f"Tx-user{str(user['id']).zfill(3)}"
    execute("UPDATE users SET referral_code = %s WHERE id = %s", (referral_code, user["id"]))

    if referrer and referrer["id"] != user["id"]:
        execute("INSERT INTO referrals (referrer_id, referred_id) VALUES (%s,%s)", (referrer["id"], user["id"]))
        referrer_full = query_one("SELECT * FROM users WHERE id = %s", (referrer["id"],))
        today_str = get_today()
        already_shared = (
            referrer_full and
            referrer_full.get("daily_task_date") == today_str and
            (referrer_full.get("daily_invite_shared") or 0) >= 1
        )
        if not already_shared:
            execute(
                "UPDATE users SET daily_task_date=%s, daily_invite_shared=1, silver_coins=silver_coins+10 WHERE id=%s",
                (today_str, referrer["id"])
            )

    user_with_code = query_one("SELECT * FROM users WHERE id = %s", (user["id"],))
    token = create_token(user["id"])
    return {"user": serialize_user(user_with_code), "token": token}


class ForgotPasswordBody(BaseModel):
    email: str


@router.post("/api/auth/forgot-password")
def forgot_password(body: ForgotPasswordBody):
    clean_expired_otps()
    if not body.email:
        raise HTTPException(status_code=400, detail="Email required")

    user = query_one("SELECT id FROM users WHERE email = %s", (body.email.lower(),))
    if not user:
        return {"success": True, "message": "If that email exists, an OTP has been sent"}

    otp = generate_otp()
    key = otp_key(body.email, "reset")
    otp_store[key] = {"otp": otp, "expiry": (time.time() + 10 * 60) * 1000, "attempts": 0, "type": "reset"}

    try:
        send_otp_email(body.email, otp, "reset")
    except Exception:
        del otp_store[key]
        raise HTTPException(status_code=500, detail="Failed to send OTP email. Please try again.")

    return {"success": True, "message": "OTP sent to your email"}


class VerifyResetOtpBody(BaseModel):
    email: str
    otp: str


@router.post("/api/auth/verify-reset-otp")
def verify_reset_otp(body: VerifyResetOtpBody):
    if not body.email or not body.otp:
        raise HTTPException(status_code=400, detail="Email and OTP required")

    key = otp_key(body.email, "reset")
    entry = otp_store.get(key)

    if not entry:
        raise HTTPException(status_code=400, detail="OTP not found or expired. Please request a new one.")
    if time.time() * 1000 > entry["expiry"]:
        del otp_store[key]
        raise HTTPException(status_code=400, detail="OTP expired. Please request a new one.")
    if entry["attempts"] >= 3:
        del otp_store[key]
        raise HTTPException(status_code=400, detail="Too many incorrect attempts. Please request a new OTP.")
    if entry["otp"] != body.otp.strip():
        entry["attempts"] += 1
        remaining = 3 - entry["attempts"]
        if remaining == 0:
            del otp_store[key]
            raise HTTPException(status_code=400, detail="Incorrect OTP. OTP has been invalidated after 3 failed attempts.")
        raise HTTPException(status_code=400, detail=f"Incorrect OTP. {remaining} attempt{'s' if remaining != 1 else ''} remaining.")

    reset_token = jose_jwt.encode(
        {"email": body.email.lower(), "purpose": "reset", "exp": datetime.utcnow() + timedelta(minutes=15)},
        JWT_SECRET, algorithm="HS256"
    )
    del otp_store[key]
    return {"success": True, "resetToken": reset_token}


class ResetPasswordBody(BaseModel):
    resetToken: str
    newPassword: str


@router.post("/api/auth/reset-password")
def reset_password(body: ResetPasswordBody):
    if not body.resetToken or not body.newPassword:
        raise HTTPException(status_code=400, detail="Reset token and new password required")
    if len(body.newPassword) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    try:
        payload = jose_jwt.decode(body.resetToken, JWT_SECRET, algorithms=["HS256"])
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token. Please start over.")

    if payload.get("purpose") != "reset":
        raise HTTPException(status_code=400, detail="Invalid reset token.")

    user = query_one("SELECT * FROM users WHERE email = %s", (payload["email"],))
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    pw_hash = hash_password(body.newPassword)
    rows = execute("UPDATE users SET password = %s WHERE id = %s RETURNING *", (pw_hash, user["id"]))
    updated = rows[0] if rows else user
    token = create_token(updated["id"])
    return {"user": serialize_user(updated), "token": token}


class LoginBody(BaseModel):
    email: str
    password: str


@router.post("/api/auth/login")
def login(body: LoginBody):
    if not body.email or not body.password:
        raise HTTPException(status_code=400, detail="Email and password required")

    user = query_one("SELECT * FROM users WHERE email = %s", (body.email.lower(),))
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.get("password"):
        raise HTTPException(status_code=401, detail="This account uses Google Sign-In. Please use the Continue with Google button.")
    if not verify_password(body.password, user["password"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    today = get_today()
    is_first_login_today = user.get("last_login_date") != today
    updated_user = user
    if is_first_login_today:
        new_streak = compute_new_streak(user.get("last_login_date"), user.get("login_streak") or 0)
        new_max = max(new_streak, user.get("max_streak") or 0)
        rows = execute(
            "UPDATE users SET last_login_date=%s, silver_coins=silver_coins+10, login_streak=%s, max_streak=%s WHERE id=%s RETURNING *",
            (today, new_streak, new_max, user["id"])
        )
        updated_user = rows[0] if rows else user
        gift_streak_reward_if_needed(user["id"], new_streak)

    token = create_token(updated_user["id"])
    return {
        "user": serialize_user(updated_user),
        "token": token,
        "dailyLoginBonus": 10 if is_first_login_today else 0,
        "loginStreak": updated_user.get("login_streak") or 0,
    }


@router.get("/api/auth/me")
def get_me(user=Depends(get_current_user)):
    return serialize_user(user)


@router.post("/api/auth/logout")
def logout(user=Depends(get_current_user)):
    return {"success": True, "message": "Logged out"}


@router.post("/api/auth/daily-checkin")
def daily_checkin(user=Depends(get_current_user)):
    today = get_today()
    if user.get("last_login_date") == today:
        return {"claimed": False, "bonus": 0, "silverCoins": user.get("silver_coins") or 0, "loginStreak": user.get("login_streak") or 0}

    referral_bonus_until = user.get("referral_bonus_until")
    referral_bonus = 1 if referral_bonus_until and str(referral_bonus_until) >= today else 0
    total_bonus = 5 + referral_bonus
    new_streak = compute_new_streak(user.get("last_login_date"), user.get("login_streak") or 0)
    new_max = max(new_streak, user.get("max_streak") or 0)

    rows = execute(
        "UPDATE users SET last_login_date=%s, silver_coins=silver_coins+%s, login_streak=%s, max_streak=%s WHERE id=%s RETURNING *",
        (today, total_bonus, new_streak, new_max, user["id"])
    )
    updated = rows[0] if rows else user
    gift_streak_reward_if_needed(user["id"], new_streak)

    return {
        "claimed": True,
        "bonus": total_bonus,
        "referralBonus": referral_bonus,
        "silverCoins": updated.get("silver_coins") or 0,
        "loginStreak": new_streak,
        "streakReward": "banner-rainfall" if new_streak == 15 else None,
    }


@router.get("/api/auth/daily-tasks")
def daily_tasks(user=Depends(get_current_user)):
    today = get_today()
    daily_wins = user.get("daily_wins") or 0
    daily_paid = user.get("daily_paid_matches") or 0
    daily_invite = user.get("daily_invite_shared") or 0

    if user.get("daily_task_date") != today:
        execute(
            "UPDATE users SET daily_task_date=%s, daily_wins=0, daily_paid_matches=0, daily_tournament_wins=0, daily_invite_shared=0 WHERE id=%s",
            (today, user["id"])
        )
        daily_wins = 0
        daily_paid = 0
        daily_invite = 0

    return {
        "loginClaimed": user.get("last_login_date") == today,
        "loginStreak": user.get("login_streak") or 0,
        "maxStreak": user.get("max_streak") or 0,
        "freeMatchesToday": daily_wins,
        "freeMatchesClaimed": daily_wins >= 3,
        "paidMatchesToday": daily_paid,
        "paidMatchesClaimed": daily_paid >= 3,
        "tournamentWinsToday": (user.get("daily_tournament_wins") or 0) if user.get("daily_task_date") == today else 0,
        "tournamentWinsClaimed": user.get("daily_task_date") == today and (user.get("daily_tournament_wins") or 0) >= 5,
        "inviteClaimed": daily_invite >= 1,
    }


class SetupProfileBody(BaseModel):
    avatar: Optional[str] = None
    game: str
    name: str
    handle: str


@router.post("/api/auth/setup-profile")
def setup_profile(body: SetupProfileBody, user=Depends(get_current_user)):
    handle = re.sub(r"[^a-z0-9_]", "", body.handle.lower().replace(" ", "_"))
    if not handle or not body.game or not body.name:
        raise HTTPException(status_code=400, detail="All fields required")

    existing = query_one("SELECT id FROM users WHERE handle = %s", (handle,))
    if existing and existing["id"] != user["id"]:
        raise HTTPException(status_code=400, detail="Handle already taken")

    referral_code = f"Tx-{handle}{str(user['id']).zfill(3)}"
    bonus = 0 if user.get("profile_setup") else 20
    trust_score = min(1000, (user.get("trust_score") or 500) + bonus)
    trust_tier = trust_tier_from_score(trust_score)

    rows = execute(
        """UPDATE users SET avatar=%s, name=%s, game=%s, handle=%s, referral_code=%s,
           profile_setup=true, status='active', trust_score=%s, trust_tier=%s WHERE id=%s RETURNING *""",
        (body.avatar or "🔥", body.name, body.game, handle, referral_code, trust_score, trust_tier, user["id"])
    )
    if bonus > 0:
        execute(
            "INSERT INTO trust_score_events (user_id, event_type, point_change, reason) VALUES (%s,'profile_completed',%s,'Profile completed')",
            (user["id"], bonus)
        )
    updated = rows[0] if rows else user
    return serialize_user(updated)


class UpdateMeBody(BaseModel):
    name: Optional[str] = None
    handle: Optional[str] = None


@router.patch("/api/auth/me")
def update_me(body: UpdateMeBody, user=Depends(get_current_user)):
    if not (body.name or "").strip() and not (body.handle or "").strip():
        raise HTTPException(status_code=400, detail="Nothing to update")

    updates = []
    params = []
    if body.name and body.name.strip():
        updates.append("name = %s")
        params.append(body.name.strip())
    if body.handle and body.handle.strip():
        cleaned = re.sub(r"[^a-z0-9_]", "", body.handle.strip().lower().replace(" ", "_"))
        if not cleaned:
            raise HTTPException(status_code=400, detail="Invalid handle")
        existing = query_one("SELECT id FROM users WHERE handle = %s", (cleaned,))
        if existing and existing["id"] != user["id"]:
            raise HTTPException(status_code=400, detail="Handle already taken")
        updates.append("handle = %s")
        params.append(cleaned)

    params.append(user["id"])
    rows = execute(f"UPDATE users SET {', '.join(updates)} WHERE id = %s RETURNING *", params)
    updated = rows[0] if rows else user
    return serialize_user(updated)


@router.get("/api/auth/google")
def google_login():
    client_id = os.environ.get("GOOGLE_CLIENT_ID")
    if not client_id:
        raise HTTPException(status_code=503, detail="Google login is not configured")
    base_url = get_app_base_url()
    redirect_uri = f"{base_url}/api/auth/google/callback"
    params = "&".join([
        f"client_id={client_id}",
        f"redirect_uri={redirect_uri}",
        "response_type=code",
        "scope=openid+email+profile",
        "access_type=offline",
        "prompt=select_account",
    ])
    return RedirectResponse(f"https://accounts.google.com/o/oauth2/v2/auth?{params}")


@router.get("/api/auth/google/callback")
async def google_callback(code: Optional[str] = None, error: Optional[str] = None):
    import httpx
    base_url = get_app_base_url()
    if error or not code:
        return RedirectResponse(f"{base_url}/auth?error=google_cancelled")

    try:
        redirect_uri = f"{base_url}/api/auth/google/callback"
        async with httpx.AsyncClient() as client:
            token_res = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": os.environ.get("GOOGLE_CLIENT_ID", ""),
                    "client_secret": os.environ.get("GOOGLE_CLIENT_SECRET", ""),
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                }
            )
            token_data = token_res.json()
            if not token_data.get("access_token"):
                return RedirectResponse(f"{base_url}/auth?error=google_failed")

            user_info_res = await client.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {token_data['access_token']}"}
            )
            google_user = user_info_res.json()

        google_id = google_user.get("id")
        email = google_user.get("email")
        name = google_user.get("name")
        picture = google_user.get("picture")

        if not email:
            return RedirectResponse(f"{base_url}/auth?error=google_no_email")

        today = get_today()
        user = query_one(
            "SELECT * FROM users WHERE email = %s OR google_id = %s",
            (email.lower(), google_id)
        )

        daily_bonus = 0
        if user:
            patch_fields = []
            patch_params = []
            if not user.get("google_id"):
                patch_fields.append("google_id = %s")
                patch_params.append(google_id)
            if user.get("last_login_date") != today:
                new_streak = compute_new_streak(user.get("last_login_date"), user.get("login_streak") or 0)
                new_max = max(new_streak, user.get("max_streak") or 0)
                patch_fields += ["last_login_date = %s", "silver_coins = silver_coins + 10", "login_streak = %s", "max_streak = %s"]
                patch_params += [today, new_streak, new_max]
                daily_bonus = 10
                gift_streak_reward_if_needed(user["id"], new_streak)
            if patch_fields:
                patch_params.append(user["id"])
                rows = execute(f"UPDATE users SET {', '.join(patch_fields)} WHERE id = %s RETURNING *", patch_params)
                user = rows[0] if rows else user
        else:
            rows = execute(
                """INSERT INTO users (email, google_id, name, avatar, role, status, profile_setup, balance)
                   VALUES (%s,%s,%s,%s,'player','active',false,'0') RETURNING *""",
                (email.lower(), google_id, name, picture or "🔥")
            )
            user = rows[0] if rows else None
            if user:
                ref_code = f"Tx-user{str(user['id']).zfill(3)}"
                execute("UPDATE users SET referral_code = %s WHERE id = %s", (ref_code, user["id"]))
                user = query_one("SELECT * FROM users WHERE id = %s", (user["id"],))

        if not user:
            return RedirectResponse(f"{base_url}/auth?error=google_failed")

        token = create_token(user["id"])
        redirect_path = "/setup-profile" if not user.get("profile_setup") else "/"
        return RedirectResponse(f"{base_url}{redirect_path}?token={token}&dailyBonus={daily_bonus}")

    except Exception:
        return RedirectResponse(f"{base_url}/auth?error=google_failed")
