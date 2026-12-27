from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.services.dashboard_service import (
    get_category_breakdown,
    get_dashboard_summary,
    get_spending_trends,
    get_upcoming_payments,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary")
def dashboard_summary(
    period: str = Query("this_month", pattern="^(today|this_week|this_month|prev_month|custom)$"),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_dashboard_summary(db, user.id, period, start_date, end_date)


@router.get("/spending-trends")
def dashboard_trends(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_spending_trends(db, user.id)


@router.get("/category-breakdown")
def dashboard_categories(
    period: str = Query("this_month", pattern="^(today|this_week|this_month|prev_month|custom)$"),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_category_breakdown(db, user.id, period, start_date, end_date)


@router.get("/upcoming-payments")
def dashboard_upcoming(
    days: int = Query(30, ge=1, le=180),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_upcoming_payments(db, user.id, days)
