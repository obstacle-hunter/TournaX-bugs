import os
import re
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from auth_utils import get_current_user
from db import query, execute, execute_transaction

router = APIRouter()

SILVER_TO_GOLD_RATE = 100
GOLD_PER_CONVERSION = 1
MIN_ADD_BALANCE = 10


@router.get("/api/wallet")
def get_wallet(user=Depends(get_current_user)):
    add_history = query("SELECT * FROM add_balance_requests WHERE user_id = %s ORDER BY created_at DESC", (user["id"],))
    withdraw_history = query("SELECT * FROM withdrawal_requests WHERE user_id = %s ORDER BY created_at DESC", (user["id"],))
    escrow_txs = query(
        "SELECT * FROM match_escrow_transactions WHERE user_id = %s AND type IN ('entry_fee','prize_payout')",
        (user["id"],)
    )

    match_ids = list({t["match_id"] for t in escrow_txs})
    match_code_map = {}
    if match_ids:
        rows = query("SELECT id, code FROM matches WHERE id = ANY(%s)", (match_ids,))
        match_code_map = {r["id"]: r["code"] for r in rows}

    won_history = [
        {"id": t["id"], "amount": float(t["amount"] or 0),
         "matchCode": match_code_map.get(t["match_id"], str(t["match_id"])),
         "createdAt": t["created_at"].isoformat() if t.get("created_at") else None}
        for t in escrow_txs if t["type"] == "prize_payout"
    ]
    spent_history = [
        {"id": t["id"], "amount": float(t["amount"] or 0),
         "matchCode": match_code_map.get(t["match_id"], str(t["match_id"])),
         "createdAt": t["created_at"].isoformat() if t.get("created_at") else None}
        for t in escrow_txs if t["type"] == "entry_fee"
    ]

    earnings_history = []
    if user["role"] in ("host", "admin"):
        earnings = query("SELECT * FROM host_earnings WHERE host_id = %s ORDER BY created_at DESC", (user["id"],))
        earnings_history = [
            {"id": e["id"], "matchCode": e["match_code"],
             "amount": float(e["amount"] or 0),
             "createdAt": e["created_at"].isoformat() if e.get("created_at") else None}
            for e in earnings
        ]

    return {
        "balance": float(user["balance"] or 0),
        "silverCoins": user.get("silver_coins") or 0,
        "upiId": os.environ.get("ADMIN_UPI_ID", ""),
        "role": user["role"],
        "addBalanceHistory": [
            {"id": r["id"], "amount": float(r["amount"] or 0), "status": r["status"],
             "createdAt": r["created_at"].isoformat() if r.get("created_at") else None,
             "note": r.get("utr_number")}
            for r in add_history
        ],
        "withdrawalHistory": [
            {"id": r["id"], "amount": float(r["amount"] or 0), "status": r["status"],
             "createdAt": r["created_at"].isoformat() if r.get("created_at") else None,
             "note": r.get("upi_id")}
            for r in withdraw_history
        ],
        "wonHistory": won_history,
        "spentHistory": spent_history,
        "earningsHistory": earnings_history,
    }


class AddBalanceBody(BaseModel):
    utrNumber: str
    amount: float
    receiptUrl: str


@router.post("/api/wallet/add-balance")
def add_balance(body: AddBalanceBody, user=Depends(get_current_user)):
    normalized_utr = re.sub(r"\s+", "", body.utrNumber.strip()).upper()
    if not normalized_utr or not body.amount:
        raise HTTPException(status_code=400, detail="UTR and amount required")
    if not re.match(r"^[A-Z0-9\-]{6,30}$", normalized_utr):
        raise HTTPException(status_code=400, detail="Please enter a valid UTR/reference number")
    if not body.receiptUrl.strip():
        raise HTTPException(status_code=400, detail="Payment receipt is required")
    if body.amount < MIN_ADD_BALANCE:
        raise HTTPException(status_code=400, detail=f"Minimum add amount is {MIN_ADD_BALANCE} Gold Coins")

    existing = execute("SELECT id FROM add_balance_requests WHERE utr_number = %s", (normalized_utr,))
    if existing:
        raise HTTPException(status_code=409, detail="This UTR/reference number has already been submitted")

    try:
        execute(
            "INSERT INTO add_balance_requests (user_id, utr_number, amount, receipt_url, status) VALUES (%s,%s,%s,%s,'pending')",
            (user["id"], normalized_utr, str(body.amount), body.receiptUrl.strip())
        )
    except Exception as e:
        if "23505" in str(e):
            raise HTTPException(status_code=409, detail="This UTR/reference number has already been submitted")
        raise
    return {"success": True, "message": "Request submitted successfully"}


class WithdrawBody(BaseModel):
    amount: float
    upiId: str


@router.post("/api/wallet/withdraw")
def withdraw(body: WithdrawBody, user=Depends(get_current_user)):
    if not body.amount or not body.upiId:
        raise HTTPException(status_code=400, detail="Amount and UPI ID required")
    if body.amount <= 0:
        raise HTTPException(status_code=400, detail="Invalid amount")
    if body.amount < 10:
        raise HTTPException(status_code=400, detail="Minimum withdrawal amount is 10 Gold Coins")

    def txn(cur):
        cur.execute(
            "UPDATE users SET balance = balance - %s WHERE id = %s AND balance >= %s RETURNING balance",
            (body.amount, user["id"], body.amount)
        )
        rows = cur.fetchall()
        if not rows:
            raise HTTPException(status_code=400, detail="Insufficient balance")
        cur.execute(
            "INSERT INTO withdrawal_requests (user_id, amount, upi_id, status) VALUES (%s,%s,%s,'pending')",
            (user["id"], str(body.amount), body.upiId)
        )

    execute_transaction(txn)
    return {"success": True, "message": "Withdrawal requested"}


@router.post("/api/wallet/convert-silver")
def convert_silver(user=Depends(get_current_user)):
    current_silver = user.get("silver_coins") or 0
    if current_silver < SILVER_TO_GOLD_RATE:
        raise HTTPException(
            status_code=400,
            detail=f"You need at least {SILVER_TO_GOLD_RATE} Silver Coins to convert. You have {current_silver}."
        )
    batches = current_silver // SILVER_TO_GOLD_RATE
    silver_to_spend = batches * SILVER_TO_GOLD_RATE
    gold_to_earn = batches * GOLD_PER_CONVERSION

    result = execute(
        "UPDATE users SET silver_coins = silver_coins - %s, balance = balance + %s WHERE id = %s AND silver_coins >= %s RETURNING id",
        (silver_to_spend, gold_to_earn, user["id"], silver_to_spend)
    )
    if not result:
        raise HTTPException(status_code=400, detail="Insufficient Silver Coins. Please try again.")

    return {"success": True, "message": f"Converted {silver_to_spend} Silver Coins into {gold_to_earn} Gold Coins!"}
