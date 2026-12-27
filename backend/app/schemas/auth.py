from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, field_validator
from app.schemas.common import ORMBase


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    preferred_currency: str = Field(default="INR", max_length=10)
    timezone: str = Field(default="Asia/Kolkata", max_length=64)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: EmailStr) -> str:
        return str(v).strip().lower()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: EmailStr) -> str:
        return str(v).strip().lower()


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: Optional[str] = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    message: str
    dev_reset_token: Optional[str] = None


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(..., min_length=8, max_length=128)


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    preferred_currency: Optional[str] = Field(None, max_length=10)
    timezone: Optional[str] = Field(None, max_length=64)
    financial_month_start: Optional[int] = Field(None, ge=1, le=28)
    monthly_income_estimate: Optional[Decimal] = Field(None, ge=0)
    income_frequency: Optional[str] = Field(None, max_length=30)
    salary_payment_day: Optional[int] = Field(None, ge=1, le=31)
    preferred_tracking_method: Optional[str] = Field(None, max_length=40)
    onboarding_completed: Optional[bool] = None


class UserPreferencesUpdate(BaseModel):
    sms_tracking_enabled: Optional[bool] = None
    notification_preferences: Optional[dict[str, Any]] = None
    daily_budget_settings: Optional[dict[str, Any]] = None
    privacy_preferences: Optional[dict[str, Any]] = None


class UserPreferencesOut(ORMBase):
    sms_tracking_enabled: bool
    notification_preferences: dict[str, Any]
    daily_budget_settings: dict[str, Any]
    privacy_preferences: dict[str, Any]


class UserOut(ORMBase):
    id: UUID
    full_name: str
    email: str
    preferred_currency: str
    timezone: str
    financial_month_start: int
    monthly_income_estimate: Decimal
    income_frequency: str
    salary_payment_day: Optional[int] = None
    preferred_tracking_method: str
    onboarding_completed: bool
    created_at: datetime
    preferences: Optional[UserPreferencesOut] = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut


class MobileDeviceRegisterRequest(BaseModel):
    device_name: str = Field(..., min_length=1, max_length=120)
    device_identifier: str = Field(..., min_length=4, max_length=128)
    platform: str = Field(default="android", max_length=30)
    sms_permission_granted: bool = False


class MobileDeviceRevokeRequest(BaseModel):
    device_id: Optional[UUID] = None
    device_identifier: Optional[str] = None


class MobileDeviceOut(ORMBase):
    id: UUID
    device_name: str
    device_identifier: str
    platform: str
    sms_permission_granted: bool
    is_active: bool
    last_sync_at: Optional[datetime] = None
    last_error: Optional[str] = None
    created_at: datetime
    revoked_at: Optional[datetime] = None
