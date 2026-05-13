from fastapi import APIRouter, Depends, Query
from typing import Optional
from auth_utils import get_current_user
from db import query
from datetime import datetime, timedelta

router = APIRouter()


@router.get("/api/leaderboard")
def get_leaderboard(
    game: Optional[str] = Query(None),
    type: str = Query("wins"),
    timeframe: str = Query("all"),
    scope: str = Query("national"),
    state: Optional[str] = Query(None),
    user=Depends(get_current_user),
):
    week_ago = (datetime.utcnow() - timedelta(days=7)).isoformat()

    match_ids = None
    if game and game != "all" or timeframe == "week":
        conds = []
        params = []
        if game and game != "all":
            conds.append("game = %s")
            params.append(game)
        if timeframe == "week":
            conds.append("created_at >= %s")
            params.append(week_ago)
        where = " AND ".join(conds)
        match_rows = query(f"SELECT id FROM matches WHERE {where}", params)
        match_ids = [r["id"] for r in match_rows]
        if not match_ids:
            return []

    user_conds = ["role = 'player'"]
    user_params = []
    if scope == "state" and state:
        user_conds.append("state = %s")
        user_params.append(state)
    user_where = " AND ".join(user_conds)

    if type in ("trust", "elo"):
        order_col = "elo" if type == "elo" else "trust_score"
        rows = query(
            f"""SELECT id, name, handle, avatar, game, state, city,
                trust_score, trust_tier, elo, elo_tier,
                paid_matches_played, tournament_wins
                FROM users WHERE {user_where}
                ORDER BY {order_col} DESC NULLS LAST LIMIT 50""",
            user_params
        )
        return [
            {**r, "avatar": r["avatar"] or "🔥", "rank": i + 1,
             "totalMatches": r["paid_matches_played"] or 0,
             "wins": r["tournament_wins"] or 0, "totalEarnings": 0}
            for i, r in enumerate(rows)
        ]

    part_join = ""
    if match_ids:
        id_list = ",".join(str(x) for x in match_ids)
        part_join = f"LEFT JOIN match_participants mp ON mp.user_id = u.id AND mp.match_id IN ({id_list})"
    else:
        part_join = "LEFT JOIN match_participants mp ON mp.user_id = u.id"

    rows = query(
        f"""SELECT u.id, u.name, u.handle, u.avatar, u.game, u.state, u.city,
            u.trust_score, u.trust_tier, u.elo, u.elo_tier,
            COUNT(mp.id)::int AS total_matches,
            COUNT(CASE WHEN mp.rank = 1 THEN 1 END)::int AS wins,
            COALESCE(SUM(mp.reward::numeric), 0) AS total_earnings
            FROM users u
            {part_join}
            WHERE {user_where.replace('role', 'u.role').replace('state', 'u.state')}
            GROUP BY u.id, u.name, u.handle, u.avatar, u.game, u.state, u.city,
            u.trust_score, u.trust_tier, u.elo, u.elo_tier
            LIMIT 200""",
        user_params
    )

    if type == "earnings":
        rows.sort(key=lambda r: float(r["total_earnings"] or 0), reverse=True)
    elif type == "matches":
        rows.sort(key=lambda r: r["total_matches"] or 0, reverse=True)
    else:
        rows.sort(key=lambda r: r["wins"] or 0, reverse=True)

    return [
        {**r, "avatar": r["avatar"] or "🔥",
         "totalEarnings": float(r["total_earnings"] or 0),
         "totalMatches": r["total_matches"] or 0,
         "rank": i + 1}
        for i, r in enumerate(rows[:50])
    ]


@router.get("/api/leaderboard/states")
def get_state_leaderboard(
    game: Optional[str] = Query(None),
    type: str = Query("wins"),
    user=Depends(get_current_user),
):
    if type == "trust":
        rows = query(
            """SELECT state, COUNT(*)::int AS player_count,
               AVG(trust_score)::int AS avg_trust,
               (array_agg(name ORDER BY trust_score DESC))[1] AS top_player,
               (array_agg(avatar ORDER BY trust_score DESC))[1] AS top_avatar
               FROM users WHERE role = 'player' AND state IS NOT NULL
               GROUP BY state ORDER BY avg_trust DESC NULLS LAST LIMIT 36"""
        )
        return [{"rank": i + 1, "score": r["avg_trust"], **r} for i, r in enumerate(rows)]

    match_ids = None
    if game and game != "all":
        match_rows = query("SELECT id FROM matches WHERE game = %s", (game,))
        match_ids = [r["id"] for r in match_rows]
        if not match_ids:
            return []

    if match_ids:
        id_list = ",".join(str(x) for x in match_ids)
        part_join = f"LEFT JOIN match_participants mp ON mp.user_id = u.id AND mp.match_id IN ({id_list})"
    else:
        part_join = "LEFT JOIN match_participants mp ON mp.user_id = u.id"

    rows = query(
        f"""SELECT u.state,
            COUNT(DISTINCT u.id)::int AS player_count,
            COUNT(CASE WHEN mp.rank = 1 THEN 1 END)::int AS total_wins,
            COUNT(mp.id)::int AS total_matches,
            COALESCE(SUM(mp.reward::numeric), 0) AS total_earnings,
            (array_agg(u.name ORDER BY COUNT(CASE WHEN mp.rank = 1 THEN 1 END) DESC))[1] AS top_player,
            (array_agg(u.avatar ORDER BY COUNT(CASE WHEN mp.rank = 1 THEN 1 END) DESC))[1] AS top_avatar
            FROM users u {part_join}
            WHERE u.role = 'player' AND u.state IS NOT NULL
            GROUP BY u.state LIMIT 100"""
    )

    if type == "earnings":
        rows.sort(key=lambda r: float(r["total_earnings"] or 0), reverse=True)
    elif type == "matches":
        rows.sort(key=lambda r: r["total_matches"] or 0, reverse=True)
    else:
        rows.sort(key=lambda r: r["total_wins"] or 0, reverse=True)

    return [
        {**r,
         "rank": i + 1,
         "totalEarnings": float(r["total_earnings"] or 0),
         "score": float(r["total_earnings"] or 0) if type == "earnings"
                  else (r["total_matches"] if type == "matches" else r["total_wins"])}
        for i, r in enumerate(rows[:36])
    ]
