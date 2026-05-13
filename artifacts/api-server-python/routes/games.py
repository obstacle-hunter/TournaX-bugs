from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from auth_utils import get_current_user, require_admin
from db import query, query_one, execute

router = APIRouter()


def serialize_game(game: dict) -> dict:
    modes = query("SELECT id, name, team_size FROM game_modes WHERE game_id = %s", (game["id"],))
    return {
        "id": game["id"],
        "name": game["name"],
        "modes": [{"id": m["id"], "name": m["name"], "teamSize": m["team_size"]} for m in modes],
    }


@router.get("/api/games")
def get_games(user=Depends(get_current_user)):
    games = query("SELECT * FROM games ORDER BY name")
    return [serialize_game(g) for g in games]


class CreateGameBody(BaseModel):
    name: str


@router.post("/api/admin/games")
def create_game(body: CreateGameBody, user=Depends(require_admin)):
    if not body.name:
        raise HTTPException(status_code=400, detail="Game name required")
    existing = query_one("SELECT id FROM games WHERE name = %s", (body.name,))
    if existing:
        raise HTTPException(status_code=400, detail="Game already exists")
    rows = execute("INSERT INTO games (name) VALUES (%s) RETURNING *", (body.name,))
    return serialize_game(rows[0]) if rows else {}


@router.delete("/api/admin/games/{game_id}")
def delete_game(game_id: int, user=Depends(require_admin)):
    execute("DELETE FROM game_modes WHERE game_id = %s", (game_id,))
    execute("DELETE FROM games WHERE id = %s", (game_id,))
    return {"success": True}


class CreateModeBody(BaseModel):
    name: str
    teamSize: Optional[int] = 1


@router.post("/api/admin/games/{game_id}/modes")
def create_mode(game_id: int, body: CreateModeBody, user=Depends(require_admin)):
    if not body.name:
        raise HTTPException(status_code=400, detail="Mode name required")
    rows = execute(
        "INSERT INTO game_modes (game_id, name, team_size) VALUES (%s, %s, %s) RETURNING *",
        (game_id, body.name, body.teamSize or 1)
    )
    m = rows[0] if rows else {}
    return {"id": m.get("id"), "name": m.get("name"), "teamSize": m.get("team_size")}


@router.delete("/api/admin/games/{game_id}/modes/{mode_id}")
def delete_mode(game_id: int, mode_id: int, user=Depends(require_admin)):
    execute("DELETE FROM game_modes WHERE id = %s", (mode_id,))
    return {"success": True}
