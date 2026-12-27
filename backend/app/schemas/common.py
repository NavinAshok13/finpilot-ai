from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    message: str


class AuditLogOut(ORMBase):
    id: UUID
    action: str
    entity_type: str
    entity_id: Optional[str] = None
    created_at: datetime


class NotificationOut(ORMBase):
    id: UUID
    notification_type: str
    title: str
    message: str
    severity: str
    is_read: bool
    created_at: datetime
