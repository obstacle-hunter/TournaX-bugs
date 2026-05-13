from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional, List
from auth_utils import get_current_user
from db import query, query_one, execute, execute_transaction
from notify import notify

router = APIRouter()


@router.get("/api/auctions")
def get_auctions(user=Depends(get_current_user)):
    auctions = query("SELECT * FROM auctions ORDER BY created_at")
    result = []
    for a in auctions:
        teams = query("SELECT id FROM auction_teams WHERE auction_id = %s", (a["id"],))
        bids = query("SELECT amount FROM auction_bids WHERE auction_id = %s", (a["id"],))
        total_pool = sum(float(b["amount"] or 0) for b in bids)
        result.append({**a, "teamsCount": len(teams), "totalPool": total_pool})
    return result


@router.get("/api/auctions/my-history")
def my_auction_history(user=Depends(get_current_user)):
    my_bids = query("SELECT DISTINCT auction_id FROM auction_bids WHERE user_id = %s", (user["id"],))
    auction_ids = [b["auction_id"] for b in my_bids]
    if not auction_ids:
        return []
    id_list = ",".join(str(i) for i in auction_ids)
    auctions = query(f"SELECT * FROM auctions WHERE id IN ({id_list}) AND status='completed' ORDER BY created_at")
    result = []
    for a in auctions:
        teams = query("SELECT id FROM auction_teams WHERE auction_id = %s", (a["id"],))
        bids = query("SELECT amount, user_id FROM auction_bids WHERE auction_id = %s", (a["id"],))
        my_bids_for = [b for b in bids if b["user_id"] == user["id"]]
        total_pool = sum(float(b["amount"] or 0) for b in bids)
        my_total = sum(float(b["amount"] or 0) for b in my_bids_for)
        result_row = query_one("SELECT * FROM auction_results WHERE auction_id = %s", (a["id"],))
        result.append({**a, "teamsCount": len(teams), "totalPool": total_pool, "myTotalBid": my_total, "result": result_row})
    return result


@router.get("/api/auctions/{auction_id}")
def get_auction(auction_id: int, user=Depends(get_current_user)):
    auction = query_one("SELECT * FROM auctions WHERE id = %s", (auction_id,))
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found")

    teams = query("SELECT * FROM auction_teams WHERE auction_id = %s ORDER BY display_order", (auction_id,))
    players = query("SELECT * FROM auction_players WHERE auction_id = %s ORDER BY position", (auction_id,))
    bids = query("SELECT * FROM auction_bids WHERE auction_id = %s", (auction_id,))

    team_bid_totals = {}
    user_bids = {}
    total_pool = 0
    for bid in bids:
        amt = float(bid["amount"] or 0)
        team_bid_totals[bid["team_id"]] = team_bid_totals.get(bid["team_id"], 0) + amt
        total_pool += amt
        if bid["user_id"] == user["id"]:
            user_bids[bid["team_id"]] = user_bids.get(bid["team_id"], 0) + amt

    teams_with_details = [
        {**t,
         "players": [p for p in players if p["team_id"] == t["id"]],
         "totalBidAmount": team_bid_totals.get(t["id"], 0),
         "myBidAmount": user_bids.get(t["id"], 0)}
        for t in teams
    ]

    result = None
    if auction.get("status") == "completed":
        result = query_one("SELECT * FROM auction_results WHERE auction_id = %s", (auction_id,))

    return {**auction, "teams": teams_with_details, "totalPool": total_pool, "result": result}


class CreateAuctionBody(BaseModel):
    title: str
    tournamentName: str
    startTime: Optional[str] = None
    endTime: Optional[str] = None
    bannerUrl: Optional[str] = None


@router.post("/api/auctions")
def create_auction(body: CreateAuctionBody, user=Depends(get_current_user)):
    if user["role"] not in ("admin", "host"):
        raise HTTPException(status_code=403, detail="Admin only")
    if not body.title or not body.tournamentName:
        raise HTTPException(status_code=400, detail="title and tournamentName are required")
    rows = execute(
        "INSERT INTO auctions (title, tournament_name, host_id, banner_url, start_time, end_time, status) VALUES (%s,%s,%s,%s,%s,%s,'upcoming') RETURNING *",
        (body.title, body.tournamentName, user["id"], body.bannerUrl, body.startTime, body.endTime)
    )
    return rows[0] if rows else {}


class UpdateAuctionBody(BaseModel):
    title: Optional[str] = None
    tournamentName: Optional[str] = None
    startTime: Optional[str] = None
    endTime: Optional[str] = None
    bannerUrl: Optional[str] = None
    status: Optional[str] = None


@router.patch("/api/auctions/{auction_id}")
def update_auction(auction_id: int, body: UpdateAuctionBody, user=Depends(get_current_user)):
    auction = query_one("SELECT * FROM auctions WHERE id = %s", (auction_id,))
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found")
    if auction["host_id"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")

    updates = []
    params = []
    if body.title is not None:
        updates.append("title = %s"); params.append(body.title)
    if body.tournamentName is not None:
        updates.append("tournament_name = %s"); params.append(body.tournamentName)
    if body.startTime is not None:
        updates.append("start_time = %s"); params.append(body.startTime)
    if body.endTime is not None:
        updates.append("end_time = %s"); params.append(body.endTime)
    if body.bannerUrl is not None:
        updates.append("banner_url = %s"); params.append(body.bannerUrl)
    if body.status is not None:
        updates.append("status = %s"); params.append(body.status)

    if not updates:
        return auction
    params.append(auction_id)
    rows = execute(f"UPDATE auctions SET {', '.join(updates)} WHERE id = %s RETURNING *", params)
    return rows[0] if rows else auction


@router.delete("/api/auctions/{auction_id}")
def delete_auction(auction_id: int, user=Depends(get_current_user)):
    auction = query_one("SELECT * FROM auctions WHERE id = %s", (auction_id,))
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found")
    if auction["host_id"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")
    execute("DELETE FROM auction_bids WHERE auction_id = %s", (auction_id,))
    execute("DELETE FROM auction_players WHERE auction_id = %s", (auction_id,))
    execute("DELETE FROM auction_teams WHERE auction_id = %s", (auction_id,))
    execute("DELETE FROM auction_results WHERE auction_id = %s", (auction_id,))
    execute("DELETE FROM auctions WHERE id = %s", (auction_id,))
    return {"success": True}


class CreateTeamBody(BaseModel):
    name: str
    logoUrl: Optional[str] = None
    description: Optional[str] = None
    displayOrder: Optional[int] = 0


@router.post("/api/auctions/{auction_id}/teams")
def create_team(auction_id: int, body: CreateTeamBody, user=Depends(get_current_user)):
    if user["role"] not in ("admin", "host"):
        raise HTTPException(status_code=403, detail="Admin only")
    rows = execute(
        "INSERT INTO auction_teams (auction_id, name, logo_url, description, display_order) VALUES (%s,%s,%s,%s,%s) RETURNING *",
        (auction_id, body.name, body.logoUrl, body.description, body.displayOrder or 0)
    )
    return rows[0] if rows else {}


@router.delete("/api/auctions/{auction_id}/teams/{team_id}")
def delete_team(auction_id: int, team_id: int, user=Depends(get_current_user)):
    if user["role"] not in ("admin", "host"):
        raise HTTPException(status_code=403, detail="Admin only")
    execute("DELETE FROM auction_players WHERE team_id = %s AND auction_id = %s", (team_id, auction_id))
    execute("DELETE FROM auction_teams WHERE id = %s AND auction_id = %s", (team_id, auction_id))
    return {"success": True}


class CreatePlayerBody(BaseModel):
    name: str
    role: Optional[str] = None
    stats: Optional[str] = None
    imageUrl: Optional[str] = None
    position: Optional[int] = 0
    teamId: Optional[int] = None


@router.post("/api/auctions/{auction_id}/players")
def create_player(auction_id: int, body: CreatePlayerBody, user=Depends(get_current_user)):
    if user["role"] not in ("admin", "host"):
        raise HTTPException(status_code=403, detail="Admin only")
    rows = execute(
        "INSERT INTO auction_players (auction_id, team_id, name, role, stats, image_url, position) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (auction_id, body.teamId, body.name, body.role, body.stats, body.imageUrl, body.position or 0)
    )
    return rows[0] if rows else {}


class PlaceBidBody(BaseModel):
    teamId: int
    amount: float


@router.post("/api/auctions/{auction_id}/bid")
def place_bid(auction_id: int, body: PlaceBidBody, user=Depends(get_current_user)):
    auction = query_one("SELECT * FROM auctions WHERE id = %s", (auction_id,))
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found")
    if auction.get("status") != "live":
        raise HTTPException(status_code=400, detail="Auction is not live")

    team = query_one("SELECT * FROM auction_teams WHERE id = %s AND auction_id = %s", (body.teamId, auction_id))
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    if body.amount <= 0:
        raise HTTPException(status_code=400, detail="Bid amount must be positive")

    def txn(cur):
        cur.execute(
            "UPDATE users SET balance = balance - %s WHERE id = %s AND balance >= %s RETURNING balance",
            (body.amount, user["id"], body.amount)
        )
        if not cur.fetchone():
            raise HTTPException(status_code=400, detail="Insufficient balance")
        cur.execute(
            "INSERT INTO auction_bids (auction_id, team_id, user_id, amount) VALUES (%s,%s,%s,%s)",
            (auction_id, body.teamId, user["id"], str(body.amount))
        )

    execute_transaction(txn)
    return {"success": True, "message": f"Bid of {body.amount} GC placed on {team['name']}!"}


class CompleteAuctionBody(BaseModel):
    winningTeamId: int


@router.post("/api/auctions/{auction_id}/complete")
def complete_auction(auction_id: int, body: CompleteAuctionBody, user=Depends(get_current_user)):
    if user["role"] not in ("admin", "host"):
        raise HTTPException(status_code=403, detail="Admin only")

    auction = query_one("SELECT * FROM auctions WHERE id = %s", (auction_id,))
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found")
    if auction.get("status") == "completed":
        raise HTTPException(status_code=400, detail="Auction already completed")

    winning_team = query_one("SELECT * FROM auction_teams WHERE id = %s AND auction_id = %s", (body.winningTeamId, auction_id))
    if not winning_team:
        raise HTTPException(status_code=404, detail="Winning team not found")

    all_bids = query("SELECT * FROM auction_bids WHERE auction_id = %s", (auction_id,))
    winning_bids = [b for b in all_bids if b["team_id"] == body.winningTeamId]
    total_pool = sum(float(b["amount"] or 0) for b in all_bids)
    winners_total = sum(float(b["amount"] or 0) for b in winning_bids)

    rewards = {}
    if winners_total > 0:
        for bid in winning_bids:
            uid = bid["user_id"]
            share = float(bid["amount"] or 0) / winners_total
            rewards[uid] = rewards.get(uid, 0) + share * total_pool

    def txn(cur):
        cur.execute("UPDATE auctions SET status='completed' WHERE id = %s", (auction_id,))
        cur.execute(
            "INSERT INTO auction_results (auction_id, winning_team_id, winning_team_name, total_pool) VALUES (%s,%s,%s,%s)",
            (auction_id, body.winningTeamId, winning_team["name"], str(total_pool))
        )
        for uid, reward in rewards.items():
            cur.execute(
                "UPDATE users SET balance = balance + %s WHERE id = %s",
                (round(reward, 2), uid)
            )

    execute_transaction(txn)

    for uid in rewards:
        try:
            notify(uid, "auction_won", f"Congratulations! Your team '{winning_team['name']}' won! You earned {round(rewards[uid], 2)} GC!", "/wallet")
        except Exception:
            pass

    return {"success": True, "winningTeam": winning_team["name"], "totalPool": total_pool, "rewards": rewards}
