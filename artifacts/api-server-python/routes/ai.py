import os
import base64
import json
import re
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from auth_utils import get_current_user
from db import query, query_one, execute

router = APIRouter()

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")


def get_gemini():
    try:
        import google.generativeai as genai
        genai.configure(api_key=GEMINI_API_KEY)
        return genai
    except Exception:
        return None


class VerifyGameBody(BaseModel):
    imageBase64: str
    gameCode: str
    contentType: Optional[str] = "image/jpeg"


@router.post("/api/ai/verify-game")
async def verify_game(body: VerifyGameBody, user=Depends(get_current_user)):
    if not GEMINI_API_KEY:
        raise HTTPException(status_code=503, detail="AI verification not configured")

    # Validate base64 image
    try:
        image_data = base64.b64decode(body.imageBase64)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid image data")

    if len(image_data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image too large")

    # Validate content type
    allowed_types = {"image/jpeg", "image/png", "image/webp"}
    content_type = body.contentType or "image/jpeg"
    if content_type not in allowed_types:
        raise HTTPException(status_code=400, detail="Only JPG, PNG, WebP allowed")

    genai = get_gemini()
    if not genai:
        raise HTTPException(status_code=503, detail="AI not available")

    prompt = f"""Look at this gaming profile screenshot. 
The player was asked to add the code '{body.gameCode}' to their in-game name.

1. Does the screenshot show the in-game name containing '{body.gameCode}'? Answer only YES or NO.
2. What is the player's in-game name (IGN)? Extract the full IGN.
3. What is the player's UID/ID if visible? Extract it or say NOT_FOUND.

Respond in JSON format exactly:
{{"verified": true/false, "ign": "extracted_ign_or_empty", "uid": "extracted_uid_or_empty"}}"""

    try:
        model = genai.GenerativeModel("gemini-2.5-flash-preview-04-17")
        response = model.generate_content([
            {"mime_type": content_type, "data": body.imageBase64},
            prompt
        ])
        text = response.text.strip()
        json_match = re.search(r'\{.*\}', text, re.DOTALL)
        if json_match:
            result = json.loads(json_match.group())
            verified = bool(result.get("verified"))
            ign = result.get("ign", "").strip() or None
            uid = result.get("uid", "").strip()
            uid = None if not uid or uid.upper() == "NOT_FOUND" else uid

            if verified:
                updates = ["is_verified = true"]
                params = []
                if ign:
                    updates.append("game_ign = %s")
                    params.append(ign)
                if uid:
                    updates.append("game_uid = %s")
                    params.append(uid)
                params.append(user["id"])
                execute(f"UPDATE users SET {', '.join(updates)} WHERE id = %s", params)

            return {"verified": verified, "ign": ign, "uid": uid}
        else:
            return {"verified": False, "ign": None, "uid": None}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI verification failed: {str(e)}")


@router.get("/api/ai/verification-code")
def get_verification_code(user=Depends(get_current_user)):
    existing = query_one("SELECT * FROM users WHERE id = %s", (user["id"],))
    if existing and existing.get("verification_code"):
        return {"code": existing["verification_code"], "isVerified": bool(existing.get("is_verified"))}

    import random
    code = f"#TX-{random.randint(1000, 9999)}"
    execute("UPDATE users SET verification_code = %s WHERE id = %s", (code, user["id"]))
    return {"code": code, "isVerified": False}


class AiChatBody(BaseModel):
    message: str
    history: Optional[list] = None


@router.post("/api/ai/coach")
async def ai_coach(body: AiChatBody, user=Depends(get_current_user)):
    if not GEMINI_API_KEY:
        raise HTTPException(status_code=503, detail="AI coach not configured")

    if not body.message.strip():
        raise HTTPException(status_code=400, detail="Message required")

    genai = get_gemini()
    if not genai:
        raise HTTPException(status_code=503, detail="AI not available")

    # Save user message
    execute(
        "INSERT INTO gemini_messages (user_id, role, content) VALUES (%s, 'user', %s)",
        (user["id"], body.message.strip())
    )

    # Build history
    history = body.history or []
    recent = query(
        "SELECT role, content FROM gemini_messages WHERE user_id = %s ORDER BY created_at DESC LIMIT 20",
        (user["id"],)
    )
    recent.reverse()

    chat_history = [
        {"role": "user" if m["role"] == "user" else "model", "parts": [m["content"]]}
        for m in recent[:-1]
    ]

    system_prompt = f"""You are an expert esports coach and gaming advisor for TournaX, a competitive gaming platform.
The player's name is {user.get('name') or 'Player'} and they play {user.get('game') or 'various games'}.
Provide concise, actionable gaming advice. Be encouraging and specific."""

    try:
        model = genai.GenerativeModel("gemini-2.5-flash-preview-04-17", system_instruction=system_prompt)
        chat = model.start_chat(history=chat_history)
        response = chat.send_message(body.message.strip())
        reply = response.text.strip()

        execute(
            "INSERT INTO gemini_messages (user_id, role, content) VALUES (%s, 'model', %s)",
            (user["id"], reply)
        )
        return {"reply": reply}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI coach error: {str(e)}")


@router.get("/api/ai/coach/history")
def get_coach_history(user=Depends(get_current_user)):
    messages = query(
        "SELECT id, role, content, created_at FROM gemini_messages WHERE user_id = %s ORDER BY created_at",
        (user["id"],)
    )
    return [
        {**m, "createdAt": m["created_at"].isoformat() if m.get("created_at") else None}
        for m in messages
    ]


@router.delete("/api/ai/coach/history")
def clear_coach_history(user=Depends(get_current_user)):
    execute("DELETE FROM gemini_messages WHERE user_id = %s", (user["id"],))
    return {"success": True}
