from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.transaction import TransactionCategory

SYSTEM_CATEGORIES: list[tuple[str, str]] = [
    # Income
    ("Salary", "income"),
    ("Freelance income", "income"),
    ("Business income", "income"),
    ("Interest", "income"),
    ("Refund", "income"),
    ("Other income", "income"),
    # Expenses
    ("Food and groceries", "expense"),
    ("Restaurants", "expense"),
    ("Transportation", "expense"),
    ("Fuel", "expense"),
    ("Rent", "expense"),
    ("Utilities", "expense"),
    ("Shopping", "expense"),
    ("Healthcare", "expense"),
    ("Entertainment", "expense"),
    ("Education", "expense"),
    ("Subscriptions", "expense"),
    ("EMI and loan payments", "expense"),
    ("Travel", "expense"),
    ("Personal care", "expense"),
    ("Household", "expense"),
    ("Other", "expense"),
    # Financial activities
    ("Transfers", "financial_activity"),
    ("Cash withdrawals", "financial_activity"),
    ("Cash deposits", "financial_activity"),
    ("Savings contributions", "financial_activity"),
    ("Investment contributions", "financial_activity"),
    ("Debt repayments", "financial_activity"),
]


def ensure_system_categories(db: Session) -> dict[str, TransactionCategory]:
    existing = db.scalars(
        select(TransactionCategory).where(TransactionCategory.user_id.is_(None))
    ).all()
    by_key = {(c.category_name.lower(), c.category_type): c for c in existing}
    created = False
    for name, ctype in SYSTEM_CATEGORIES:
        if (name.lower(), ctype) not in by_key:
            cat = TransactionCategory(
                user_id=None,
                category_name=name,
                category_type=ctype,
                is_active=True,
            )
            db.add(cat)
            by_key[(name.lower(), ctype)] = cat
            created = True
    if created:
        db.flush()
    return {c.category_name.lower(): c for c in by_key.values()}


def get_category_by_name(db: Session, name: str, user_id=None) -> TransactionCategory | None:
    stmt = select(TransactionCategory).where(
        TransactionCategory.category_name.ilike(name),
        TransactionCategory.is_active.is_(True),
    )
    if user_id is not None:
        stmt = stmt.where(
            (TransactionCategory.user_id.is_(None)) | (TransactionCategory.user_id == user_id)
        )
    else:
        stmt = stmt.where(TransactionCategory.user_id.is_(None))
    return db.scalars(stmt).first()
