import math
from decimal import Decimal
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
from app.models.wealth import Debt, DebtPayment
from app.schemas.common import MessageResponse
from app.schemas.wealth import DebtCreate, DebtOut, DebtPaymentCreate, DebtPaymentOut, DebtUpdate
from app.services.accounting import apply_transaction_effect, log_audit
from app.services.categorization import categorize_transaction

router = APIRouter(prefix="/debts", tags=["Debt & EMI"])


def _estimate_months_remaining(debt: Debt) -> tuple[int | None, bool]:
    bal = to_money(debt.outstanding_balance)
    emi = to_money(debt.emi_amount)
    if bal <= ZERO:
        return 0, False
    if emi <= ZERO:
        return None, False
    if debt.interest_rate is None or debt.interest_rate == ZERO:
        return math.ceil(float(bal / emi)), True
    monthly_rate = float(debt.interest_rate) / 100.0 / 12.0
    emi_f = float(emi)
    bal_f = float(bal)
    if emi_f <= bal_f * monthly_rate:
        return None, True
    months = -math.log(1.0 - (monthly_rate * bal_f) / emi_f) / math.log(1.0 + monthly_rate)
    return math.ceil(months), True


def _serialize_debt(debt: Debt) -> DebtOut:
    est_months, is_approx = _estimate_months_remaining(debt)
    payments = sorted(debt.payments, key=lambda p: p.payment_date, reverse=True)
    return DebtOut(
        id=debt.id,
        debt_name=debt.debt_name,
        debt_type=debt.debt_type,
        principal_amount=debt.principal_amount,
        outstanding_balance=debt.outstanding_balance,
        interest_rate=debt.interest_rate,
        emi_amount=debt.emi_amount,
        due_day=debt.due_day,
        due_date=debt.due_date,
        start_date=debt.start_date,
        end_date=debt.end_date,
        payment_frequency=debt.payment_frequency,
        status=debt.status,
        notes=debt.notes,
        estimated_months_remaining=est_months,
        is_estimate_approximate=is_approx,
        payments=[DebtPaymentOut.model_validate(p) for p in payments],
        created_at=debt.created_at,
    )


@router.get("", response_model=list[DebtOut])
def list_debts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    debts = db.scalars(
        select(Debt).where(Debt.user_id == user.id).order_by(Debt.created_at.desc())
    ).all()
    return [_serialize_debt(d) for d in debts]


@router.post("", response_model=DebtOut, status_code=status.HTTP_201_CREATED)
def create_debt(
    payload: DebtCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    principal = to_money(payload.principal_amount)
    outstanding = to_money(payload.outstanding_balance) if payload.outstanding_balance is not None else principal
    debt = Debt(
        user_id=user.id,
        debt_name=payload.debt_name.strip(),
        debt_type=payload.debt_type,
        principal_amount=principal,
        outstanding_balance=outstanding,
        interest_rate=payload.interest_rate,
        emi_amount=to_money(payload.emi_amount),
        due_day=payload.due_day,
        due_date=payload.due_date,
        start_date=payload.start_date,
        end_date=payload.end_date,
        payment_frequency=payload.payment_frequency,
        status="paid_off" if outstanding == ZERO else "active",
        notes=payload.notes,
    )
    db.add(debt)
    db.flush()
    log_audit(db, user.id, "debt_created", "debt", str(debt.id))
    db.commit()
    db.refresh(debt)
    return _serialize_debt(debt)


@router.put("/{debt_id}", response_model=DebtOut)
def update_debt(
    debt_id: UUID,
    payload: DebtUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    debt = db.get(Debt, debt_id)
    if not debt or debt.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Debt not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field in ("outstanding_balance", "emi_amount") and value is not None:
            value = to_money(value)
        setattr(debt, field, value)
    if to_money(debt.outstanding_balance) == ZERO and debt.status == "active":
        debt.status = "paid_off"
    db.commit()
    db.refresh(debt)
    return _serialize_debt(debt)


@router.post("/{debt_id}/payments", response_model=DebtOut, status_code=status.HTTP_201_CREATED)
def record_debt_payment(
    debt_id: UUID,
    payload: DebtPaymentCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    debt = db.get(Debt, debt_id)
    if not debt or debt.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Debt not found")

    amt = to_money(payload.amount)
    is_split_known = payload.principal_portion is not None or payload.interest_portion is not None
    principal_part = to_money(payload.principal_portion) if payload.principal_portion is not None else None
    interest_part = to_money(payload.interest_portion) if payload.interest_portion is not None else None

    if is_split_known:
        p = principal_part or ZERO
        i = interest_part or ZERO
        if abs((p + i) - amt) > Decimal("0.01"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Principal + interest portions must equal the total payment amount.",
            )
        debt.outstanding_balance = max(ZERO, to_money(debt.outstanding_balance) - p)
    else:
        # When split is unknown, do NOT fabricate an interest/principal split.
        # Record explicitly as unsplit payment and do not corrupt principal split fields.
        principal_part = None
        interest_part = None

    tx_id = None
    if payload.record_transaction and payload.account_id:
        acc = db.get(FinancialAccount, payload.account_id)
        if not acc or acc.user_id != user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
        cat = categorize_transaction(db, user.id, f"EMI {debt.debt_name}", debt.debt_name, "debt_repayment")
        tx = Transaction(
            user_id=user.id,
            account_id=acc.id,
            transaction_type="debt_repayment",
            amount=amt,
            currency=acc.currency,
            transaction_date=payload.payment_date,
            description=f"Debt payment: {debt.debt_name}" + ("" if is_split_known else " (unsplit)"),
            merchant=debt.debt_name,
            category_id=cat.id if cat else None,
            payment_method="bank_transfer",
            import_source="manual",
            notes=payload.notes,
        )
        db.add(tx)
        db.flush()
        apply_transaction_effect(db, tx, multiplier=1)
        tx_id = tx.id

    payment = DebtPayment(
        debt_id=debt.id,
        user_id=user.id,
        transaction_id=tx_id,
        amount=amt,
        principal_portion=principal_part,
        interest_portion=interest_part,
        is_split_known=is_split_known,
        payment_date=payload.payment_date,
        notes=payload.notes or (None if is_split_known else "Unsplit debt payment (principal/interest breakdown not provided)"),
    )
    db.add(payment)

    if to_money(debt.outstanding_balance) == ZERO and debt.status == "active":
        debt.status = "paid_off"

    log_audit(db, user.id, "debt_payment_recorded", "debt", str(debt.id))
    db.commit()
    db.refresh(debt)
    return _serialize_debt(debt)


@router.delete("/{debt_id}", response_model=MessageResponse)
def delete_debt(
    debt_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    debt = db.get(Debt, debt_id)
    if not debt or debt.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Debt not found")
    db.delete(debt)
    db.commit()
    return MessageResponse(message="Debt record deleted.")
