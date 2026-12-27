from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Literal, Optional
from uuid import UUID
from pydantic import BaseModel, Field
from app.schemas.common import ORMBase

TransactionType = Literal[
    "income",
    "expense",
    "transfer",
    "cash_withdrawal",
    "cash_deposit",
    "savings_contribution",
    "investment_contribution",
    "debt_repayment",
    "refund",
]

PaymentMethod = Literal[
    "upi",
    "cash",
    "debit_card",
    "credit_card",
    "bank_transfer",
    "net_banking",
    "other",
]


class CategoryOut(ORMBase):
    id: UUID
    category_name: str
    category_type: str
    is_active: bool
    is_custom: bool = False


class CategoryCreate(BaseModel):
    category_name: str = Field(..., min_length=1, max_length=80)
    category_type: Literal["income", "expense", "financial_activity"] = "expense"


class CategorizationRuleCreate(BaseModel):
    keyword: str = Field(..., min_length=2, max_length=120)
    category_id: UUID
    priority: int = Field(default=100, ge=1, le=1000)


class CategorizationRuleOut(ORMBase):
    id: UUID
    keyword: str
    category_id: UUID
    priority: int
    source: str
    hit_count: int


class TransactionCreate(BaseModel):
    account_id: UUID
    destination_account_id: Optional[UUID] = None
    transaction_type: TransactionType
    amount: Decimal = Field(..., gt=0)
    currency: str = Field(default="INR", max_length=10)
    transaction_date: date
    transaction_time: Optional[time] = None
    description: str = Field(..., min_length=1, max_length=255)
    merchant: Optional[str] = Field(None, max_length=150)
    category_id: Optional[UUID] = None
    payment_method: PaymentMethod = "upi"
    transaction_reference: Optional[str] = Field(None, max_length=120)
    idempotency_key: Optional[str] = Field(None, max_length=128)
    import_source: Literal["manual", "sms", "csv", "pdf"] = "manual"
    related_transaction_id: Optional[UUID] = None
    notes: Optional[str] = None
    is_pending: bool = False
    is_recurring: bool = False
    recurring_frequency: Optional[str] = None
    learn_category_rule: bool = False


class TransactionUpdate(BaseModel):
    account_id: Optional[UUID] = None
    destination_account_id: Optional[UUID] = None
    transaction_type: Optional[TransactionType] = None
    amount: Optional[Decimal] = Field(None, gt=0)
    transaction_date: Optional[date] = None
    transaction_time: Optional[time] = None
    description: Optional[str] = Field(None, min_length=1, max_length=255)
    merchant: Optional[str] = Field(None, max_length=150)
    category_id: Optional[UUID] = None
    payment_method: Optional[PaymentMethod] = None
    transaction_reference: Optional[str] = Field(None, max_length=120)
    notes: Optional[str] = None
    is_pending: Optional[bool] = None
    needs_review: Optional[bool] = None
    review_reason: Optional[str] = None
    is_recurring: Optional[bool] = None
    recurring_frequency: Optional[str] = None
    learn_category_rule: bool = True


class TransactionOut(ORMBase):
    id: UUID
    account_id: UUID
    account_name: Optional[str] = None
    destination_account_id: Optional[UUID] = None
    destination_account_name: Optional[str] = None
    transaction_type: str
    amount: Decimal
    currency: str
    transaction_date: date
    transaction_time: Optional[time] = None
    description: str
    merchant: Optional[str] = None
    category_id: Optional[UUID] = None
    category_name: Optional[str] = None
    payment_method: str
    transaction_reference: Optional[str] = None
    import_source: str
    notes: Optional[str] = None
    is_pending: bool
    needs_review: bool
    review_reason: Optional[str] = None
    is_recurring: bool
    recurring_frequency: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class TransactionListResponse(BaseModel):
    items: list[TransactionOut]
    total: int
    page: int
    page_size: int


class ImportPreviewRow(BaseModel):
    row_index: int
    transaction_date: Optional[str] = None
    description: str
    merchant: Optional[str] = None
    amount: Optional[Decimal] = None
    transaction_type: str = "expense"
    payment_method: str = "bank_transfer"
    category_id: Optional[UUID] = None
    category_name: Optional[str] = None
    transaction_reference: Optional[str] = None
    balance_after: Optional[Decimal] = None
    is_valid: bool = True
    errors: list[str] = Field(default_factory=list)
    is_duplicate: bool = False
    duplicate_reason: Optional[str] = None
    duplicate_match_id: Optional[UUID] = None
    include: bool = True


class ImportPreviewResponse(BaseModel):
    file_name: str
    file_type: str
    headers: list[str] = Field(default_factory=list)
    suggested_mapping: dict[str, Optional[str]] = Field(default_factory=dict)
    total_rows: int
    valid_rows: int
    invalid_rows: int
    duplicate_rows: int
    rows: list[ImportPreviewRow]
    warning: Optional[str] = None


class ImportConfirmRow(BaseModel):
    row_index: int
    transaction_date: date
    description: str = Field(..., min_length=1, max_length=255)
    merchant: Optional[str] = None
    amount: Decimal = Field(..., gt=0)
    transaction_type: TransactionType = "expense"
    payment_method: PaymentMethod = "bank_transfer"
    category_id: Optional[UUID] = None
    destination_account_id: Optional[UUID] = None
    transaction_reference: Optional[str] = None
    notes: Optional[str] = None
    include: bool = True


class ImportConfirmRequest(BaseModel):
    account_id: UUID
    file_name: str = Field(..., max_length=255)
    file_type: Literal["csv", "pdf"] = "csv"
    rows: list[ImportConfirmRow]


class TransactionImportOut(ORMBase):
    id: UUID
    account_id: UUID
    file_name: str
    file_type: str
    import_status: str
    total_rows: int
    imported_rows: int
    skipped_rows: int
    failed_rows: int
    created_at: datetime


class MobileSmsSyncItem(BaseModel):
    idempotency_key: str = Field(..., min_length=4, max_length=128)
    amount: Optional[Decimal] = None
    transaction_type: Optional[str] = None
    transaction_date: Optional[date] = None
    transaction_time: Optional[time] = None
    merchant: Optional[str] = Field(None, max_length=150)
    description: Optional[str] = Field(None, max_length=255)
    account_mask: Optional[str] = Field(None, max_length=16)
    bank_name: Optional[str] = Field(None, max_length=80)
    transaction_reference: Optional[str] = Field(None, max_length=120)
    payment_method: Optional[str] = None
    currency: str = Field(default="INR", max_length=10)
    confidence: Optional[float] = Field(None, ge=0, le=1)
    needs_review: bool = False
    review_reason: Optional[str] = None


class MobileSmsSyncRequest(BaseModel):
    device_identifier: str = Field(..., min_length=4, max_length=128)
    account_id: Optional[UUID] = None
    transactions: list[MobileSmsSyncItem] = Field(..., max_length=200)


class MobileSmsSyncResult(BaseModel):
    synced: int
    duplicates: int
    queued_for_review: int
    failed: int
    details: list[dict[str, Any]]
