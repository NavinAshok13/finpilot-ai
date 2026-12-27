from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.decimal_utils import to_money
from app.models.planning import RecurringPayment
from app.models.system import Notification
from app.models.user import UserPreference
from app.models.wealth import Debt


def create_notification_if_new(
    db: Session,
    user_id: UUID,
    notification_type: str,
    title: str,
    message: str,
    severity: str = "info",
    dedup_key: str | None = None,
) -> Notification | None:
    if dedup_key:
        existing = db.scalars(
            select(Notification).where(
                Notification.user_id == user_id,
                Notification.dedup_key == dedup_key,
            )
        ).first()
        if existing:
            return None

    notif = Notification(
        user_id=user_id,
        notification_type=notification_type,
        title=title,
        message=message,
        severity=severity,
        dedup_key=dedup_key,
    )
    db.add(notif)
    db.flush()
    return notif


def get_user_notif_prefs(db: Session, user_id: UUID) -> dict:
    prefs = db.scalars(
        select(UserPreference).where(UserPreference.user_id == user_id)
    ).first()
    if prefs and prefs.notification_preferences:
        return prefs.notification_preferences
    return {
        "budget_alerts": True,
        "upcoming_bills": True,
        "emi_reminders": True,
        "savings_milestones": True,
        "unusual_spending": True,
        "statement_imports": True,
        "review_queue": True,
        "thresholds": [75, 90, 100],
    }


def generate_upcoming_reminders(db: Session, user_id: UUID, today: date | None = None) -> int:
    today = today or date.today()
    horizon = today + timedelta(days=7)
    prefs = get_user_notif_prefs(db, user_id)
    created = 0

    if prefs.get("upcoming_bills", True):
        bills = db.scalars(
            select(RecurringPayment).where(
                RecurringPayment.user_id == user_id,
                RecurringPayment.status == "active",
                RecurringPayment.next_due_date >= today,
                RecurringPayment.next_due_date <= horizon,
            )
        ).all()
        for bill in bills:
            days = (bill.next_due_date - today).days
            n = create_notification_if_new(
                db,
                user_id,
                "upcoming_bill",
                f"Upcoming bill: {bill.merchant}",
                f"₹{to_money(bill.expected_amount):,.2f} due on {bill.next_due_date.isoformat()} ({days} day(s) away).",
                severity="warning" if days <= 2 else "info",
                dedup_key=f"bill:{bill.id}:{bill.next_due_date.isoformat()}",
            )
            if n:
                created += 1

    if prefs.get("emi_reminders", True):
        debts = db.scalars(
            select(Debt).where(
                Debt.user_id == user_id,
                Debt.status == "active",
                Debt.emi_amount > 0,
                Debt.due_date.is_not(None),
                Debt.due_date >= today,
                Debt.due_date <= horizon,
            )
        ).all()
        for debt in debts:
            days = (debt.due_date - today).days
            n = create_notification_if_new(
                db,
                user_id,
                "upcoming_emi",
                f"Upcoming EMI: {debt.debt_name}",
                f"EMI of ₹{to_money(debt.emi_amount):,.2f} is due on {debt.due_date.isoformat()} ({days} day(s) away).",
                severity="warning" if days <= 2 else "info",
                dedup_key=f"emi:{debt.id}:{debt.due_date.isoformat()}",
            )
            if n:
                created += 1

    return created
