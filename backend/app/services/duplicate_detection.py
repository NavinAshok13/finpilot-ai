"""Duplicate transaction detection.

Checks:
1. Exact idempotency_key match (SMS/API replay protection)
2. Exact transaction_reference match (when non-empty)
3. Composite match: same user, account, amount, date within +/- 1 day,
   type, and similar description (flagged as reviewable, never blindly dropped).
"""

import difflib
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.decimal_utils import to_money
from app.models.transaction import Transaction


def _normalize_text(value: str | None) -> str:
    return " ".join((value or "").lower().strip().split())


def find_duplicate_match(
    db: Session,
    user_id: UUID,
    account_id: UUID,
    amount: Decimal,
    tx_date: date,
    description: str,
    tx_type: str,
    transaction_reference: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    exclude_id: Optional[UUID] = None,
) -> tuple[Optional[Transaction], Optional[str]]:
    amt = to_money(amount)

    # 1. Idempotency key
    if idempotency_key:
        stmt = select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.idempotency_key == idempotency_key,
        )
        if exclude_id:
            stmt = stmt.where(Transaction.id != exclude_id)
        match = db.scalars(stmt).first()
        if match:
            return match, "Exact idempotency key match (already synchronized)"

    # 2. Reference ID
    ref_clean = (transaction_reference or "").strip()
    if ref_clean:
        stmt = select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.transaction_reference == ref_clean,
            Transaction.amount == amt,
        )
        if exclude_id:
            stmt = stmt.where(Transaction.id != exclude_id)
        match = db.scalars(stmt).first()
        if match:
            return match, f"Matching reference ID ({ref_clean}) and amount"

    # 3. Composite heuristic
    start_date = tx_date - timedelta(days=1)
    end_date = tx_date + timedelta(days=1)
    stmt = select(Transaction).where(
        Transaction.user_id == user_id,
        Transaction.account_id == account_id,
        Transaction.amount == amt,
        Transaction.transaction_type == tx_type,
        Transaction.transaction_date >= start_date,
        Transaction.transaction_date <= end_date,
    )
    if exclude_id:
        stmt = stmt.where(Transaction.id != exclude_id)
    candidates = db.scalars(stmt).all()
    norm_desc = _normalize_text(description)
    for cand in candidates:
        cand_desc = _normalize_text(cand.description)
        ratio = difflib.SequenceMatcher(None, norm_desc, cand_desc).ratio()
        if cand.transaction_date == tx_date and ratio >= 0.72:
            return cand, f"Same date, account, amount, and similar description ({int(ratio * 100)}% match)"
        if ratio >= 0.88:
            return cand, f"Near-date ({cand.transaction_date}), same account, amount, and description ({int(ratio * 100)}% match)"

    return None, None
