import calendar
from datetime import date, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.services.dashboard_service import get_category_breakdown
from app.services.reports_service import build_report, export_transactions_csv

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("/monthly")
def monthly_report(
    month: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today = date.today()
    if month:
        y, m = map(int, month.split("-"))
    else:
        y, m = today.year, today.month
    start_date = date(y, m, 1)
    end_date = date(y, m, calendar.monthrange(y, m)[1])
    return build_report(db, user.id, start_date, end_date, report_type="monthly")


@router.get("/weekly")
def weekly_report(
    end_date: Optional[date] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    end = end_date or date.today()
    start = end - timedelta(days=6)
    return build_report(db, user.id, start, end, report_type="weekly")


@router.get("/yearly")
def yearly_report(
    year: Optional[int] = Query(None, ge=2000, le=2100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    yr = year or date.today().year
    return build_report(db, user.id, date(yr, 1, 1), date(yr, 12, 31), report_type="yearly")


@router.get("/categories")
def category_report(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    period = "custom" if (start_date and end_date) else "this_month"
    return get_category_breakdown(db, user.id, period, start_date, end_date)


@router.get("/export")
def export_csv(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    csv_data = export_transactions_csv(db, user.id, start_date, end_date)
    return StreamingResponse(
        iter([csv_data]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="finpilot_transactions.csv"'},
    )
