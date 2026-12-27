import calendar
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.decimal_utils import to_money, ZERO
from app.models.planning import Budget, BudgetCategory
from app.models.transaction import Transaction
from app.models.user import UserPreference
from app.services.accounting import summarize_period_transactions
from app.services.notifications import create_notification_if_new, get_user_notif_prefs


def month_bounds(budget_month: str) -> tuple[date, date]:
    year, month = map(int, budget_month.split("-"))
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def compute_budget_allocations(
    total_income: Decimal,
    rent_amount: Decimal,
    utilities_amount: Decimal,
    emi_amount: Decimal,
    subscriptions_amount: Decimal,
    transport_allowance: Decimal,
    grocery_allowance: Decimal,
    savings_target: Decimal,
    emergency_reserve_target: Decimal,
    investment_allocation: Decimal,
    discretionary_override: Decimal | None = None,
    reserve_override: Decimal | None = None,
    days_in_month: int = 30,
) -> dict:
    income = to_money(total_income)
    fixed = to_money(
        to_money(rent_amount)
        + to_money(utilities_amount)
        + to_money(emi_amount)
        + to_money(subscriptions_amount)
    )
    essentials = to_money(to_money(transport_allowance) + to_money(grocery_allowance))
    savings = to_money(savings_target)
    emergency = to_money(emergency_reserve_target)
    investment = to_money(investment_allocation)

    warnings: list[str] = []
    if fixed > income:
        warnings.append(
            f"Fixed commitments (₹{fixed:,.2f}) exceed monthly income (₹{income:,.2f})."
        )

    remaining_after_fixed = max(ZERO, income - fixed)
    committed_total = fixed + essentials + savings + emergency + investment

    if discretionary_override is not None:
        discretionary = to_money(discretionary_override)
    else:
        available_for_spending = max(ZERO, income - committed_total)
        # Default balanced suggestion: 60% discretionary, 40% flexible reserve (user can override both)
        discretionary = (available_for_spending * Decimal("0.60")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    if reserve_override is not None:
        reserve = to_money(reserve_override)
    else:
        reserve = max(ZERO, income - committed_total - discretionary)

    total_planned = fixed + essentials + savings + emergency + investment + discretionary + reserve
    if total_planned > income and income > ZERO:
        warnings.append(
            f"Total planned allocation (₹{total_planned:,.2f}) exceeds available income (₹{income:,.2f}) by ₹{(total_planned - income):,.2f}."
        )
    elif income == ZERO and total_planned > ZERO:
        warnings.append("Planned allocations are set while monthly income is ₹0.00.")

    # Monthly discretionary pool includes groceries + transport + discretionary budget
    monthly_daily_base = discretionary
    daily_allowance = (
        (monthly_daily_base / Decimal(max(1, days_in_month))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if monthly_daily_base > ZERO
        else ZERO
    )

    return {
        "total_income": income,
        "total_fixed_commitments": fixed,
        "essentials_allowance": essentials,
        "remaining_after_fixed": remaining_after_fixed,
        "discretionary_budget": to_money(discretionary),
        "savings_target": savings,
        "emergency_reserve_target": emergency,
        "investment_allocation": investment,
        "reserve_amount": to_money(reserve),
        "daily_allowance": to_money(daily_allowance),
        "total_planned": to_money(total_planned),
        "warnings": warnings,
    }


def calculate_daily_allowance_status(
    db: Session, user_id: UUID, today: date | None = None
) -> dict:
    today = today or date.today()
    budget_month = today.strftime("%Y-%m")
    start_date, end_date = month_bounds(budget_month)
    days_in_month = (end_date - start_date).days + 1
    remaining_days = max(1, (end_date - today).days + 1)

    budget = db.scalars(
        select(Budget).where(Budget.user_id == user_id, Budget.budget_month == budget_month)
    ).first()

    prefs = db.scalars(
        select(UserPreference).where(UserPreference.user_id == user_id)
    ).first()
    daily_settings = (prefs.daily_budget_settings if prefs else None) or {}
    carry_forward = bool(daily_settings.get("carry_forward", True))
    weekend_mult = Decimal(str(daily_settings.get("weekend_allowance_multiplier", 1.0) or 1.0))
    custom_daily = (
        to_money(daily_settings["custom_daily_limit"])
        if daily_settings.get("custom_daily_limit") not in (None, "", 0, "0")
        else None
    )
    custom_monthly_limit = (
        to_money(daily_settings["monthly_spending_limit"])
        if daily_settings.get("monthly_spending_limit") not in (None, "", 0, "0")
        else None
    )

    txs = db.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date <= end_date,
        )
    ).all()
    summary = summarize_period_transactions(txs)
    monthly_spent = summary["expenses"]

    today_txs = [t for t in txs if t.transaction_date == today]
    today_spent = summarize_period_transactions(today_txs)["expenses"]

    if custom_monthly_limit is not None:
        monthly_budget = custom_monthly_limit
    elif budget:
        # Monthly spending budget = discretionary + groceries + transport + fixed
        monthly_budget = (
            to_money(budget.total_fixed_commitments)
            + to_money(budget.transport_allowance)
            + to_money(budget.grocery_allowance)
            + to_money(budget.discretionary_budget)
        )
        if monthly_budget == ZERO:
            monthly_budget = max(ZERO, to_money(budget.total_income) - to_money(budget.savings_target) - to_money(budget.investment_allocation))
    else:
        monthly_budget = ZERO

    discretionary_pool = (
        to_money(budget.discretionary_budget) + to_money(budget.grocery_allowance) + to_money(budget.transport_allowance)
        if budget
        else monthly_budget
    )
    if discretionary_pool == ZERO and monthly_budget > ZERO:
        discretionary_pool = monthly_budget

    remaining_monthly_budget = to_money(monthly_budget - monthly_spent)
    # Spent prior to today against discretionary pool
    spent_before_today = max(ZERO, monthly_spent - today_spent)
    remaining_discretionary = to_money(discretionary_pool - spent_before_today)

    if custom_daily is not None:
        daily_limit = custom_daily
    elif carry_forward:
        daily_limit = (
            (max(ZERO, remaining_discretionary) / Decimal(remaining_days)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if remaining_discretionary > ZERO
            else ZERO
        )
    else:
        daily_limit = (
            (discretionary_pool / Decimal(days_in_month)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if discretionary_pool > ZERO
            else ZERO
        )

    is_weekend = today.weekday() >= 5
    if is_weekend and weekend_mult != Decimal("1"):
        daily_limit = (daily_limit * weekend_mult).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    today_remaining = to_money(daily_limit - today_spent)
    utilization_pct = (
        float((monthly_spent / monthly_budget * Decimal("100")).quantize(Decimal("0.01")))
        if monthly_budget > ZERO
        else 0.0
    )

    alerts: list[str] = []
    if monthly_budget > ZERO:
        if utilization_pct >= 100:
            alerts.append("Monthly budget limit reached or exceeded (100%+).")
        elif utilization_pct >= 90:
            alerts.append("Monthly budget is at 90% or more.")
        elif utilization_pct >= 75:
            alerts.append("Monthly budget has crossed 75%.")
    if daily_limit > ZERO and today_spent > daily_limit:
        alerts.append(f"Today's spending exceeded daily allowance by ₹{(today_spent - daily_limit):,.2f}.")

    return {
        "budget_month": budget_month,
        "monthly_budget": monthly_budget,
        "discretionary_pool": discretionary_pool,
        "monthly_spent": monthly_spent,
        "remaining_monthly_budget": remaining_monthly_budget,
        "remaining_days": remaining_days,
        "daily_allowance": daily_limit,
        "today_spent": today_spent,
        "today_remaining": today_remaining,
        "utilization_percent": utilization_pct,
        "carry_forward": carry_forward,
        "is_weekend": is_weekend,
        "alerts": alerts,
    }


def evaluate_budget_alerts(db: Session, user_id: UUID, tx_date: date | None = None) -> None:
    """Create threshold notifications (75%, 90%, 100%) and daily-allowance alert if configured."""
    prefs = get_user_notif_prefs(db, user_id)
    if not prefs.get("budget_alerts", True):
        return
    status = calculate_daily_allowance_status(db, user_id, tx_date or date.today())
    thresholds = sorted(prefs.get("thresholds", [75, 90, 100]), reverse=True)
    util = status["utilization_percent"]
    month = status["budget_month"]
    if status["monthly_budget"] > ZERO:
        for th in thresholds:
            if util >= th:
                create_notification_if_new(
                    db,
                    user_id,
                    "budget_threshold",
                    f"Monthly budget reached {th}%",
                    f"You have spent ₹{status['monthly_spent']:,.2f} of your ₹{status['monthly_budget']:,.2f} budget for {month} ({util:.1f}%).",
                    severity="critical" if th >= 100 else "warning",
                    dedup_key=f"budget:{month}:{th}",
                )
                break
    today_iso = (tx_date or date.today()).isoformat()
    if status["daily_allowance"] > ZERO and status["today_spent"] > status["daily_allowance"]:
        create_notification_if_new(
            db,
            user_id,
            "daily_budget_exceeded",
            "Daily spending allowance exceeded",
            f"Today's spending is ₹{status['today_spent']:,.2f} vs your allowance of ₹{status['daily_allowance']:,.2f}.",
            severity="warning",
            dedup_key=f"daily:{today_iso}",
        )


def sync_budget_category_spending(db: Session, user_id: UUID, budget: Budget) -> None:
    start_date, end_date = month_bounds(budget.budget_month)
    txs = db.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date <= end_date,
            Transaction.transaction_type == "expense",
            Transaction.is_pending.is_(False),
        )
    ).all()
    spent_by_cat: dict[UUID, Decimal] = {}
    for tx in txs:
        if tx.category_id:
            spent_by_cat[tx.category_id] = spent_by_cat.get(tx.category_id, ZERO) + to_money(tx.amount)

    for bc in budget.categories:
        bc.spent_amount = to_money(spent_by_cat.get(bc.category_id, ZERO))
