import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.decimal_utils import money_float, to_money, ZERO
from app.models.account import FinancialAccount
from app.models.planning import RecurringPayment
from app.models.transaction import Transaction, TransactionCategory
from app.models.wealth import Debt, SavingsGoal
from app.services.accounting import compute_net_worth, summarize_period_transactions
from app.services.budget_engine import calculate_daily_allowance_status


def resolve_date_range(
    period: str = "this_month",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    today: Optional[date] = None,
) -> tuple[date, date]:
    today = today or date.today()
    if period == "today":
        return today, today
    if period == "this_week":
        start = today - timedelta(days=today.weekday())
        return start, today
    if period == "prev_month":
        first_this = today.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        first_prev = last_prev.replace(day=1)
        return first_prev, last_prev
    if period == "custom" and start_date and end_date:
        return (start_date, end_date) if start_date <= end_date else (end_date, start_date)
    # Default: this_month
    last_day = calendar.monthrange(today.year, today.month)[1]
    return today.replace(day=1), today.replace(day=last_day)


def get_dashboard_summary(
    db: Session,
    user_id: UUID,
    period: str = "this_month",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict:
    s_date, e_date = resolve_date_range(period, start_date, end_date)
    txs = db.scalars(
        select(Transaction)
        .where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= s_date,
            Transaction.transaction_date <= e_date,
        )
        .order_by(Transaction.transaction_date.desc(), Transaction.created_at.desc())
    ).all()
    totals = summarize_period_transactions(txs)
    net_worth_data = compute_net_worth(db, user_id)
    allowance = calculate_daily_allowance_status(db, user_id)

    goals = db.scalars(
        select(SavingsGoal).where(SavingsGoal.user_id == user_id)
    ).all()
    total_goals_saved = sum((to_money(g.current_amount) for g in goals), ZERO)
    total_goals_target = sum((to_money(g.target_amount) for g in goals), ZERO)

    has_any_tx = db.scalars(
        select(Transaction.id).where(Transaction.user_id == user_id).limit(1)
    ).first() is not None
    has_accounts = db.scalars(
        select(FinancialAccount.id).where(FinancialAccount.user_id == user_id).limit(1)
    ).first() is not None

    verified_bank = net_worth_data["verified_bank_exists"] == Decimal("1")

    return {
        "period": period,
        "start_date": s_date.isoformat(),
        "end_date": e_date.isoformat(),
        "monthly_income": money_float(totals["income"]),
        "monthly_expenses": money_float(totals["expenses"]),
        "gross_expenses": money_float(totals["gross_expenses"]),
        "refunds": money_float(totals["refunds"]),
        "net_cash_flow": money_float(totals["net_cash_flow"]),
        "transfers_excluded": money_float(totals["transfers"]),
        "cash_withdrawals_excluded": money_float(totals["cash_withdrawals"]),
        "remaining_monthly_budget": money_float(allowance["remaining_monthly_budget"]),
        "monthly_budget": money_float(allowance["monthly_budget"]),
        "budget_utilization_percent": allowance["utilization_percent"],
        "bank_balance": money_float(net_worth_data["bank_balance"]) if verified_bank else None,
        "cash_in_hand": money_float(net_worth_data["cash_in_hand"]),
        "total_savings": money_float(max(total_goals_saved, net_worth_data["savings_accounts_balance"])),
        "savings_goals_saved": money_float(total_goals_saved),
        "savings_goals_target": money_float(total_goals_target),
        "total_investments": money_float(net_worth_data["total_investments"]),
        "total_outstanding_debt": money_float(net_worth_data["total_debt"]),
        "total_assets": money_float(net_worth_data["total_assets"]),
        "net_worth": money_float(net_worth_data["net_worth"]),
        "daily_spending_allowance": money_float(allowance["daily_allowance"]),
        "today_spent": money_float(allowance["today_spent"]),
        "today_remaining": money_float(allowance["today_remaining"]),
        "allowance_alerts": allowance["alerts"],
        "transaction_count": len(txs),
        "has_any_transactions": has_any_tx,
        "has_accounts": has_accounts,
    }


def get_spending_trends(db: Session, user_id: UUID, today: Optional[date] = None) -> dict:
    today = today or date.today()
    # Last 7 days daily trend
    week_start = today - timedelta(days=6)
    week_txs = db.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= week_start,
            Transaction.transaction_date <= today,
            Transaction.is_pending.is_(False),
        )
    ).all()
    daily_income: dict[str, Decimal] = defaultdict(lambda: ZERO)
    daily_expense: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for tx in week_txs:
        key = tx.transaction_date.isoformat()
        if tx.transaction_type == "income":
            daily_income[key] += to_money(tx.amount)
        elif tx.transaction_type == "expense":
            daily_expense[key] += to_money(tx.amount)
        elif tx.transaction_type == "refund":
            daily_expense[key] = max(ZERO, daily_expense[key] - to_money(tx.amount))

    weekly_series = []
    for i in range(7):
        d = week_start + timedelta(days=i)
        k = d.isoformat()
        weekly_series.append(
            {
                "date": k,
                "label": d.strftime("%a"),
                "income": money_float(daily_income[k]),
                "expenses": money_float(daily_expense[k]),
            }
        )

    # Last 6 months monthly trend
    months: list[tuple[int, int]] = []
    y, m = today.year, today.month
    for _ in range(6):
        months.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    months.reverse()

    first_month_start = date(months[0][0], months[0][1], 1)
    six_txs = db.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= first_month_start,
            Transaction.transaction_date <= today,
            Transaction.is_pending.is_(False),
        )
    ).all()
    month_inc: dict[str, Decimal] = defaultdict(lambda: ZERO)
    month_exp: dict[str, Decimal] = defaultdict(lambda: ZERO)
    month_sav: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for tx in six_txs:
        mk = tx.transaction_date.strftime("%Y-%m")
        if tx.transaction_type == "income":
            month_inc[mk] += to_money(tx.amount)
        elif tx.transaction_type == "expense":
            month_exp[mk] += to_money(tx.amount)
        elif tx.transaction_type == "refund":
            month_exp[mk] = max(ZERO, month_exp[mk] - to_money(tx.amount))
        elif tx.transaction_type == "savings_contribution":
            month_sav[mk] += to_money(tx.amount)

    monthly_series = []
    for yy, mm in months:
        mk = f"{yy:04d}-{mm:02d}"
        lbl = date(yy, mm, 1).strftime("%b %y")
        monthly_series.append(
            {
                "month": mk,
                "label": lbl,
                "income": money_float(month_inc[mk]),
                "expenses": money_float(month_exp[mk]),
                "savings": money_float(month_sav[mk]),
            }
        )

    return {"weekly": weekly_series, "monthly": monthly_series}


def get_category_breakdown(
    db: Session,
    user_id: UUID,
    period: str = "this_month",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> list[dict]:
    s_date, e_date = resolve_date_range(period, start_date, end_date)
    txs = db.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= s_date,
            Transaction.transaction_date <= e_date,
            Transaction.transaction_type == "expense",
            Transaction.is_pending.is_(False),
        )
    ).all()
    totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
    cat_cache: dict[UUID, str] = {}
    for tx in txs:
        if tx.category_id:
            if tx.category_id not in cat_cache:
                cat = db.get(TransactionCategory, tx.category_id)
                cat_cache[tx.category_id] = cat.category_name if cat else "Other"
            name = cat_cache[tx.category_id]
        else:
            name = "Uncategorised"
        totals[name] += to_money(tx.amount)

    grand = sum(totals.values(), ZERO)
    result = [
        {
            "category": name,
            "amount": money_float(val),
            "percentage": float((val / grand * Decimal("100")).quantize(Decimal("0.01"))) if grand > ZERO else 0.0,
        }
        for name, val in totals.items()
    ]
    result.sort(key=lambda x: x["amount"], reverse=True)
    return result


def get_upcoming_payments(db: Session, user_id: UUID, days: int = 30) -> list[dict]:
    today = date.today()
    horizon = today + timedelta(days=days)
    items: list[dict] = []

    bills = db.scalars(
        select(RecurringPayment).where(
            RecurringPayment.user_id == user_id,
            RecurringPayment.status == "active",
            RecurringPayment.next_due_date >= today,
            RecurringPayment.next_due_date <= horizon,
        )
    ).all()
    for b in bills:
        items.append(
            {
                "id": str(b.id),
                "kind": "recurring",
                "title": b.merchant,
                "amount": money_float(b.expected_amount),
                "due_date": b.next_due_date.isoformat(),
                "days_until_due": (b.next_due_date - today).days,
                "frequency": b.frequency,
            }
        )

    debts = db.scalars(
        select(Debt).where(
            Debt.user_id == user_id,
            Debt.status == "active",
            Debt.emi_amount > 0,
            Debt.due_date.is_not(None),
            Debt.due_date >= today,
            Debt.due_date <= horizon,
        )
    ).all()
    for d in debts:
        items.append(
            {
                "id": str(d.id),
                "kind": "emi",
                "title": f"{d.debt_name} EMI",
                "amount": money_float(d.emi_amount),
                "due_date": d.due_date.isoformat(),
                "days_until_due": (d.due_date - today).days,
                "frequency": d.payment_frequency,
            }
        )

    items.sort(key=lambda x: x["due_date"])
    return items
