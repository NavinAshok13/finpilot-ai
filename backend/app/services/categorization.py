"""Layered transaction categorization engine:
1. User-defined and learned rules (highest priority)
2. Deterministic merchant & keyword rules
3. Safe transaction-type fallback
"""

import re
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.transaction import CategorizationRule, TransactionCategory
from app.services.seed import ensure_system_categories

KEYWORD_RULES: list[tuple[list[str], str]] = [
    # Income
    (["salary", "payroll", "wages", "stipend"], "Salary"),
    (["freelance", "consulting", "upwork", "fiverr", "invoice payment"], "Freelance income"),
    (["dividend", "interest credit", "int.pd", "savings interest"], "Interest"),
    (["refund", "reversal", "cashback"], "Refund"),
    # Food & Groceries
    (["bigbasket", "blinkit", "zepto", "instamart", "dmart", "supermarket", "grocery", "groceries", "kirana", "reliance fresh", "more retail", "vegetable", "milk", "dairy", "fruits"], "Food and groceries"),
    # Restaurants
    (["swiggy", "zomato", "mcdonald", "kfc", "domino", "pizza", "starbucks", "cafe", "coffee", "restaurant", "biryani", "bakery", "burger", "dining", "chai"], "Restaurants"),
    # Transportation
    (["uber", "ola", "rapido", "metro", "irctc", "railway", "train", "bus", "auto", "cab", "toll", "fastag", "parking", "redbus"], "Transportation"),
    # Fuel
    (["petrol", "diesel", "fuel", "hpcl", "bpcl", "iocl", "indian oil", "bharat petroleum", "shell", "cng"], "Fuel"),
    # Rent
    (["rent", "landlord", "nobroker", "house rent", "pg rent", "hostel fee"], "Rent"),
    # Utilities
    (["electricity", "bescom", "tata power", "adani electricity", "water bill", "gas bill", "indane", "bharat gas", "hp gas", "broadband", "jiofiber", "airtel fiber", "act fibernet", "mobile recharge", "jio", "airtel", "vi prepaid", "postpaid", "wifi", "internet"], "Utilities"),
    # Subscriptions
    (["netflix", "spotify", "amazon prime", "hotstar", "disney", "youtube premium", "apple.com", "icloud", "google one", "chatgpt", "openai", "notion", "github", "adobe", "gym", "cult.fit", "membership", "subscription"], "Subscriptions"),
    # Shopping
    (["amazon", "flipkart", "myntra", "ajio", "meesho", "nykaa", "croma", "reliance digital", "decathlon", "ikea", "zara", "h&m", "mall", "shopping", "apparel", "electronics"], "Shopping"),
    # Healthcare
    (["apollo", "medplus", "1mg", "pharmeasy", "pharmacy", "hospital", "clinic", "doctor", "diagnostic", "lab", "medical", "health", "insurance premium", "lic"], "Healthcare"),
    # Entertainment
    (["bookmyshow", "pvr", "inox", "movie", "cinema", "concert", "gaming", "steam", "playstation", "xbox"], "Entertainment"),
    # Education
    (["udemy", "coursera", "school", "college", "tuition", "university", "exam fee", "books", "stationery", "course"], "Education"),
    # EMI and loan payments
    (["emi", "loan", "bajaj finserv", "hdfc loan", "icici loan", "mortgage", "repayment", "credit card bill"], "EMI and loan payments"),
    # Travel
    (["indigo", "air india", "vistara", "makemytrip", "goibibo", "cleartrip", "hotel", "airbnb", "booking.com", "flight", "resort"], "Travel"),
    # Personal care
    (["salon", "spa", "barber", "haircut", "urban company", "cosmetic", "grooming"], "Personal care"),
    # Household
    (["maid", "cook", "cleaning", "laundry", "furniture", "repair", "plumber", "electrician", "hardware"], "Household"),
]

TYPE_DEFAULT_CATEGORY: dict[str, str] = {
    "income": "Other income",
    "expense": "Other",
    "refund": "Refund",
    "transfer": "Transfers",
    "cash_withdrawal": "Cash withdrawals",
    "cash_deposit": "Cash deposits",
    "savings_contribution": "Savings contributions",
    "investment_contribution": "Investment contributions",
    "debt_repayment": "Debt repayments",
}


def categorize_transaction(
    db: Session,
    user_id: UUID,
    description: str,
    merchant: str | None = None,
    transaction_type: str = "expense",
) -> TransactionCategory | None:
    """Resolve the best matching category using layered rules."""
    system_map = ensure_system_categories(db)
    haystack = f"{merchant or ''} {description or ''}".strip().lower()

    # Layer 1: Financial activity types map directly unless user overrides
    if transaction_type in (
        "transfer",
        "cash_withdrawal",
        "cash_deposit",
        "savings_contribution",
        "investment_contribution",
        "debt_repayment",
    ):
        return system_map.get(TYPE_DEFAULT_CATEGORY[transaction_type].lower())

    # Layer 2: User-defined and learned rules
    if haystack:
        rules = db.scalars(
            select(CategorizationRule)
            .where(CategorizationRule.user_id == user_id)
            .order_by(CategorizationRule.priority.asc(), CategorizationRule.hit_count.desc())
        ).all()
        for rule in rules:
            if rule.keyword.lower() in haystack:
                cat = db.get(TransactionCategory, rule.category_id)
                if cat and cat.is_active:
                    rule.hit_count += 1
                    return cat

    # Layer 3: Built-in keyword rules
    if haystack:
        for keywords, category_name in KEYWORD_RULES:
            for kw in keywords:
                if kw in haystack:
                    cat = system_map.get(category_name.lower())
                    if cat:
                        if transaction_type == "income" and cat.category_type != "income":
                            continue
                        if transaction_type == "expense" and cat.category_type != "expense":
                            continue
                        return cat

    # Layer 4: Safe default by transaction type
    default_name = TYPE_DEFAULT_CATEGORY.get(transaction_type, "Other")
    return system_map.get(default_name.lower())


def learn_rule_from_correction(
    db: Session,
    user_id: UUID,
    merchant: str | None,
    description: str,
    category_id: UUID,
) -> CategorizationRule | None:
    """Create or update a learned categorization rule from a user correction."""
    raw_token = (merchant or description or "").strip().lower()
    # Clean UPI/numeric noise to isolate a meaningful keyword
    cleaned = re.sub(r"\b(upi|pos|imps|neft|rtgs|txn|ref|no|\d{4,})\b", " ", raw_token)
    cleaned = re.sub(r"[^a-z0-9\s]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) < 3:
        return None
    keyword = cleaned[:60]

    existing = db.scalars(
        select(CategorizationRule).where(
            CategorizationRule.user_id == user_id,
            CategorizationRule.keyword == keyword,
        )
    ).first()
    if existing:
        existing.category_id = category_id
        existing.hit_count += 1
        return existing

    rule = CategorizationRule(
        user_id=user_id,
        keyword=keyword,
        category_id=category_id,
        priority=50,
        source="learned",
        hit_count=1,
    )
    db.add(rule)
    db.flush()
    return rule
