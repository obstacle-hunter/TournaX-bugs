import os
import json
import asyncio
from db import execute, query

VAPID_PUBLIC = os.environ.get("VAPID_PUBLIC_KEY")
VAPID_PRIVATE = os.environ.get("VAPID_PRIVATE_KEY")
VAPID_EMAIL = os.environ.get("VAPID_EMAIL", "mailto:admin@tournax.app")

_sio = None


def set_sio(sio):
    global _sio
    _sio = sio


def notify(user_id: int, type_: str, message: str, url: str = "/notifications"):
    rows = execute(
        "INSERT INTO notifications (user_id, type, message) VALUES (%s, %s, %s) RETURNING *",
        (user_id, type_, message)
    )
    inserted = rows[0] if rows else None

    if _sio and inserted:
        payload = {
            "id": inserted["id"],
            "type": type_,
            "message": message,
            "url": url,
            "read": False,
            "createdAt": inserted["created_at"].isoformat() if inserted.get("created_at") else None,
        }
        try:
            asyncio.get_event_loop().run_until_complete(
                _sio.emit("notification:new", payload, room=f"user-{user_id}")
            )
        except Exception:
            pass

    if VAPID_PUBLIC and VAPID_PRIVATE:
        try:
            from pywebpush import webpush, WebPushException
            subs = query("SELECT * FROM push_subscriptions WHERE user_id = %s", (user_id,))
            payload_str = json.dumps({"title": "TournaX", "body": message, "url": url})
            for sub in subs:
                try:
                    sub_data = sub["subscription"] if isinstance(sub["subscription"], dict) else json.loads(sub["subscription"])
                    webpush(
                        subscription_info=sub_data,
                        data=payload_str,
                        vapid_private_key=VAPID_PRIVATE,
                        vapid_claims={"sub": VAPID_EMAIL},
                    )
                except WebPushException as e:
                    if e.response and e.response.status_code in (404, 410):
                        execute("DELETE FROM push_subscriptions WHERE id = %s", (sub["id"],))
                except Exception:
                    pass
        except Exception:
            pass
