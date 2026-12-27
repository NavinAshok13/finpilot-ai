from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.decimal_utils import to_money
from app.models.account import FinancialAccount
from app.models.transaction import Transaction
from app.models.user import MobileDevice, User, UserPreference
from app.schemas.auth import MobileDeviceOut, MobileDeviceRegisterRequest, MobileDeviceRevokeRequest
from app.schemas.common import MessageResponse
from app.schemas.transaction import MobileSmsSyncRequest, MobileSmsSyncResult
from app.services.accounting import apply_transaction_effect, log_audit, resolve_destination_account
from app.services.budget_engine import evaluate_budget_alerts
from app.services.categorization import categorize_transaction
from app.services.duplicate_detection import find_duplicate_match
from app.services.notifications import create_notification_if_new

router = APIRouter(prefix="/mobile", tags=["Mobile SMS Companion"])


@router.post("/device/register", response_model=MobileDeviceOut, status_code=status.HTTP_201_CREATED)
def register_device(
    payload: MobileDeviceRegisterRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    device = db.scalars(
        select(MobileDevice).where(
            MobileDevice.user_id == user.id,
            MobileDevice.device_identifier == payload.device_identifier,
        )
    ).first()
    if device:
        device.device_name = payload.device_name
        device.platform = payload.platform
        device.sms_permission_granted = payload.sms_permission_granted
        device.is_active = True
        device.revoked_at = None
    else:
        device = MobileDevice(
            user_id=user.id,
            device_name=payload.device_name,
            device_identifier=payload.device_identifier,
            platform=payload.platform,
            sms_permission_granted=payload.sms_permission_granted,
            is_active=True,
        )
        db.add(device)

    pref = db.scalars(select(UserPreference).where(UserPreference.user_id == user.id)).first()
    if not pref:
        pref = UserPreference(user_id=user.id)
        db.add(pref)
    if payload.sms_permission_granted:
        pref.sms_tracking_enabled = True

    log_audit(db, user.id, "mobile_device_registered", "mobile_device", payload.device_identifier)
    db.commit()
    db.refresh(device)
    return device


@router.post("/device/revoke", response_model=MessageResponse)
def revoke_device(
    payload: MobileDeviceRevokeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    revoked = 0
    stmt = select(MobileDevice).where(MobileDevice.user_id == user.id, MobileDevice.is_active.is_(True))
    if payload.device_id:
        stmt = stmt.where(MobileDevice.id == payload.device_id)
    elif payload.device_identifier:
        stmt = stmt.where(MobileDevice.device_identifier == payload.device_identifier)
    devices = db.scalars(stmt).all()
    for d in devices:
        d.is_active = False
        d.sms_permission_granted = False
        d.revoked_at = now
        revoked += 1

    active_remaining = db.scalars(
        select(MobileDevice).where(
            MobileDevice.user_id == user.id,
            MobileDevice.is_active.is_(True),
            MobileDevice.sms_permission_granted.is_(True),
        )
    ).first()
    if not active_remaining:
        pref = db.scalars(select(UserPreference).where(UserPreference.user_id == user.id)).first()
        if pref:
            pref.sms_tracking_enabled = False

    log_audit(db, user.id, "mobile_device_revoked", "mobile_device", str(payload.device_id or payload.device_identifier or "all"))
    db.commit()
    return MessageResponse(message=f"Revoked {revoked} device(s) and stopped SMS synchronization.")


@router.get("/sync-status")
def sync_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    devices = db.scalars(
        select(MobileDevice).where(MobileDevice.user_id == user.id).order_by(MobileDevice.created_at.desc())
    ).all()
    pref = db.scalars(select(UserPreference).where(UserPreference.user_id == user.id)).first()
    review_count = len(
        db.scalars(
            select(Transaction).where(
                Transaction.user_id == user.id,
                Transaction.import_source == "sms",
                Transaction.needs_review.is_(True),
            )
        ).all()
    )
    return {
        "sms_tracking_enabled": pref.sms_tracking_enabled if pref else False,
        "devices": [MobileDeviceOut.model_validate(d).model_dump() for d in devices],
        "pending_sms_review_count": review_count,
    }


@router.post("/transactions/sync", response_model=MobileSmsSyncResult)
def sync_mobile_transactions(
    payload: MobileSmsSyncRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    device = db.scalars(
        select(MobileDevice).where(
            MobileDevice.user_id == user.id,
            MobileDevice.device_identifier == payload.device_identifier,
            MobileDevice.is_active.is_(True),
        )
    ).first()
    if not device:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Mobile device is not registered or has been revoked.",
        )

    accounts = db.scalars(
        select(FinancialAccount).where(FinancialAccount.user_id == user.id, FinancialAccount.is_active.is_(True))
    ).all()
    if not accounts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please create at least one financial account in FinPilot AI before syncing SMS transactions.",
        )

    explicit_account = None
    if payload.account_id:
        explicit_account = next((a for a in accounts if a.id == payload.account_id), None)

    synced = 0
    duplicates = 0
    queued_for_review = 0
    failed = 0
    details: list[dict] = []

    for item in payload.transactions:
        try:
            # Match account by mask if provided, else explicit, else first bank/active account
            target_account = explicit_account
            if not target_account and item.account_mask:
                target_account = next((a for a in accounts if a.account_mask and a.account_mask.endswith(item.account_mask[-4:])), None)
            if not target_account:
                target_account = next((a for a in accounts if a.account_type == "bank"), accounts[0])

            needs_review = item.needs_review
            review_reason = item.review_reason
            if item.amount is None or item.amount <= 0 or not item.transaction_type:
                queued_for_review += 1
                details.append(
                    {
                        "idempotency_key": item.idempotency_key,
                        "status": "needs_review_incomplete",
                        "reason": review_reason or "Missing amount or transaction type from SMS format",
                    }
                )
                create_notification_if_new(
                    db,
                    user.id,
                    "sms_review_required",
                    "SMS transaction needs manual entry",
                    review_reason or "An eligible bank SMS format could not be parsed automatically. Please record it manually.",
                    severity="info",
                    dedup_key=f"sms_incomplete:{item.idempotency_key}",
                )
                continue

            tx_date = item.transaction_date or date.today()
            desc = (item.description or item.merchant or "SMS detected transaction")[:255]
            tx_type = item.transaction_type if item.transaction_type in (
                "income", "expense", "transfer", "cash_withdrawal", "cash_deposit",
                "savings_contribution", "investment_contribution", "debt_repayment", "refund",
            ) else "expense"
            pay_method = item.payment_method if item.payment_method in (
                "upi", "cash", "debit_card", "credit_card", "bank_transfer", "net_banking", "other",
            ) else "other"

            dup, dup_reason = find_duplicate_match(
                db,
                user.id,
                target_account.id,
                item.amount,
                tx_date,
                desc,
                tx_type,
                transaction_reference=item.transaction_reference,
                idempotency_key=item.idempotency_key,
            )
            if dup:
                duplicates += 1
                details.append(
                    {
                        "idempotency_key": item.idempotency_key,
                        "status": "duplicate",
                        "existing_transaction_id": str(dup.id),
                        "reason": dup_reason,
                    }
                )
                continue

            cat = categorize_transaction(db, user.id, desc, item.merchant, tx_type)
            dest_id = resolve_destination_account(db, user.id, tx_type, target_account, None)
            tx = Transaction(
                user_id=user.id,
                account_id=target_account.id,
                destination_account_id=dest_id,
                transaction_type=tx_type,
                amount=to_money(item.amount),
                currency=item.currency.upper(),
                transaction_date=tx_date,
                transaction_time=item.transaction_time,
                description=desc,
                merchant=item.merchant,
                category_id=cat.id if cat else None,
                payment_method=pay_method,
                transaction_reference=item.transaction_reference,
                idempotency_key=item.idempotency_key,
                import_source="sms",
                needs_review=needs_review,
                review_reason=review_reason,
                notes=f"Synced from {device.device_name}" + (f" ({item.bank_name})" if item.bank_name else ""),
            )
            db.add(tx)
            db.flush()
            apply_transaction_effect(db, tx, multiplier=1)
            if needs_review:
                queued_for_review += 1
            else:
                synced += 1
            details.append({"idempotency_key": item.idempotency_key, "status": "synced", "transaction_id": str(tx.id)})
        except Exception as exc:
            failed += 1
            details.append({"idempotency_key": item.idempotency_key, "status": "failed", "reason": str(exc)})

    device.last_sync_at = datetime.now(timezone.utc)
    device.last_error = None if failed == 0 else f"{failed} item(s) failed during sync"
    if synced > 0:
        evaluate_budget_alerts(db, user.id)
    log_audit(db, user.id, "sms_transactions_synced", "mobile_device", str(device.id))
    db.commit()

    return MobileSmsSyncResult(
        synced=synced,
        duplicates=duplicates,
        queued_for_review=queued_for_review,
        failed=failed,
        details=details,
    )
