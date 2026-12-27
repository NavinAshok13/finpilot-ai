from datetime import date
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.decimal_utils import to_money
from app.models.planning import RecurringPayment
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.planning import (
    RecurringPaymentCreate,
    RecurringPaymentOut,
    RecurringPaymentUpdate,
)
from app.services.accounting import log_audit
from app.services.recurring_detection import advance_due_date, detect_recurring_suggestions

router = APIRouter(prefix="/recurring", tags=["Recurring Payments"])


def _serialize(r: RecurringPayment) -> RecurringPaymentOut:
    today = date.today()
    days_until = (r.next_due_date - today).days
    # Flag subscriptions paid > 75 days ago if monthly as possibly unused/stale
    possibly_unused = False
    if r.status == "active" and r.frequency == "monthly" and r.last_paid_date:
        if (today - r.last_paid_date).days > 75:
            possibly_unused = True
    return RecurringPaymentOut(
        id=r.id,
        account_id=r.account_id,
        category_id=r.category_id,
        category_name=r.category.category_name if r.category else None,
        merchant=r.merchant,
        expected_amount=r.expected_amount,
        frequency=r.frequency,
        next_due_date=r.next_due_date,
        last_paid_date=r.last_paid_date,
        status=r.status,
        confirmed_by_user=r.confirmed_by_user,
        notes=r.notes,
        days_until_due=days_until,
        possibly_unused=possibly_unused,
    )


@router.get("", response_model=list[RecurringPaymentOut])
def list_recurring(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = db.scalars(
        select(RecurringPayment)
        .where(RecurringPayment.user_id == user.id)
        .order_by(RecurringPayment.next_due_date.asc())
    ).all()
    return [_serialize(i) for i in items]


@router.post("/detect", response_model=list[RecurringPaymentOut])
def run_recurring_detection(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    created = detect_recurring_suggestions(db, user.id)
    db.commit()
    return [_serialize(c) for c in created]


@router.post("", response_model=RecurringPaymentOut, status_code=status.HTTP_201_CREATED)
def create_recurring(
    payload: RecurringPaymentCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = RecurringPayment(
        user_id=user.id,
        account_id=payload.account_id,
        category_id=payload.category_id,
        merchant=payload.merchant.strip(),
        expected_amount=to_money(payload.expected_amount),
        frequency=payload.frequency,
        next_due_date=payload.next_due_date,
        status="active",
        confirmed_by_user=True,
        notes=payload.notes,
    )
    db.add(rec)
    db.flush()
    log_audit(db, user.id, "recurring_created", "recurring_payment", str(rec.id))
    db.commit()
    db.refresh(rec)
    return _serialize(rec)


@router.put("/{recurring_id}", response_model=RecurringPaymentOut)
def update_recurring(
    recurring_id: UUID,
    payload: RecurringPaymentUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.get(RecurringPayment, recurring_id)
    if not rec or rec.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recurring payment not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "expected_amount" and value is not None:
            value = to_money(value)
        setattr(rec, field, value)
    db.commit()
    db.refresh(rec)
    return _serialize(rec)


@router.post("/{recurring_id}/mark-paid", response_model=RecurringPaymentOut)
def mark_recurring_paid(
    recurring_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.get(RecurringPayment, recurring_id)
    if not rec or rec.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recurring payment not found")
    rec.last_paid_date = date.today()
    rec.next_due_date = advance_due_date(rec.next_due_date, rec.frequency)
    db.commit()
    db.refresh(rec)
    return _serialize(rec)


@router.delete("/{recurring_id}", response_model=MessageResponse)
def delete_recurring(
    recurring_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.get(RecurringPayment, recurring_id)
    if not rec or rec.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recurring payment not found")
    db.delete(rec)
    db.commit()
    return MessageResponse(message="Recurring payment deleted.")
