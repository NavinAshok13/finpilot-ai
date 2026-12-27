"""Recurring payment detection from transaction history.

Requires at least 2 observations of the same normalized merchant/description
with a consistent interval (weekly, monthly, quarterly, or yearly) before
suggesting a recurring payment. Suggestions always require user confirmation.
"""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from statistics import median
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.decimal_utils import to_money
from app.models.planning import RecurringPayment
from app.models.transaction import Transaction


def _norm_merchant(tx: Transaction) -> str:
    raw = (tx.merchant or tx.description or "").strip().lower()
    return " ".join(raw.split())[:80]


def _classify_interval(median_days: float) -> tuple[str | None, int | None]:
    if 5 <= median_days <= 9:
        return "weekly", 7
    if 25 <= median_days <= 35:
        return "monthly", 30
    if 80 <= median_days <= 100:
        return "quarterly", 90
    if 340 <= median_days <= 385:
        return "yearly", 365
    return None, None


def advance_due_date(current_date: date, frequency: str) -> date:
    if frequency == "weekly":
        return current_date + timedelta(days=7)
    if frequency == "monthly":
        return current_date + timedelta(days=30)
    if frequency == "quarterly":
        return current_date + timedelta(days=90)
    if frequency == "yearly":
        return current_date + timedelta(days=365)
    return current_date + timedelta(days=30)


def detect_recurring_suggestions(db: Session, user_id: UUID) -> list[RecurringPayment]:
    txs = db.scalars(
        select(Transaction)
        .where(
            Transaction.user_id == user_id,
            Transaction.transaction_type.in_(("expense", "debt_repayment")),
            Transaction.is_pending.is_(False),
        )
        .order_by(Transaction.transaction_date.asc())
    ).all()

    grouped: dict[str, list[Transaction]] = defaultdict(list)
    for tx in txs:
        key = _norm_merchant(tx)
        if len(key) >= 3:
            grouped[key].append(tx)

    existing_records = db.scalars(
        select(RecurringPayment).where(RecurringPayment.user_id == user_id)
    ).all()
    existing_keys = {r.merchant.strip().lower() for r in existing_records}

    created: list[RecurringPayment] = []
    for key, items in grouped.items():
        if len(items) < 2 or key in existing_keys:
            continue
        unique_dates = sorted({t.transaction_date for t in items})
        if len(unique_dates) < 2:
            continue
        gaps = [(unique_dates[i] - unique_dates[i - 1]).days for i in range(1, len(unique_dates))]
        freq, cycle_days = _classify_interval(median(gaps))
        if not freq or not cycle_days:
            continue

        # Check amount consistency (within 25% of median)
        amounts = [to_money(t.amount) for t in items]
        med_amt = Decimal(str(median([float(a) for a in amounts]))).quantize(Decimal("0.01"))
        if med_amt <= Decimal("0.00"):
            continue
        if any(abs(a - med_amt) / med_amt > Decimal("0.25") for a in amounts):
            continue

        latest = items[-1]
        next_due = latest.transaction_date + timedelta(days=cycle_days)
        suggestion = RecurringPayment(
            user_id=user_id,
            account_id=latest.account_id,
            category_id=latest.category_id,
            merchant=(latest.merchant or latest.description)[:150],
            expected_amount=med_amt,
            frequency=freq,
            next_due_date=next_due,
            last_paid_date=latest.transaction_date,
            status="suggested",
            confirmed_by_user=False,
            notes=f"Auto-suggested from {len(items)} similar transactions (~every {int(median(gaps))} days).",
        )
        db.add(suggestion)
        created.append(suggestion)
        existing_keys.add(key)

    if created:
        db.flush()
    return created
