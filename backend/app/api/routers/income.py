import calendar
from datetime import date
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.decimal_utils import money_float, to_money, ZERO
from app.models.account import FinancialAccount
from app.models.planning import IncomeSource
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.planning import IncomeReceiveRequest, IncomeSourceCreate, IncomeSourceOut, IncomeSourceUpdate
from app.services.accounting import apply_transaction_effect, log_audit
from app.services.categorization import categorize_transaction

router = APIRouter(prefix="/income", tags=["Income"])


@router.get("", response_model=list[IncomeSourceOut])
def list_income_sources(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(IncomeSource)
        .where(IncomeSource.user_id == user.id)
        .order_by(IncomeSource.created_at.desc())
    ).all()


@router.get("/summary")
def income_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = date.today()
    month_start = today.replace(day=1)
    month_end = today.replace(day=calendar.monthrange(today.year, today.month)[1])

    sources = db.scalars(
        select(IncomeSource).where(IncomeSource.user_id == user.id, IncomeSource.is_active.is_(True))
    ).all()
    expected_monthly = ZERO
    for s in sources:
        amt = to_money(s.expected_amount)
        if s.frequency == "monthly":
            expected_monthly += amt
        elif s.frequency == "weekly":
            expected_monthly += amt * 4
        elif s.frequency == "biweekly":
            expected_monthly += amt * 2
        else:
            expected_monthly += amt

    received_txs = db.scalars(
        select(Transaction)
        .where(
            Transaction.user_id == user.id,
            Transaction.transaction_type == "income",
            Transaction.transaction_date >= month_start,
            Transaction.transaction_date <= month_end,
            Transaction.is_pending.is_(False),
        )
        .order_by(Transaction.transaction_date.desc())
    ).all()
    actual_received = sum((to_money(t.amount) for t in received_txs), ZERO)

    return {
        "month": today.strftime("%Y-%m"),
        "expected_monthly_income": money_float(expected_monthly),
        "actual_received_income": money_float(actual_received),
        "pending_expected_income": money_float(max(ZERO, expected_monthly - actual_received)),
        "received_transactions": [
            {
                "id": str(t.id),
                "date": t.transaction_date.isoformat(),
                "amount": money_float(t.amount),
                "description": t.description,
                "category": t.category.category_name if t.category else "Income",
            }
            for t in received_txs
        ],
    }


@router.post("", response_model=IncomeSourceOut, status_code=status.HTTP_201_CREATED)
def create_income_source(
    payload: IncomeSourceCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.target_account_id:
        acc = db.get(FinancialAccount, payload.target_account_id)
        if not acc or acc.user_id != user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target account not found")
    src = IncomeSource(
        user_id=user.id,
        name=payload.name.strip(),
        income_type=payload.income_type,
        expected_amount=to_money(payload.expected_amount),
        frequency=payload.frequency,
        expected_date=payload.expected_date,
        expected_day=payload.expected_day,
        target_account_id=payload.target_account_id,
        notes=payload.notes,
        is_active=True,
    )
    db.add(src)
    db.flush()
    log_audit(db, user.id, "income_source_created", "income_source", str(src.id))
    db.commit()
    db.refresh(src)
    return src


@router.put("/{source_id}", response_model=IncomeSourceOut)
def update_income_source(
    source_id: UUID,
    payload: IncomeSourceUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    src = db.get(IncomeSource, source_id)
    if not src or src.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Income source not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "expected_amount" and value is not None:
            value = to_money(value)
        setattr(src, field, value)
    db.commit()
    db.refresh(src)
    return src


@router.post("/{source_id}/receive", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
def record_income_receipt(
    source_id: UUID,
    payload: IncomeReceiveRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicitly confirm receipt of an expected income payment."""
    src = db.get(IncomeSource, source_id)
    if not src or src.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Income source not found")
    acc = db.get(FinancialAccount, payload.account_id)
    if not acc or acc.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")

    cat = categorize_transaction(db, user.id, f"{src.income_type} {src.name}", src.name, "income")
    tx = Transaction(
        user_id=user.id,
        account_id=acc.id,
        transaction_type="income",
        amount=to_money(payload.amount),
        currency=acc.currency,
        transaction_date=payload.received_date,
        description=f"{src.name} ({src.income_type})",
        merchant=src.name,
        category_id=cat.id if cat else None,
        payment_method="bank_transfer",
        import_source="manual",
        notes=payload.notes,
    )
    db.add(tx)
    db.flush()
    apply_transaction_effect(db, tx, multiplier=1)
    log_audit(db, user.id, "income_received", "transaction", str(tx.id))
    db.commit()
    return MessageResponse(message=f"Recorded receipt of ₹{to_money(payload.amount):,.2f} from {src.name}.")


@router.delete("/{source_id}", response_model=MessageResponse)
def delete_income_source(
    source_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    src = db.get(IncomeSource, source_id)
    if not src or src.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Income source not found")
    db.delete(src)
    db.commit()
    return MessageResponse(message="Income source deleted.")
