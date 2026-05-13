from fastapi import APIRouter, Depends, HTTPException
from auth_utils import get_current_user
from db import query, query_one, execute
from store_items import STORE_ITEMS

router = APIRouter()


@router.get("/api/store/items")
def get_store_items(user=Depends(get_current_user)):
    owned = query("SELECT item_id FROM user_cosmetics WHERE user_id = %s", (user["id"],))
    owned_set = {o["item_id"] for o in owned}

    user_data = query_one(
        "SELECT equipped_frame, equipped_badge, equipped_handle_color, profile_animation, early_bird FROM users WHERE id = %s",
        (user["id"],)
    )
    is_early_bird = bool(user_data and user_data.get("early_bird"))

    return {
        "items": STORE_ITEMS,
        "owned": [i["id"] for i in STORE_ITEMS] if is_early_bird else list(owned_set),
        "isEarlyBird": is_early_bird,
        "equipped": {
            "frame": user_data.get("equipped_frame") if user_data else None,
            "badge": user_data.get("equipped_badge") if user_data else None,
            "handle_color": user_data.get("equipped_handle_color") if user_data else None,
            "banner_animation": user_data.get("profile_animation") if user_data else None,
        },
    }


@router.post("/api/store/buy/{item_id}")
def buy_item(item_id: str, user=Depends(get_current_user)):
    item = next((i for i in STORE_ITEMS if i["id"] == item_id), None)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    existing = query_one(
        "SELECT id FROM user_cosmetics WHERE user_id = %s AND item_id = %s",
        (user["id"], item_id)
    )
    if existing:
        raise HTTPException(status_code=400, detail="You already own this item")

    fresh_user = query_one("SELECT balance, early_bird FROM users WHERE id = %s", (user["id"],))
    if fresh_user and fresh_user.get("early_bird"):
        execute(
            "INSERT INTO user_cosmetics (user_id, item_id, category) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
            (user["id"], item["id"], item["category"])
        )
        return {"success": True, "message": f"{item['name']} unlocked for free! (Early Bird perk 🐣)", "item": item}

    balance = float(fresh_user["balance"] or 0) if fresh_user else 0
    if balance < item["cost"]:
        raise HTTPException(
            status_code=400,
            detail=f"Not enough TournaX Coins. You need {item['cost']}, you have {int(balance)}."
        )

    execute(
        "UPDATE users SET balance = balance - %s WHERE id = %s AND balance >= %s",
        (item["cost"], user["id"], item["cost"])
    )
    execute(
        "INSERT INTO user_cosmetics (user_id, item_id, category) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
        (user["id"], item["id"], item["category"])
    )
    return {"success": True, "message": f"Purchased {item['name']}!", "item": item}


@router.post("/api/store/equip/{item_id}")
def equip_item(item_id: str, user=Depends(get_current_user)):
    item = next((i for i in STORE_ITEMS if i["id"] == item_id), None)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    fresh_user = query_one("SELECT early_bird FROM users WHERE id = %s", (user["id"],))
    is_early_bird = bool(fresh_user and fresh_user.get("early_bird"))

    if not is_early_bird:
        owned = query_one(
            "SELECT id FROM user_cosmetics WHERE user_id = %s AND item_id = %s",
            (user["id"], item_id)
        )
        if not owned:
            raise HTTPException(status_code=403, detail="You don't own this item")

    category = item["category"]
    col_map = {
        "frame": "equipped_frame",
        "badge": "equipped_badge",
        "handle_color": "equipped_handle_color",
        "banner_animation": "profile_animation",
    }
    col = col_map.get(category)
    if not col:
        raise HTTPException(status_code=400, detail="Unknown category")

    execute(f"UPDATE users SET {col} = %s WHERE id = %s", (item_id, user["id"]))
    return {"success": True, "message": f"Equipped {item['name']}!"}


@router.post("/api/store/unequip/{category}")
def unequip_item(category: str, user=Depends(get_current_user)):
    col_map = {
        "frame": "equipped_frame",
        "badge": "equipped_badge",
        "handle_color": "equipped_handle_color",
        "banner_animation": "profile_animation",
    }
    col = col_map.get(category)
    if not col:
        raise HTTPException(status_code=400, detail="Unknown category")
    execute(f"UPDATE users SET {col} = NULL WHERE id = %s", (user["id"],))
    return {"success": True}


@router.get("/api/store/my-cosmetics")
def my_cosmetics(user=Depends(get_current_user)):
    owned = query("SELECT * FROM user_cosmetics WHERE user_id = %s", (user["id"],))
    return [{"id": o["id"], "itemId": o["item_id"], "category": o["category"]} for o in owned]
