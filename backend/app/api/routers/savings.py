from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.decimal_utils import to_money, ZERO
from app.models.account import FinancialAccount
from app.models.transaction import Transaction
from app.models.user import User
from app.models.wealth import SavingsContribution, SavingsGoal
from app.schemas.common import MessageResponse
from app.schemas.wealth import (
    SavingsContributionCreate,
    SavingsContributionOut,
    SavingsGoalCreate,
    SavingsGoalOut,
    SavingsGoalUpdate,
)
from app.services.accounting import apply_transaction_effect, log_audit
from app.services.categorization import categorize_transaction
from app.services.notifications import create_notification_if_new

router = APIRouter(prefix="/savings/goals", tags=["Savings Goals"])


def _serialize_goal(goal: SavingsGoal) -> SavingsGoalOut:
    target = to_money(goal.target_amount)
    saved = to_money(goal.current_amount)
    remaining = max(ZERO, target - saved)
    pct = float((saved / target * Decimal("100")).quantize(Decimal("0.01"))) if target > ZERO else 0.0
    req_monthly = None
    if goal.target_date and remaining > ZERO:
        days_left = max(1, (goal.target_date - date.today()).days)
        months_left = max(Decimal("1"), Decimal(days_left) / Decimal("30.44"))
        req_monthly = (remaining / months_left).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    contribs = sorted(goal.contributions, key=lambda c: c.contribution_date, reverse=True)
    return SavingsGoalOut(
        id=goal.id,
        goal_name=goal.goal_name,
        target_amount=target,
        current_amount=saved,
        target_date=goal.target_date,
        priority=goal.priority,
        status=goal.status,
        notes=goal.notes,
        progress_percent=min(100.0, pct),
        remaining_amount=remaining,
        required_monthly_contribution=req_monthly,
        completed_at=goal.completed_at,
        contributions=[SavingsContributionOut.model_validate(c) for c in contribs],
        created_at=goal.created_at,
    )


@router.get("", response_model=list[SavingsGoalOut])
def list_goals(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    goals = db.scalars(
        select(SavingsGoal)
        .where(SavingsGoal.user_id == user.id)
        .order_by(SavingsGoal.created_at.desc())
    ).all()
    return [_serialize_goal(g) for g in goals]


@router.post("", response_model=SavingsGoalOut, status_code=status.HTTP_201_CREATED)
def create_goal(
    payload: SavingsGoalCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target = to_money(payload.target_amount)
    current = to_money(payload.current_amount)
    goal = SavingsGoal(
        user_id=user.id,
        goal_name=payload.goal_name.strip(),
        target_amount=target,
        current_amount=current,
        target_date=payload.target_date,
        priority=payload.priority,
        status="completed" if current >= target else "active",
        completed_at=datetime.now(timezone.utc) if current >= target else None,
        notes=payload.notes,
    )
    db.add(goal)
    db.flush()
    log_audit(db, user.id, "savings_goal_created", "savings_goal", str(goal.id))
    db.commit()
    db.refresh(goal)
    return _serialize_goal(goal)


@router.put("/{goal_id}", response_model=SavingsGoalOut)
def update_goal(
    goal_id: UUID,
    payload: SavingsGoalUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = db.get(SavingsGoal, goal_id)
    if not goal or goal.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Savings goal not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "target_amount" and value is not None:
            value = to_money(value)
        setattr(goal, field, value)
    if goal.current_amount >= goal.target_amount and goal.status == "active":
        goal.status = "completed"
        goal.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(goal)
    return _serialize_goal(goal)


@router.post("/{goal_id}/contributions", response_model=SavingsGoalOut, status_code=status.HTTP_201_CREATED)
def add_contribution(
    goal_id: UUID,
    payload: SavingsContributionCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = db.get(SavingsGoal, goal_id)
    if not goal or goal.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Savings goal not found")
    amt = to_money(payload.amount)

    if payload.entry_type == "withdrawal" and amt > to_money(goal.current_amount):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Withdrawal amount exceeds current saved amount for this goal.",
        )

    tx_id = None
    if payload.record_transaction and payload.source_account_id:
        acc = db.get(FinancialAccount, payload.source_account_id)
        if not acc or acc.user_id != user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source account not found")
        tx_type = "savings_contribution" if payload.entry_type == "contribution" else "transfer"
        cat = categorize_transaction(db, user.id, f"Savings {goal.goal_name}", goal.goal_name, tx_type)
        tx = Transaction(
            user_id=user.id,
            account_id=acc.id,
            transaction_type=tx_type,
            amount=amt,
            currency=acc.currency,
            transaction_date=payload.contribution_date,
            description=f"{'Savings contribution' if payload.entry_type == 'contribution' else 'Goal withdrawal'}: {goal.goal_name}",
            merchant=goal.goal_name,
            category_id=cat.id if cat else None,
            payment_method="bank_transfer",
            import_source="manual",
            notes=payload.notes,
        )
        db.add(tx)
        db.flush()
        apply_transaction_effect(db, tx, multiplier=1)
        tx_id = tx.id

    contrib = SavingsContribution(
        goal_id=goal.id,
        user_id=user.id,
        entry_type=payload.entry_type,
        amount=amt,
        contribution_date=payload.contribution_date,
        source_account_id=payload.source_account_id,
        transaction_id=tx_id,
        notes=payload.notes,
    )
    db.add(contrib)

    if payload.entry_type == "contribution":
        goal.current_amount = to_money(goal.current_amount) + amt
        if goal.current_amount >= to_money(goal.target_amount) and goal.status != "completed":
            goal.status = "completed"
            goal.completed_at = datetime.now(timezone.utc)
            create_notification_if_new(
                db,
                user.id,
                "savings_milestone",
                f"Goal achieved: {goal.goal_name}!",
                f"You reached your savings target of ₹{to_money(goal.target_amount):,.2f}.",
                severity="success",
                dedup_key=f"goal_done:{goal.id}",
            )
    else:
        goal.current_amount = max(ZERO, to_money(goal.current_amount) - amt)
        if goal.current_amount < to_money(goal.target_amount) and goal.status == "completed":
            goal.status = "active"
            goal.completed_at = None

    log_audit(db, user.id, f"savings_{payload.entry_type}", "savings_goal", str(goal.id))
    db.commit()
    db.refresh(goal)
    return _serialize_goal(goal)


@router.delete("/{goal_id}", response_model=MessageResponse)
def delete_goal(
    goal_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = db.get(SavingsGoal, goal_id)
    if not goal or goal.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Savings goal not found")
    db.delete(goal)
    db.commit()
    return MessageResponse(message="Savings goal deleted.")
