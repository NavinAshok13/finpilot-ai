import csv
import io
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.decimal_utils import money_float, to_money, ZERO
from app.models.planning import RecurringPayment
from app.models.transaction import Transaction, TransactionCategory
from app.services.accounting import summarize_period_transactions
from app.services.dashboard_service import get_category_breakdown


def build_report(
    db: Session,
    user_id: UUID,
    start_date: date,
    end_date: date,
    report_type: str = "monthly",
) -> dict:
    txs = db.scalars(
        select(Transaction)
        .where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date <= end_date,
            Transaction.is_pending.is_(False),
        )
        .order_by(Transaction.transaction_date.asc())
    ).all()
    summary = summarize_period_transactions(txs)

    by_payment_method: dict[str, Decimal] = defaultdict(lambda: ZERO)
    by_day: dict[str, Decimal] = defaultdict(lambda: ZERO)
    by_cat: dict[str, Decimal] = defaultdict(lambda: ZERO)
    cat_cache: dict[UUID, str] = {}

    for tx in txs:
        if tx.transaction_type == "expense":
            amt = to_money(tx.amount)
            by_payment_method[tx.payment_method] += amt
            by_day[tx.transaction_date.isoformat()] += amt
            if tx.category_id:
                if tx.category_id not in cat_cache:
                    cat = db.get(TransactionCategory, tx.category_id)
                    cat_cache[tx.category_id] = cat.category_name if cat else "Other"
                by_cat[cat_cache[tx.category_id]] += amt
            else:
                by_cat["Uncategorised"] += amt

    recurring = db.scalars(
        select(RecurringPayment).where(
            RecurringPayment.user_id == user_id,
            RecurringPayment.status == "active",
        )
    ).all()
    recurring_total = sum((to_money(r.expected_amount) for r in recurring), ZERO)

    categories_sorted = sorted(
        [{"category": k, "amount": money_float(v)} for k, v in by_cat.items()],
        key=lambda x: x["amount"],
        reverse=True,
    )
    payment_methods_sorted = sorted(
        [{"payment_method": k, "amount": money_float(v)} for k, v in by_payment_method.items()],
        key=lambda x: x["amount"],
        reverse=True,
    )
    daily_series = [
        {"date": k, "expenses": money_float(v)} for k, v in sorted(by_day.items())
    ]

    return {
        "report_type": report_type,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "summary": {k: money_float(v) for k, v in summary.items()},
        "category_breakdown": categories_sorted,
        "payment_method_breakdown": payment_methods_sorted,
        "daily_expenses": daily_series,
        "active_recurring_total": money_float(recurring_total),
        "transaction_count": len(txs),
    }


def export_transactions_csv(
    db: Session,
    user_id: UUID,
    start_date: date | None = None,
    end_date: date | None = None,
) -> str:
    stmt = select(Transaction).where(Transaction.user_id == user_id)
    if start_date:
        stmt = stmt.where(Transaction.transaction_date >= start_date)
    if end_date:
        stmt = stmt.where(Transaction.transaction_date <= end_date)
    txs = db.scalars(stmt.order_by(Transaction.transaction_date.desc())).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Date",
            "Time",
            "Type",
            "Amount",
            "Currency",
            "Category",
            "Payment Method",
            "Account",
            "Merchant",
            "Description",
            "Reference",
            "Import Source",
            "Notes",
        ]
    )
    for tx in txs:
        writer.writerow(
            [
                tx.transaction_date.isoformat(),
                tx.transaction_time.isoformat() if tx.transaction_time else "",
                tx.transaction_type,
                f"{to_money(tx.amount):.2f}",
                tx.currency,
                tx.category.category_name if tx.category else "",
                tx.payment_method,
                tx.account.account_name if tx.account else "",
                tx.merchant or "",
                tx.description,
                tx.transaction_reference or "",
                tx.import_source,
                tx.notes or "",
            ]
        )
    return output.getvalue()
