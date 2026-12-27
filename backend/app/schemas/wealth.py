from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID
from pydantic import BaseModel, Field
from app.schemas.common import ORMBase


class SavingsGoalCreate(BaseModel):
    goal_name: str = Field(..., min_length=1, max_length=120)
    target_amount: Decimal = Field(..., gt=0)
    current_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    target_date: Optional[date] = None
    priority: Literal["low", "medium", "high"] = "medium"
    notes: Optional[str] = None


class SavingsGoalUpdate(BaseModel):
    goal_name: Optional[str] = Field(None, min_length=1, max_length=120)
    target_amount: Optional[Decimal] = Field(None, gt=0)
    target_date: Optional[date] = None
    priority: Optional[Literal["low", "medium", "high"]] = None
    status: Optional[Literal["active", "completed", "paused"]] = None
    notes: Optional[str] = None


class SavingsContributionCreate(BaseModel):
    entry_type: Literal["contribution", "withdrawal"] = "contribution"
    amount: Decimal = Field(..., gt=0)
    contribution_date: date
    source_account_id: Optional[UUID] = None
    record_transaction: bool = False
    notes: Optional[str] = None


class SavingsContributionOut(ORMBase):
    id: UUID
    goal_id: UUID
    entry_type: str
    amount: Decimal
    contribution_date: date
    source_account_id: Optional[UUID] = None
    notes: Optional[str] = None
    created_at: datetime


class SavingsGoalOut(ORMBase):
    id: UUID
    goal_name: str
    target_amount: Decimal
    current_amount: Decimal
    target_date: Optional[date] = None
    priority: str
    status: str
    notes: Optional[str] = None
    progress_percent: float = 0.0
    remaining_amount: Decimal = Decimal("0.00")
    required_monthly_contribution: Optional[Decimal] = None
    completed_at: Optional[datetime] = None
    contributions: list[SavingsContributionOut] = Field(default_factory=list)
    created_at: datetime


class DebtCreate(BaseModel):
    debt_name: str = Field(..., min_length=1, max_length=120)
    debt_type: Literal["personal_loan", "education_loan", "vehicle_loan", "credit_card", "other"] = "personal_loan"
    principal_amount: Decimal = Field(..., gt=0)
    outstanding_balance: Optional[Decimal] = Field(None, ge=0)
    interest_rate: Optional[Decimal] = Field(None, ge=0, le=100)
    emi_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    due_day: Optional[int] = Field(None, ge=1, le=31)
    due_date: Optional[date] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    payment_frequency: Literal["monthly", "biweekly", "weekly", "irregular"] = "monthly"
    notes: Optional[str] = None


class DebtUpdate(BaseModel):
    debt_name: Optional[str] = Field(None, min_length=1, max_length=120)
    debt_type: Optional[Literal["personal_loan", "education_loan", "vehicle_loan", "credit_card", "other"]] = None
    outstanding_balance: Optional[Decimal] = Field(None, ge=0)
    interest_rate: Optional[Decimal] = Field(None, ge=0, le=100)
    emi_amount: Optional[Decimal] = Field(None, ge=0)
    due_day: Optional[int] = Field(None, ge=1, le=31)
    due_date: Optional[date] = None
    end_date: Optional[date] = None
    status: Optional[Literal["active", "paid_off", "closed"]] = None
    notes: Optional[str] = None


class DebtPaymentCreate(BaseModel):
    amount: Decimal = Field(..., gt=0)
    principal_portion: Optional[Decimal] = Field(None, ge=0)
    interest_portion: Optional[Decimal] = Field(None, ge=0)
    payment_date: date
    account_id: Optional[UUID] = None
    record_transaction: bool = False
    notes: Optional[str] = None


class DebtPaymentOut(ORMBase):
    id: UUID
    debt_id: UUID
    amount: Decimal
    principal_portion: Optional[Decimal] = None
    interest_portion: Optional[Decimal] = None
    is_split_known: bool
    payment_date: date
    notes: Optional[str] = None
    created_at: datetime


class DebtOut(ORMBase):
    id: UUID
    debt_name: str
    debt_type: str
    principal_amount: Decimal
    outstanding_balance: Decimal
    interest_rate: Optional[Decimal] = None
    emi_amount: Decimal
    due_day: Optional[int] = None
    due_date: Optional[date] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    payment_frequency: str
    status: str
    notes: Optional[str] = None
    estimated_months_remaining: Optional[int] = None
    is_estimate_approximate: bool = False
    payments: list[DebtPaymentOut] = Field(default_factory=list)
    created_at: datetime


class InvestmentCreate(BaseModel):
    investment_name: str = Field(..., min_length=1, max_length=150)
    investment_type: Literal["stock", "mutual_fund", "fixed_deposit", "gold", "other"] = "mutual_fund"
    symbol: Optional[str] = Field(None, max_length=30)
    quantity: Decimal = Field(..., gt=0)
    purchase_price: Decimal = Field(..., ge=0)
    purchase_date: date
    current_valuation: Optional[Decimal] = Field(None, ge=0)
    notes: Optional[str] = None


class InvestmentUpdate(BaseModel):
    investment_name: Optional[str] = Field(None, min_length=1, max_length=150)
    investment_type: Optional[Literal["stock", "mutual_fund", "fixed_deposit", "gold", "other"]] = None
    symbol: Optional[str] = Field(None, max_length=30)
    quantity: Optional[Decimal] = Field(None, gt=0)
    purchase_price: Optional[Decimal] = Field(None, ge=0)
    purchase_date: Optional[date] = None
    current_valuation: Optional[Decimal] = Field(None, ge=0)
    notes: Optional[str] = None


class InvestmentOut(ORMBase):
    id: UUID
    investment_name: str
    investment_type: str
    symbol: Optional[str] = None
    quantity: Decimal
    purchase_price: Decimal
    purchase_date: date
    invested_amount: Decimal = Decimal("0.00")
    current_valuation: Decimal
    unrealised_gain_loss: Decimal = Decimal("0.00")
    gain_loss_percent: float = 0.0
    last_valuation_update: datetime
    notes: Optional[str] = None
    created_at: datetime
