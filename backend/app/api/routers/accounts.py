from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.decimal_utils import to_money
from app.models.account import AccountBalanceAdjustment, FinancialAccount
from app.models.user import User
from app.schemas.account import (
    AccountAdjustmentOut,
    AccountCreate,
    AccountOut,
    AccountUpdate,
)
from app.schemas.common import MessageResponse
from app.services.accounting import log_audit

router = APIRouter(prefix="/accounts", tags=["Accounts"])


def _get_owned_account(db: Session, user_id: UUID, account_id: UUID) -> FinancialAccount:
    acc = db.get(FinancialAccount, account_id)
    if not acc or acc.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return acc


@router.get("", response_model=list[AccountOut])
def list_accounts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(FinancialAccount)
        .where(FinancialAccount.user_id == user.id)
        .order_by(FinancialAccount.created_at.asc())
    ).all()


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    opening = to_money(payload.opening_balance)
    acc = FinancialAccount(
        user_id=user.id,
        account_name=payload.account_name.strip(),
        account_type=payload.account_type,
        institution_name=payload.institution_name.strip() if payload.institution_name else None,
        account_mask=payload.account_mask.strip() if payload.account_mask else None,
        currency=payload.currency.upper(),
        opening_balance=opening,
        current_balance=opening,
        balance_is_verified=payload.balance_is_verified,
        is_active=True,
    )
    db.add(acc)
    db.flush()
    log_audit(db, user.id, "account_created", "financial_account", str(acc.id))
    db.commit()
    db.refresh(acc)
    return acc


@router.get("/{account_id}", response_model=AccountOut)
def get_account(
    account_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_owned_account(db, user.id, account_id)


@router.get("/{account_id}/adjustments", response_model=list[AccountAdjustmentOut])
def get_account_adjustments(
    account_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    acc = _get_owned_account(db, user.id, account_id)
    return db.scalars(
        select(AccountBalanceAdjustment)
        .where(
            AccountBalanceAdjustment.account_id == acc.id,
            AccountBalanceAdjustment.user_id == user.id,
        )
        .order_by(AccountBalanceAdjustment.created_at.desc())
    ).all()


@router.put("/{account_id}", response_model=AccountOut)
def update_account(
    account_id: UUID,
    payload: AccountUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    acc = _get_owned_account(db, user.id, account_id)
    data = payload.model_dump(exclude_unset=True)
    adjust_to = data.pop("adjust_balance_to", None)
    reason = data.pop("adjustment_reason", None)
    for field, value in data.items():
        if field == "currency" and value:
            value = value.upper()
        setattr(acc, field, value)

    if adjust_to is not None:
        prev = to_money(acc.current_balance)
        new_bal = to_money(adjust_to)
        if prev != new_bal:
            db.add(
                AccountBalanceAdjustment(
                    user_id=user.id,
                    account_id=acc.id,
                    previous_balance=prev,
                    new_balance=new_bal,
                    reason=reason or "Manual balance reconciliation",
                )
            )
            acc.current_balance = new_bal
            acc.balance_is_verified = True
            log_audit(db, user.id, "account_balance_adjusted", "financial_account", str(acc.id))

    log_audit(db, user.id, "account_updated", "financial_account", str(acc.id))
    db.commit()
    db.refresh(acc)
    return acc


@router.delete("/{account_id}", response_model=MessageResponse)
def delete_account(
    account_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    acc = _get_owned_account(db, user.id, account_id)
    log_audit(db, user.id, "account_deleted", "financial_account", str(acc.id))
    db.delete(acc)
    db.commit()
    return MessageResponse(message="Account deleted successfully")
