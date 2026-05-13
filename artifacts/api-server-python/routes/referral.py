from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from auth_utils import get_current_user
from db import query, query_one, execute
from datetime import date

router = APIRouter()


class ApplyReferralBody(BaseModel):
    code: str


@router.post("/api/referral/apply")
def apply_referral(body: ApplyReferralBody, user=Depends(get_current_user)):
    if user["role"] != "player":
        raise HTTPException(status_code=403, detail="Only players can use referral codes")

    existing = query("SELECT id FROM referrals WHERE referred_id = %s", (user["id"],))
    if existing:
        raise HTTPException(status_code=400, detail="You have already used a referral code")

    code = body.code.strip()
    if not code:
        raise HTTPException(status_code=400, detail="Referral code is required")

    referrer = query_one("SELECT * FROM users WHERE LOWER(referral_code) = LOWER(%s)", (code,))
    if not referrer:
        raise HTTPException(status_code=404, detail="Invalid referral code")
    if referrer["id"] == user["id"]:
        raise HTTPException(status_code=400, detail="You cannot use your own referral code")

    execute(
        "INSERT INTO referrals (referrer_id, referred_id) VALUES (%s, %s)",
        (referrer["id"], user["id"])
    )
    return {"success": True, "message": "Referral code applied! Play 5 paid matches to unlock your bonus."}


@router.get("/api/referral/stats")
def referral_stats(user=Depends(get_current_user)):
    referrals = query("SELECT * FROM referrals WHERE referrer_id = %s", (user["id"],))
    total = len(referrals)
    completed = sum(1 for r in referrals if r.get("completed"))
    pending = total - completed

    my_referral = query("SELECT * FROM referrals WHERE referred_id = %s", (user["id"],))
    used_code = len(my_referral) > 0
    my_referral_completed = my_referral[0]["completed"] if my_referral else False

    today = date.today().isoformat()
    bonus_until = user.get("referral_bonus_until")
    bonus_active = bool(bonus_until and str(bonus_until) >= today)

    return {
        "myCode": user.get("referral_code"),
        "totalReferrals": total,
        "completedReferrals": completed,
        "pendingReferrals": pending,
        "usedCode": used_code,
        "myReferralCompleted": my_referral_completed,
        "bonusActive": bonus_active,
        "bonusUntil": str(bonus_until) if bonus_until else None,
        "paidMatchesPlayed": user.get("paid_matches_played") or 0,
    }
