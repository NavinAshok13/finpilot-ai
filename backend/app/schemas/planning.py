from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID
from pydantic import BaseModel, Field
from app.schemas.common import ORMBase


class IncomeSourceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    income_type: Literal["salary", "freelance", "business", "interest", "other"] = "salary"
    expected_amount: Decimal = Field(..., gt=0)
    frequency: Literal["monthly", "weekly", "biweekly", "irregular"] = "monthly"
    expected_date: Optional[date] = None
    expected_day: Optional[int] = Field(None, ge=1, le=31)
    target_account_id: Optional[UUID] = None
    notes: Optional[str] = None


class IncomeSourceUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    income_type: Optional[Literal["salary", "freelance", "business", "interest", "other"]] = None
    expected_amount: Optional[Decimal] = Field(None, gt=0)
    frequency: Optional[Literal["monthly", "weekly", "biweekly", "irregular"]] = None
    expected_date: Optional[date] = None
    expected_day: Optional[int] = Field(None, ge=1, le=31)
    target_account_id: Optional[UUID] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class IncomeReceiveRequest(BaseModel):
    account_id: UUID
    amount: Decimal = Field(..., gt=0)
    received_date: date
    notes: Optional[str] = None


class IncomeSourceOut(ORMBase):
    id: UUID
    name: str
    income_type: str
    expected_amount: Decimal
    frequency: str
    expected_date: Optional[date] = None
    expected_day: Optional[int] = None
    target_account_id: Optional[UUID] = None
    notes: Optional[str] = None
    is_active: bool
    created_at: datetime


class BudgetCategoryInput(BaseModel):
    category_id: UUID
    planned_amount: Decimal = Field(..., ge=0)


class BudgetUpsert(BaseModel):
    budget_month: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    total_income: Decimal = Field(..., ge=0)
    rent_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    utilities_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    emi_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    subscriptions_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    transport_allowance: Decimal = Field(default=Decimal("0.00"), ge=0)
    grocery_allowance: Decimal = Field(default=Decimal("0.00"), ge=0)
    savings_target: Decimal = Field(default=Decimal("0.00"), ge=0)
    emergency_reserve_target: Decimal = Field(default=Decimal("0.00"), ge=0)
    investment_allocation: Decimal = Field(default=Decimal("0.00"), ge=0)
    discretionary_budget: Optional[Decimal] = Field(None, ge=0)
    reserve_amount: Optional[Decimal] = Field(None, ge=0)
    category_budgets: list[BudgetCategoryInput] = Field(default_factory=list)


class BudgetCategoryOut(ORMBase):
    id: UUID
    category_id: UUID
    category_name: Optional[str] = None
    planned_amount: Decimal
    spent_amount: Decimal


class BudgetOut(ORMBase):
    id: UUID
    budget_month: str
    total_income: Decimal
    rent_amount: Decimal
    utilities_amount: Decimal
    emi_amount: Decimal
    subscriptions_amount: Decimal
    transport_allowance: Decimal
    grocery_allowance: Decimal
    total_fixed_commitments: Decimal
    discretionary_budget: Decimal
    savings_target: Decimal
    emergency_reserve_target: Decimal
    investment_allocation: Decimal
    reserve_amount: Decimal
    daily_allowance: Decimal
    warnings: list[str] = Field(default_factory=list)
    categories: list[BudgetCategoryOut] = Field(default_factory=list)
    updated_at: datetime


class RecurringPaymentCreate(BaseModel):
    account_id: Optional[UUID] = None
    category_id: Optional[UUID] = None
    merchant: str = Field(..., min_length=1, max_length=150)
    expected_amount: Decimal = Field(..., gt=0)
    frequency: Literal["weekly", "monthly", "quarterly", "yearly"] = "monthly"
    next_due_date: date
    notes: Optional[str] = None


class RecurringPaymentUpdate(BaseModel):
    account_id: Optional[UUID] = None
    category_id: Optional[UUID] = None
    merchant: Optional[str] = Field(None, min_length=1, max_length=150)
    expected_amount: Optional[Decimal] = Field(None, gt=0)
    frequency: Optional[Literal["weekly", "monthly", "quarterly", "yearly"]] = None
    next_due_date: Optional[date] = None
    last_paid_date: Optional[date] = None
    status: Optional[Literal["suggested", "active", "paused", "rejected"]] = None
    confirmed_by_user: Optional[bool] = None
    notes: Optional[str] = None


class RecurringPaymentOut(ORMBase):
    id: UUID
    account_id: Optional[UUID] = None
    category_id: Optional[UUID] = None
    category_name: Optional[str] = None
    merchant: str
    expected_amount: Decimal
    frequency: str
    next_due_date: date
    last_paid_date: Optional[date] = None
    status: str
    confirmed_by_user: bool
    notes: Optional[str] = None
    days_until_due: Optional[int] = None
    possibly_unused: bool = False
