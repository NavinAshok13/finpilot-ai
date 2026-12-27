"""AI Financial Assistant & Rule-Based Insights Service.

Design guarantees:
- All exact financial calculations are computed deterministically by backend SQL/Decimal functions.
- Never sends another user's records or unrelated personal info to an LLM.
- Never exposes API keys in frontend responses.
- When no LLM API key is configured, returns accurate rule-based answers and clearly labels them.
"""

import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.decimal_utils import money_float, to_money, ZERO
from app.models.planning import Budget, RecurringPayment
from app.models.transaction import Transaction, TransactionCategory
from app.models.wealth import Debt, SavingsGoal
from app.services.accounting import compute_net_worth, summarize_period_transactions
from app.services.budget_engine import calculate_daily_allowance_status
from app.services.dashboard_service import get_category_breakdown, get_upcoming_payments


def _fmt_inr(value: Decimal | float) -> str:
    return f"₹{float(value):,.2f}"


def gather_financial_context(db: Session, user_id: UUID, today: date | None = None) -> dict:
    today = today or date.today()
    month_start = today.replace(day=1)
    month_end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
    prev_end = month_start - timedelta(days=1)
    prev_start = prev_end.replace(day=1)
    week_start = today - timedelta(days=6)

    month_txs = db.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= month_start,
            Transaction.transaction_date <= month_end,
        )
    ).all()
    prev_txs = db.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= prev_start,
            Transaction.transaction_date <= prev_end,
        )
    ).all()
    week_txs = [t for t in month_txs if t.transaction_date >= week_start] + [
        t for t in prev_txs if t.transaction_date >= week_start
    ]
    today_txs = [t for t in month_txs if t.transaction_date == today]

    month_sum = summarize_period_transactions(month_txs)
    prev_sum = summarize_period_transactions(prev_txs)
    week_sum = summarize_period_transactions(week_txs)
    today_sum = summarize_period_transactions(today_txs)

    month_cats = get_category_breakdown(db, user_id, "this_month")
    prev_cats = get_category_breakdown(db, user_id, "prev_month")
    prev_cat_map = {c["category"]: c["amount"] for c in prev_cats}
    cat_increases = []
    for c in month_cats:
        diff = round(c["amount"] - prev_cat_map.get(c["category"], 0.0), 2)
        cat_increases.append({"category": c["category"], "this_month": c["amount"], "change_vs_last_month": diff})
    cat_increases.sort(key=lambda x: x["change_vs_last_month"], reverse=True)

    # Food spending last 7 days
    food_week = ZERO
    for t in week_txs:
        if t.transaction_type == "expense" and not t.is_pending and t.category_id:
            cat = db.get(TransactionCategory, t.category_id)
            if cat and cat.category_name.lower() in ("food and groceries", "restaurants"):
                food_week += to_money(t.amount)

    recurring = db.scalars(
        select(RecurringPayment).where(
            RecurringPayment.user_id == user_id,
            RecurringPayment.status == "active",
        )
    ).all()
    upcoming = get_upcoming_payments(db, user_id, days=30)
    allowance = calculate_daily_allowance_status(db, user_id, today)
    nw = compute_net_worth(db, user_id)
    goals = db.scalars(select(SavingsGoal).where(SavingsGoal.user_id == user_id, SavingsGoal.status == "active")).all()
    budget = db.scalars(
        select(Budget).where(Budget.user_id == user_id, Budget.budget_month == today.strftime("%Y-%m"))
    ).first()

    return {
        "today": today.isoformat(),
        "date_range": f"{month_start.isoformat()} to {month_end.isoformat()}",
        "prev_month_range": f"{prev_start.isoformat()} to {prev_end.isoformat()}",
        "today_spent": money_float(today_sum["expenses"]),
        "week_spent": money_float(week_sum["expenses"]),
        "food_week_spent": money_float(food_week),
        "month_income": money_float(month_sum["income"]),
        "month_expenses": money_float(month_sum["expenses"]),
        "prev_month_expenses": money_float(prev_sum["expenses"]),
        "month_diff_vs_prev": money_float(month_sum["expenses"] - prev_sum["expenses"]),
        "top_categories": month_cats[:5],
        "biggest_category_increase": cat_increases[0] if cat_increases else None,
        "daily_allowance": money_float(allowance["daily_allowance"]),
        "remaining_monthly_budget": money_float(allowance["remaining_monthly_budget"]),
        "budget_utilization_percent": allowance["utilization_percent"],
        "safe_savings_estimate": money_float(
            budget.savings_target if budget else max(ZERO, month_sum["income"] - month_sum["expenses"])
        ),
        "recurring_subscriptions": [
            {"merchant": r.merchant, "amount": money_float(r.expected_amount), "frequency": r.frequency, "next_due_date": r.next_due_date.isoformat()}
            for r in recurring
        ],
        "upcoming_commitments": upcoming[:6],
        "cash_in_hand": money_float(nw["cash_in_hand"]),
        "total_investments": money_float(nw["total_investments"]),
        "total_debt": money_float(nw["total_debt"]),
        "active_goals": [
            {"name": g.goal_name, "saved": money_float(g.current_amount), "target": money_float(g.target_amount)}
            for g in goals
        ],
    }


def _rule_based_answer(question: str, ctx: dict) -> str:
    q = question.lower()
    if "today" in q:
        return (
            f"Based on your recorded transactions for {ctx['today']}, you have spent {_fmt_inr(ctx['today_spent'])}. "
            f"Your current daily spending allowance is {_fmt_inr(ctx['daily_allowance'])}."
        )
    if "food" in q or "restaurant" in q or "grocer" in q:
        return (
            f"Over the last 7 days, your recorded spending on Food & Groceries and Restaurants totals {_fmt_inr(ctx['food_week_spent'])}. "
            f"(Total spending across all categories in the last 7 days: {_fmt_inr(ctx['week_spent'])}.)"
        )
    if "subscri" in q or "recurring" in q:
        subs = ctx["recurring_subscriptions"]
        if not subs:
            return "You currently have no confirmed active recurring payments or subscriptions recorded."
        lines = [f"- {s['merchant']}: {_fmt_inr(s['amount'])} ({s['frequency']}, next due {s['next_due_date']})" for s in subs[:8]]
        return "Your active recurring payments are:\n" + "\n".join(lines)
    if "more than last month" in q or "compare" in q or "last month" in q:
        diff = ctx["month_diff_vs_prev"]
        direction = "more" if diff > 0 else "less" if diff < 0 else "the same as"
        return (
            f"For {ctx['date_range']}, your recorded expenses are {_fmt_inr(ctx['month_expenses'])}, compared to "
            f"{_fmt_inr(ctx['prev_month_expenses'])} in {ctx['prev_month_range']}. "
            f"That is {_fmt_inr(abs(diff))} {direction}."
        )
    if "most" in q and ("where" in q or "money" in q or "categor" in q or "go" in q):
        cats = ctx["top_categories"]
        if not cats:
            return f"No expenses are recorded for {ctx['date_range']} yet. Add a transaction or import a statement to see category breakdowns."
        lines = [f"- {c['category']}: {_fmt_inr(c['amount'])} ({c['percentage']}%)" for c in cats]
        return f"Your top expense categories for {ctx['date_range']} are:\n" + "\n".join(lines)
    if "increas" in q:
        inc = ctx["biggest_category_increase"]
        if not inc:
            return "There is not enough recorded expense data yet to compare category increases."
        return (
            f"The category with the largest recorded increase vs last month is **{inc['category']}**: "
            f"{_fmt_inr(inc['this_month'])} this month (change of {_fmt_inr(inc['change_vs_last_month'])})."
        )
    if "saving" in q or "safely allocate" in q or "goal" in q:
        return (
            f"Based on your recorded budget and cash flow for {ctx['date_range']}, your planned/available savings estimate is "
            f"{_fmt_inr(ctx['safe_savings_estimate'])}. This is an estimate from recorded figures only — not financial advice."
        )
    if "upcoming" in q or "bill" in q or "emi" in q or "commitment" in q:
        up = ctx["upcoming_commitments"]
        if not up:
            return "You have no upcoming bills or EMIs recorded in the next 30 days."
        lines = [f"- {u['title']}: {_fmt_inr(u['amount'])} due {u['due_date']} ({u['days_until_due']} day(s))" for u in up]
        return "Your upcoming recorded commitments over the next 30 days:\n" + "\n".join(lines)

    top_str = (
        f"Top category: {ctx['top_categories'][0]['category']} ({_fmt_inr(ctx['top_categories'][0]['amount'])})."
        if ctx["top_categories"]
        else "No expense categories recorded yet."
    )
    return (
        f"Summary for {ctx['date_range']} (from your recorded data):\n"
        f"- Income: {_fmt_inr(ctx['month_income'])}\n"
        f"- Expenses (excluding transfers/ATM withdrawals): {_fmt_inr(ctx['month_expenses'])}\n"
        f"- Today's spending: {_fmt_inr(ctx['today_spent'])}\n"
        f"- Remaining monthly budget: {_fmt_inr(ctx['remaining_monthly_budget'])}\n"
        f"- {top_str}"
    )


def generate_rule_based_insights(db: Session, user_id: UUID) -> list[dict]:
    ctx = gather_financial_context(db, user_id)
    insights: list[dict] = []

    if ctx["month_expenses"] == 0 and ctx["month_income"] == 0:
        return [
            {
                "type": "info",
                "title": "No transactions this month",
                "message": "Record a transaction or upload a bank statement CSV to unlock personalised spending insights.",
            }
        ]

    if ctx["top_categories"]:
        top = ctx["top_categories"][0]
        insights.append(
            {
                "type": "info",
                "title": f"Top spending: {top['category']}",
                "message": f"{top['category']} accounts for {top['percentage']}% ({_fmt_inr(top['amount'])}) of your recorded expenses in {ctx['date_range']}.",
            }
        )

    if ctx["prev_month_expenses"] > 0:
        diff = ctx["month_diff_vs_prev"]
        if diff > 0:
            pct = (diff / ctx["prev_month_expenses"]) * 100
            insights.append(
                {
                    "type": "warning" if pct >= 15 else "info",
                    "title": "Spending pace vs last month",
                    "message": f"Expenses are {_fmt_inr(diff)} ({pct:.1f}%) higher than last month ({ctx['prev_month_range']}).",
                }
            )
        elif diff < 0:
            insights.append(
                {
                    "type": "success",
                    "title": "Spending down vs last month",
                    "message": f"You have spent {_fmt_inr(abs(diff))} less than last month ({ctx['prev_month_range']}).",
                }
            )

    if ctx["budget_utilization_percent"] >= 90:
        insights.append(
            {
                "type": "critical" if ctx["budget_utilization_percent"] >= 100 else "warning",
                "title": f"Budget at {ctx['budget_utilization_percent']:.1f}%",
                "message": f"Remaining monthly budget is {_fmt_inr(ctx['remaining_monthly_budget'])}. Consider reviewing discretionary purchases.",
            }
        )

    if ctx["upcoming_commitments"]:
        nxt = ctx["upcoming_commitments"][0]
        insights.append(
            {
                "type": "info",
                "title": f"Next payment: {nxt['title']}",
                "message": f"{_fmt_inr(nxt['amount'])} due on {nxt['due_date']} ({nxt['days_until_due']} day(s) away).",
            }
        )

    return insights


async def answer_financial_question(db: Session, user_id: UUID, question: str) -> dict:
    settings = get_settings()
    ctx = gather_financial_context(db, user_id)
    disclaimer = (
        "Calculated from your recorded FinPilot AI data only. "
        "No external bank account is connected. Informational only — not financial or investment advice."
    )

    if settings.is_llm_configured:
        system_prompt = (
            "You are FinPilot AI, a concise personal finance assistant. "
            "Use ONLY the verified numeric facts provided in the JSON context below. "
            "Never invent transactions, bank balances, or live prices. "
            "Never perform arithmetic that contradicts the context. "
            "Do not claim bank accounts are connected. "
            "Distinguish recorded facts from estimates and include the relevant date range."
        )
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    f"{settings.LLM_API_BASE_URL.rstrip('/')}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {settings.LLM_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": settings.LLM_MODEL,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {
                                "role": "user",
                                "content": f"Verified user financial context:\n{ctx}\n\nUser question: {question}",
                            },
                        ],
                        "temperature": 0.2,
                        "max_tokens": 450,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                content = data["choices"][0]["message"]["content"].strip()
                return {
                    "answer": content,
                    "provider": "llm",
                    "llm_configured": True,
                    "date_range": ctx["date_range"],
                    "facts_used": {
                        "month_income": ctx["month_income"],
                        "month_expenses": ctx["month_expenses"],
                        "today_spent": ctx["today_spent"],
                        "remaining_monthly_budget": ctx["remaining_monthly_budget"],
                    },
                    "disclaimer": disclaimer,
                }
        except Exception:
            # Fall back safely to deterministic response if LLM provider fails
            pass

    fallback = _rule_based_answer(question, ctx)
    notice = ""
    if not settings.is_llm_configured:
        notice = "\n\n(Note: LLM API key is not configured. This answer was generated using deterministic rule-based insights from your recorded data.)"
    return {
        "answer": fallback + notice,
        "provider": "rule_based_fallback",
        "llm_configured": settings.is_llm_configured,
        "date_range": ctx["date_range"],
        "facts_used": {
            "month_income": ctx["month_income"],
            "month_expenses": ctx["month_expenses"],
            "today_spent": ctx["today_spent"],
            "remaining_monthly_budget": ctx["remaining_monthly_budget"],
        },
        "disclaimer": disclaimer,
    }
