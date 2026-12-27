from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID
from pydantic import BaseModel, Field
from app.schemas.common import ORMBase

AccountType = Literal["bank", "cash", "credit_card", "savings", "other"]


class AccountCreate(BaseModel):
    account_name: str = Field(..., min_length=1, max_length=120)
    account_type: AccountType
    institution_name: Optional[str] = Field(None, max_length=120)
    account_mask: Optional[str] = Field(None, max_length=16)
    currency: str = Field(default="INR", max_length=10)
    opening_balance: Decimal = Field(default=Decimal("0.00"))
    balance_is_verified: bool = True


class AccountUpdate(BaseModel):
    account_name: Optional[str] = Field(None, min_length=1, max_length=120)
    account_type: Optional[AccountType] = None
    institution_name: Optional[str] = Field(None, max_length=120)
    account_mask: Optional[str] = Field(None, max_length=16)
    currency: Optional[str] = Field(None, max_length=10)
    is_active: Optional[bool] = None
    adjust_balance_to: Optional[Decimal] = None
    adjustment_reason: Optional[str] = Field(None, max_length=255)
    balance_is_verified: Optional[bool] = None


class AccountAdjustmentOut(ORMBase):
    id: UUID
    previous_balance: Decimal
    new_balance: Decimal
    reason: Optional[str] = None
    created_at: datetime


class AccountOut(ORMBase):
    id: UUID
    account_name: str
    account_type: str
    institution_name: Optional[str] = None
    account_mask: Optional[str] = None
    currency: str
    opening_balance: Decimal
    current_balance: Decimal
    balance_is_verified: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime
