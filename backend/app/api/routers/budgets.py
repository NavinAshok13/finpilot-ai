from datetime import date
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.decimal_utils import money_float, to_money
from app.models.planning import Budget, BudgetCategory
from app.models.transaction import TransactionCategory
from app.models.user import User
from app.schemas.planning import BudgetCategoryOut, BudgetOut, BudgetUpsert
from app.services.accounting import log_audit
from app.services.budget_engine import (
    calculate_daily_allowance_status,
    compute_budget_allocations,
    month_bounds,
    sync_budget_category_spending,
)

router = APIRouter(prefix="/budgets", tags=["Budgets"])


def _serialize_budget(db: Session, user_id: UUID, budget: Budget) -> BudgetOut:
    sync_budget_category_spending(db, user_id, budget)
    calc = compute_budget_allocations(
        total_income=budget.total_income,
        rent_amount=budget.rent_amount,
        utilities_amount=budget.utilities_amount,
        emi_amount=budget.emi_amount,
        subscriptions_amount=budget.subscriptions_amount,
        transport_allowance=budget.transport_allowance,
        grocery_allowance=budget.grocery_allowance,
        savings_target=budget.savings_target,
        emergency_reserve_target=budget.emergency_reserve_target,
        investment_allocation=budget.investment_allocation,
        discretionary_override=budget.discretionary_budget,
        reserve_override=budget.reserve_amount,
    )
    return BudgetOut(
        id=budget.id,
        budget_month=budget.budget_month,
        total_income=budget.total_income,
        rent_amount=budget.rent_amount,
        utilities_amount=budget.utilities_amount,
        emi_amount=budget.emi_amount,
        subscriptions_amount=budget.subscriptions_amount,
        transport_allowance=budget.transport_allowance,
        grocery_allowance=budget.grocery_allowance,
        total_fixed_commitments=budget.total_fixed_commitments,
        discretionary_budget=budget.discretionary_budget,
        savings_target=budget.savings_target,
        emergency_reserve_target=budget.emergency_reserve_target,
        investment_allocation=budget.investment_allocation,
        reserve_amount=budget.reserve_amount,
        daily_allowance=budget.daily_allowance,
        warnings=calc["warnings"],
        categories=[
            BudgetCategoryOut(
                id=bc.id,
                category_id=bc.category_id,
                category_name=bc.category.category_name if bc.category else None,
                planned_amount=bc.planned_amount,
                spent_amount=bc.spent_amount,
            )
            for bc in budget.categories
        ],
        updated_at=budget.updated_at,
    )


def _apply_budget_fields(db: Session, user_id: UUID, budget: Budget, payload: BudgetUpsert) -> None:
    s_date, e_date = month_bounds(payload.budget_month)
    days_in_month = (e_date - s_date).days + 1
    calc = compute_budget_allocations(
        total_income=payload.total_income,
        rent_amount=payload.rent_amount,
        utilities_amount=payload.utilities_amount,
        emi_amount=payload.emi_amount,
        subscriptions_amount=payload.subscriptions_amount,
        transport_allowance=payload.transport_allowance,
        grocery_allowance=payload.grocery_allowance,
        savings_target=payload.savings_target,
        emergency_reserve_target=payload.emergency_reserve_target,
        investment_allocation=payload.investment_allocation,
        discretionary_override=payload.discretionary_budget,
        reserve_override=payload.reserve_amount,
        days_in_month=days_in_month,
    )
    budget.budget_month = payload.budget_month
    budget.total_income = calc["total_income"]
    budget.rent_amount = to_money(payload.rent_amount)
    budget.utilities_amount = to_money(payload.utilities_amount)
    budget.emi_amount = to_money(payload.emi_amount)
    budget.subscriptions_amount = to_money(payload.subscriptions_amount)
    budget.transport_allowance = to_money(payload.transport_allowance)
    budget.grocery_allowance = to_money(payload.grocery_allowance)
    budget.total_fixed_commitments = calc["total_fixed_commitments"]
    budget.discretionary_budget = calc["discretionary_budget"]
    budget.savings_target = calc["savings_target"]
    budget.emergency_reserve_target = calc["emergency_reserve_target"]
    budget.investment_allocation = calc["investment_allocation"]
    budget.reserve_amount = calc["reserve_amount"]
    budget.daily_allowance = calc["daily_allowance"]

    if payload.category_budgets is not None:
        existing_map = {bc.category_id: bc for bc in budget.categories}
        keep_ids = set()
        for item in payload.category_budgets:
            cat = db.get(TransactionCategory, item.category_id)
            if not cat or (cat.user_id is not None and cat.user_id != user_id):
                continue
            keep_ids.add(item.category_id)
            if item.category_id in existing_map:
                existing_map[item.category_id].planned_amount = to_money(item.planned_amount)
            else:
                budget.categories.append(
                    BudgetCategory(
                        category_id=item.category_id,
                        planned_amount=to_money(item.planned_amount),
                    )
                )
        for cat_id, bc in list(existing_map.items()):
            if cat_id not in keep_ids:
                db.delete(bc)


@router.get("/current", response_model=BudgetOut | None)
def get_current_budget(
    month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_month = month or date.today().strftime("%Y-%m")
    budget = db.scalars(
        select(Budget).where(Budget.user_id == user.id, Budget.budget_month == target_month)
    ).first()
    if not budget:
        return None
    out = _serialize_budget(db, user.id, budget)
    db.commit()
    return out


@router.post("", response_model=BudgetOut, status_code=status.HTTP_201_CREATED)
def upsert_budget(
    payload: BudgetUpsert,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    budget = db.scalars(
        select(Budget).where(Budget.user_id == user.id, Budget.budget_month == payload.budget_month)
    ).first()
    if not budget:
        budget = Budget(user_id=user.id, budget_month=payload.budget_month)
        db.add(budget)
        db.flush()
    _apply_budget_fields(db, user.id, budget, payload)
    db.flush()
    out = _serialize_budget(db, user.id, budget)
    log_audit(db, user.id, "budget_saved", "budget", str(budget.id))
    db.commit()
    return out


@router.put("/{budget_id}", response_model=BudgetOut)
def update_budget(
    budget_id: UUID,
    payload: BudgetUpsert,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    budget = db.get(Budget, budget_id)
    if not budget or budget.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found")
    _apply_budget_fields(db, user.id, budget, payload)
    db.flush()
    out = _serialize_budget(db, user.id, budget)
    log_audit(db, user.id, "budget_updated", "budget", str(budget.id))
    db.commit()
    return out


@router.get("/allowance")
def get_daily_allowance(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = calculate_daily_allowance_status(db, user.id)
    return {
        "budget_month": data["budget_month"],
        "monthly_budget": money_float(data["monthly_budget"]),
        "discretionary_pool": money_float(data["discretionary_pool"]),
        "monthly_spent": money_float(data["monthly_spent"]),
        "remaining_monthly_budget": money_float(data["remaining_monthly_budget"]),
        "remaining_days": data["remaining_days"],
        "daily_allowance": money_float(data["daily_allowance"]),
        "today_spent": money_float(data["today_spent"]),
        "today_remaining": money_float(data["today_remaining"]),
        "utilization_percent": data["utilization_percent"],
        "carry_forward": data["carry_forward"],
        "is_weekend": data["is_weekend"],
        "alerts": data["alerts"],
    }


@router.get("/performance")
def get_budget_performance(
    month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_month = month or date.today().strftime("%Y-%m")
    budget = db.scalars(
        select(Budget).where(Budget.user_id == user.id, Budget.budget_month == target_month)
    ).first()
    allowance = calculate_daily_allowance_status(db, user.id)
    if not budget:
        return {
            "budget_month": target_month,
            "has_budget": False,
            "monthly_spent": money_float(allowance["monthly_spent"]),
            "monthly_budget": money_float(allowance["monthly_budget"]),
            "utilization_percent": allowance["utilization_percent"],
            "categories": [],
        }
    sync_budget_category_spending(db, user.id, budget)
    db.commit()
    return {
        "budget_month": target_month,
        "has_budget": True,
        "total_income": money_float(budget.total_income),
        "monthly_budget": money_float(allowance["monthly_budget"]),
        "monthly_spent": money_float(allowance["monthly_spent"]),
        "remaining_monthly_budget": money_float(allowance["remaining_monthly_budget"]),
        "utilization_percent": allowance["utilization_percent"],
        "categories": [
            {
                "category_id": str(bc.category_id),
                "category_name": bc.category.category_name if bc.category else "Other",
                "planned_amount": money_float(bc.planned_amount),
                "spent_amount": money_float(bc.spent_amount),
                "utilization_percent": float((bc.spent_amount / bc.planned_amount * 100))
                if bc.planned_amount > 0
                else 0.0,
            }
            for bc in budget.categories
        ],
    }
