import os
import json
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import Optional
from auth_utils import get_current_user
from db import execute, query_one

router = APIRouter()


@router.get("/api/push/vapid-key")
def get_vapid_key():
    key = os.environ.get("VAPID_PUBLIC_KEY")
    if not key:
        from fastapi import HTTPException
        raise HTTPException(status_code=500, detail="Push notifications not configured")
    return {"publicKey": key}


class SubscribeBody(BaseModel):
    subscription: dict


@router.post("/api/push/subscribe")
def subscribe(body: SubscribeBody, user=Depends(get_current_user)):
    sub = body.subscription
    if not sub.get("endpoint"):
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="Invalid subscription")
    execute(
        """
        INSERT INTO push_subscriptions (user_id, endpoint, subscription)
        VALUES (%s, %s, %s)
        ON CONFLICT (endpoint) DO UPDATE SET user_id = %s, subscription = %s
        """,
        (user["id"], sub["endpoint"], json.dumps(sub), user["id"], json.dumps(sub))
    )
    return {"success": True}


class UnsubscribeBody(BaseModel):
    endpoint: Optional[str] = None


@router.delete("/api/push/unsubscribe")
def unsubscribe(body: UnsubscribeBody, user=Depends(get_current_user)):
    if body.endpoint:
        execute(
            "DELETE FROM push_subscriptions WHERE user_id = %s AND endpoint = %s",
            (user["id"], body.endpoint)
        )
    else:
        execute("DELETE FROM push_subscriptions WHERE user_id = %s", (user["id"],))
    return {"success": True}


@router.post("/api/notifications/read-all")
def read_all_notifications(user=Depends(get_current_user)):
    execute("UPDATE notifications SET read = true WHERE user_id = %s", (user["id"],))
    return {"success": True}


@router.delete("/api/notifications/clear-all")
def clear_all_notifications(user=Depends(get_current_user)):
    execute("DELETE FROM notifications WHERE user_id = %s", (user["id"],))
    return {"success": True}
