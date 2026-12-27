import json
from datetime import date
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.decimal_utils import to_money
from app.models.account import FinancialAccount
from app.models.transaction import (
    CategorizationRule,
    Transaction,
    TransactionCategory,
    TransactionImport,
)
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.transaction import (
    CategorizationRuleCreate,
    CategorizationRuleOut,
    CategoryCreate,
    CategoryOut,
    ImportConfirmRequest,
    ImportPreviewResponse,
    ImportPreviewRow,
    TransactionCreate,
    TransactionImportOut,
    TransactionListResponse,
    TransactionOut,
    TransactionUpdate,
)
from app.services.accounting import (
    apply_transaction_effect,
    log_audit,
    resolve_destination_account,
)
from app.services.budget_engine import evaluate_budget_alerts
from app.services.categorization import categorize_transaction, learn_rule_from_correction
from app.services.duplicate_detection import find_duplicate_match
from app.services.notifications import create_notification_if_new
from app.services.seed import ensure_system_categories
from app.services.statement_parser import parse_csv_statement, parse_pdf_statement

router = APIRouter(prefix="/transactions", tags=["Transactions"])


def _serialize_tx(tx: Transaction) -> TransactionOut:
    return TransactionOut(
        id=tx.id,
        account_id=tx.account_id,
        account_name=tx.account.account_name if tx.account else None,
        destination_account_id=tx.destination_account_id,
        destination_account_name=tx.destination_account.account_name if tx.destination_account else None,
        transaction_type=tx.transaction_type,
        amount=tx.amount,
        currency=tx.currency,
        transaction_date=tx.transaction_date,
        transaction_time=tx.transaction_time,
        description=tx.description,
        merchant=tx.merchant,
        category_id=tx.category_id,
        category_name=tx.category.category_name if tx.category else None,
        payment_method=tx.payment_method,
        transaction_reference=tx.transaction_reference,
        import_source=tx.import_source,
        notes=tx.notes,
        is_pending=tx.is_pending,
        needs_review=tx.needs_review,
        review_reason=tx.review_reason,
        is_recurring=tx.is_recurring,
        recurring_frequency=tx.recurring_frequency,
        created_at=tx.created_at,
        updated_at=tx.updated_at,
    )


def _get_owned_account(db: Session, user_id: UUID, account_id: UUID) -> FinancialAccount:
    acc = db.get(FinancialAccount, account_id)
    if not acc or acc.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Financial account not found")
    return acc


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ensure_system_categories(db)
    db.commit()
    cats = db.scalars(
        select(TransactionCategory)
        .where(
            TransactionCategory.is_active.is_(True),
            (TransactionCategory.user_id.is_(None)) | (TransactionCategory.user_id == user.id),
        )
        .order_by(TransactionCategory.category_type.asc(), TransactionCategory.category_name.asc())
    ).all()
    return [
        CategoryOut(
            id=c.id,
            category_name=c.category_name,
            category_type=c.category_type,
            is_active=c.is_active,
            is_custom=c.user_id is not None,
        )
        for c in cats
    ]


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cat = TransactionCategory(
        user_id=user.id,
        category_name=payload.category_name.strip(),
        category_type=payload.category_type,
        is_active=True,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return CategoryOut(
        id=cat.id,
        category_name=cat.category_name,
        category_type=cat.category_type,
        is_active=cat.is_active,
        is_custom=True,
    )


@router.get("/rules", response_model=list[CategorizationRuleOut])
def list_rules(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(CategorizationRule)
        .where(CategorizationRule.user_id == user.id)
        .order_by(CategorizationRule.priority.asc())
    ).all()


@router.post("/rules", response_model=CategorizationRuleOut, status_code=status.HTTP_201_CREATED)
def create_rule(
    payload: CategorizationRuleCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cat = db.get(TransactionCategory, payload.category_id)
    if not cat or (cat.user_id is not None and cat.user_id != user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    rule = CategorizationRule(
        user_id=user.id,
        keyword=payload.keyword.strip().lower(),
        category_id=cat.id,
        priority=payload.priority,
        source="user",
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@router.get("/imports", response_model=list[TransactionImportOut])
def list_imports(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(TransactionImport)
        .where(TransactionImport.user_id == user.id)
        .order_by(TransactionImport.created_at.desc())
    ).all()


@router.post("/import/preview", response_model=ImportPreviewResponse)
async def preview_statement_import(
    account_id: UUID = Form(...),
    column_mapping: Optional[str] = Form(None),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    _get_owned_account(db, user.id, account_id)

    filename = (file.filename or "statement.csv").strip()
    lower_name = filename.lower()
    if lower_name.endswith(".csv"):
        file_type = "csv"
    elif lower_name.endswith(".pdf"):
        file_type = "pdf"
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Please upload a .csv or text-based .pdf bank statement.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    mapping_dict = None
    if column_mapping:
        try:
            mapping_dict = json.loads(column_mapping)
        except json.JSONDecodeError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid column_mapping JSON.")

    headers: list[str] = []
    suggested_mapping: dict[str, Optional[str]] = {}
    warning: Optional[str] = None

    try:
        if file_type == "csv":
            headers, suggested_mapping, raw_rows = parse_csv_statement(content, mapping_dict)
        else:
            raw_rows, warning = parse_pdf_statement(content)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    preview_rows: list[ImportPreviewRow] = []
    valid_count = 0
    invalid_count = 0
    dup_count = 0

    for row in raw_rows:
        cat = None
        if row["is_valid"]:
            cat = categorize_transaction(
                db,
                user.id,
                row["description"],
                row.get("merchant"),
                row["transaction_type"],
            )
            valid_count += 1
        else:
            invalid_count += 1

        is_dup = False
        dup_reason = None
        dup_id = None
        if row["is_valid"] and row.get("amount") and row.get("transaction_date"):
            tx_date_obj = date.fromisoformat(row["transaction_date"])
            match, reason = find_duplicate_match(
                db,
                user.id,
                account_id,
                row["amount"],
                tx_date_obj,
                row["description"],
                row["transaction_type"],
                transaction_reference=row.get("transaction_reference"),
            )
            if match:
                is_dup = True
                dup_reason = reason
                dup_id = match.id
                dup_count += 1

        preview_rows.append(
            ImportPreviewRow(
                row_index=row["row_index"],
                transaction_date=row.get("transaction_date"),
                description=row["description"],
                merchant=row.get("merchant"),
                amount=row.get("amount"),
                transaction_type=row["transaction_type"],
                payment_method=row["payment_method"],
                category_id=cat.id if cat else None,
                category_name=cat.category_name if cat else None,
                transaction_reference=row.get("transaction_reference"),
                balance_after=row.get("balance_after"),
                is_valid=row["is_valid"],
                errors=row["errors"],
                is_duplicate=is_dup,
                duplicate_reason=dup_reason,
                duplicate_match_id=dup_id,
                include=row["is_valid"] and not is_dup,
            )
        )

    db.commit()  # persist newly seeded system categories if any
    return ImportPreviewResponse(
        file_name=filename,
        file_type=file_type,
        headers=headers,
        suggested_mapping=suggested_mapping,
        total_rows=len(preview_rows),
        valid_rows=valid_count,
        invalid_rows=invalid_count,
        duplicate_rows=dup_count,
        rows=preview_rows,
        warning=warning,
    )


@router.post("/import/confirm", response_model=TransactionImportOut, status_code=status.HTTP_201_CREATED)
def confirm_statement_import(
    payload: ImportConfirmRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _get_owned_account(db, user.id, payload.account_id)
    imp = TransactionImport(
        user_id=user.id,
        account_id=account.id,
        file_name=payload.file_name,
        file_type=payload.file_type,
        import_status="completed",
        total_rows=len(payload.rows),
    )
    db.add(imp)
    db.flush()

    imported = 0
    skipped = 0
    failed = 0

    for row in payload.rows:
        if not row.include:
            skipped += 1
            continue
        try:
            dest_id = resolve_destination_account(
                db, user.id, row.transaction_type, account, row.destination_account_id
            )
            cat_id = row.category_id
            if not cat_id:
                cat = categorize_transaction(db, user.id, row.description, row.merchant, row.transaction_type)
                cat_id = cat.id if cat else None

            tx = Transaction(
                user_id=user.id,
                account_id=account.id,
                destination_account_id=dest_id,
                transaction_type=row.transaction_type,
                amount=to_money(row.amount),
                currency=account.currency,
                transaction_date=row.transaction_date,
                description=row.description.strip(),
                merchant=row.merchant.strip() if row.merchant else None,
                category_id=cat_id,
                payment_method=row.payment_method,
                transaction_reference=row.transaction_reference.strip() if row.transaction_reference else None,
                import_source=payload.file_type,
                import_id=imp.id,
                notes=row.notes,
            )
            db.add(tx)
            db.flush()
            apply_transaction_effect(db, tx, multiplier=1)
            imported += 1
        except Exception:
            failed += 1

    imp.imported_rows = imported
    imp.skipped_rows = skipped
    imp.failed_rows = failed
    if failed > 0 and imported == 0:
        imp.import_status = "failed"
    elif failed > 0:
        imp.import_status = "partial"

    create_notification_if_new(
        db,
        user.id,
        "statement_import",
        f"Statement imported: {payload.file_name}",
        f"Imported {imported} transaction(s), skipped {skipped}, failed {failed}.",
        severity="success" if failed == 0 else "warning",
    )
    if imported > 0:
        evaluate_budget_alerts(db, user.id)
    log_audit(db, user.id, "statement_imported", "transaction_import", str(imp.id))
    db.commit()
    db.refresh(imp)
    return imp


@router.get("", response_model=TransactionListResponse)
def list_transactions(
    search: Optional[str] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    category_id: Optional[UUID] = Query(None),
    account_id: Optional[UUID] = Query(None),
    payment_method: Optional[str] = Query(None),
    transaction_type: Optional[str] = Query(None),
    import_source: Optional[str] = Query(None),
    needs_review: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Transaction).where(Transaction.user_id == user.id)
    count_stmt = select(func.count(Transaction.id)).where(Transaction.user_id == user.id)

    if start_date:
        stmt = stmt.where(Transaction.transaction_date >= start_date)
        count_stmt = count_stmt.where(Transaction.transaction_date >= start_date)
    if end_date:
        stmt = stmt.where(Transaction.transaction_date <= end_date)
        count_stmt = count_stmt.where(Transaction.transaction_date <= end_date)
    if category_id:
        stmt = stmt.where(Transaction.category_id == category_id)
        count_stmt = count_stmt.where(Transaction.category_id == category_id)
    if account_id:
        stmt = stmt.where(
            (Transaction.account_id == account_id) | (Transaction.destination_account_id == account_id)
        )
        count_stmt = count_stmt.where(
            (Transaction.account_id == account_id) | (Transaction.destination_account_id == account_id)
        )
    if payment_method:
        stmt = stmt.where(Transaction.payment_method == payment_method)
        count_stmt = count_stmt.where(Transaction.payment_method == payment_method)
    if transaction_type:
        stmt = stmt.where(Transaction.transaction_type == transaction_type)
        count_stmt = count_stmt.where(Transaction.transaction_type == transaction_type)
    if import_source:
        stmt = stmt.where(Transaction.import_source == import_source)
        count_stmt = count_stmt.where(Transaction.import_source == import_source)
    if needs_review is not None:
        stmt = stmt.where(Transaction.needs_review == needs_review)
        count_stmt = count_stmt.where(Transaction.needs_review == needs_review)
    if search:
        term = f"%{search.strip()}%"
        cond = (
            Transaction.description.ilike(term)
            | Transaction.merchant.ilike(term)
            | Transaction.transaction_reference.ilike(term)
            | Transaction.notes.ilike(term)
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = db.scalar(count_stmt) or 0
    items = db.scalars(
        stmt.order_by(Transaction.transaction_date.desc(), Transaction.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return TransactionListResponse(
        items=[_serialize_tx(t) for t in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = _get_owned_account(db, user.id, payload.account_id)
    try:
        dest_id = resolve_destination_account(
            db, user.id, payload.transaction_type, account, payload.destination_account_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    cat_id = payload.category_id
    if cat_id:
        cat = db.get(TransactionCategory, cat_id)
        if not cat or (cat.user_id is not None and cat.user_id != user.id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    else:
        cat = categorize_transaction(
            db, user.id, payload.description, payload.merchant, payload.transaction_type
        )
        cat_id = cat.id if cat else None

    if payload.learn_category_rule and cat_id:
        learn_rule_from_correction(db, user.id, payload.merchant, payload.description, cat_id)

    dup_match, dup_reason = find_duplicate_match(
        db,
        user.id,
        account.id,
        payload.amount,
        payload.transaction_date,
        payload.description,
        payload.transaction_type,
        transaction_reference=payload.transaction_reference,
        idempotency_key=payload.idempotency_key,
    )

    tx = Transaction(
        user_id=user.id,
        account_id=account.id,
        destination_account_id=dest_id,
        transaction_type=payload.transaction_type,
        amount=to_money(payload.amount),
        currency=payload.currency.upper(),
        transaction_date=payload.transaction_date,
        transaction_time=payload.transaction_time,
        description=payload.description.strip(),
        merchant=payload.merchant.strip() if payload.merchant else None,
        category_id=cat_id,
        payment_method=payload.payment_method,
        transaction_reference=payload.transaction_reference.strip() if payload.transaction_reference else None,
        idempotency_key=payload.idempotency_key,
        import_source=payload.import_source,
        related_transaction_id=payload.related_transaction_id,
        notes=payload.notes,
        is_pending=payload.is_pending,
        needs_review=bool(dup_match),
        review_reason=dup_reason,
        is_recurring=payload.is_recurring,
        recurring_frequency=payload.recurring_frequency,
    )
    db.add(tx)
    db.flush()
    apply_transaction_effect(db, tx, multiplier=1)
    if tx.transaction_type == "expense" and not tx.is_pending:
        evaluate_budget_alerts(db, user.id, tx.transaction_date)
    log_audit(db, user.id, "transaction_created", "transaction", str(tx.id))
    db.commit()
    db.refresh(tx)
    return _serialize_tx(tx)


@router.get("/{transaction_id}", response_model=TransactionOut)
def get_transaction(
    transaction_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tx = db.get(Transaction, transaction_id)
    if not tx or tx.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    return _serialize_tx(tx)


@router.put("/{transaction_id}", response_model=TransactionOut)
def update_transaction(
    transaction_id: UUID,
    payload: TransactionUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tx = db.get(Transaction, transaction_id)
    if not tx or tx.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")

    # Reverse old balance effect first
    apply_transaction_effect(db, tx, multiplier=-1)

    old_category_id = tx.category_id
    updates = payload.model_dump(exclude_unset=True)
    learn = updates.pop("learn_category_rule", True)

    if "account_id" in updates and updates["account_id"] is not None:
        _get_owned_account(db, user.id, updates["account_id"])
    if "category_id" in updates and updates["category_id"] is not None:
        cat = db.get(TransactionCategory, updates["category_id"])
        if not cat or (cat.user_id is not None and cat.user_id != user.id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")

    for field, value in updates.items():
        if field == "amount" and value is not None:
            value = to_money(value)
        setattr(tx, field, value)

    if tx.transaction_type in ("cash_withdrawal", "cash_deposit"):
        source_acc = db.get(FinancialAccount, tx.account_id)
        if source_acc:
            tx.destination_account_id = resolve_destination_account(
                db, user.id, tx.transaction_type, source_acc, tx.destination_account_id
            )

    if learn and tx.category_id and tx.category_id != old_category_id:
        learn_rule_from_correction(db, user.id, tx.merchant, tx.description, tx.category_id)

    # Re-apply updated balance effect
    apply_transaction_effect(db, tx, multiplier=1)
    log_audit(db, user.id, "transaction_updated", "transaction", str(tx.id))
    db.commit()
    db.refresh(tx)
    return _serialize_tx(tx)


@router.delete("/{transaction_id}", response_model=MessageResponse)
def delete_transaction(
    transaction_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tx = db.get(Transaction, transaction_id)
    if not tx or tx.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    apply_transaction_effect(db, tx, multiplier=-1)
    log_audit(db, user.id, "transaction_deleted", "transaction", str(tx.id))
    db.delete(tx)
    db.commit()
    return MessageResponse(message="Transaction deleted and account balances reversed.")
