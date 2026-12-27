"""Bank transaction SMS parser (Python reference implementation).

Strict privacy & safety rules:
- Explicitly rejects OTP, verification codes, login alerts, and promotional messages.
- Extracts only minimum structured financial fields; does NOT store raw SMS text.
- Supports configurable bank/UPI SMS patterns; unknown formats are flagged for review.
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Optional
from app.core.decimal_utils import to_money

OTP_AND_NOISE_PATTERNS = re.compile(
    r"\b(otp|one[\s\-]?time[\s\-]?password|verification code|verify|login code|2fa|auth code|"
    r"do not share|never share|pin reset|mpin|pre[\s\-]?approved|offer|discount|win|cashback up to|"
    r"apply now|loan approved|kyc)\b",
    re.IGNORECASE,
)

FINANCIAL_KEYWORD_PATTERN = re.compile(
    r"\b(debited|credited|spent|withdrawn|atm|upi|imps|neft|rtgs|pos|card|a/c|acct|account|"
    r"rs\.?|inr|₹|txn|transaction|paid|received|reversed|refund)\b",
    re.IGNORECASE,
)

AMOUNT_PATTERN = re.compile(
    r"(?:rs\.?|inr|₹)\s*([\d,]+(?:\.\d{1,2})?)",
    re.IGNORECASE,
)

ACCOUNT_MASK_PATTERN = re.compile(
    r"(?:a/c|acct|account|card)\s*(?:no\.?|ending\s*(?:with|in)?|xx+|\*+)?\s*[*xX]*(\d{4})",
    re.IGNORECASE,
)

REF_PATTERN = re.compile(
    r"(?:ref(?:\s*no\.?)?|utr|upi\s*ref)[:\s#\-]*([A-Za-z0-9]{6,22})",
    re.IGNORECASE,
)

MERCHANT_PATTERN = re.compile(
    r"(?:\bat\b|\bto\b|\binfo[:\s]+|\bvia\b|\bvpa\s+)([A-Za-z0-9][A-Za-z0-9\s.&@_\-]{1,40}?)(?:\s+(?:on|ref|utr|avl|bal|using|via|not|\.|$))",
    re.IGNORECASE,
)


@dataclass
class ParsedSmsResult:
    eligible: bool
    amount: Optional[Decimal] = None
    transaction_type: Optional[str] = None
    payment_method: Optional[str] = None
    merchant: Optional[str] = None
    account_mask: Optional[str] = None
    transaction_reference: Optional[str] = None
    transaction_date: Optional[date] = None
    needs_review: bool = False
    reason: Optional[str] = None


def parse_bank_sms(message: str, sender: str = "", default_date: Optional[date] = None) -> ParsedSmsResult:
    text = (message or "").strip()
    if not text:
        return ParsedSmsResult(eligible=False, reason="Empty message")

    # Never collect OTPs or authentication codes
    if OTP_AND_NOISE_PATTERNS.search(text):
        return ParsedSmsResult(eligible=False, reason="Ignored: OTP, auth code, or promotional SMS")

    if not FINANCIAL_KEYWORD_PATTERN.search(text):
        return ParsedSmsResult(eligible=False, reason="Ignored: Not a financial transaction message")

    amt_match = AMOUNT_PATTERN.search(text)
    if not amt_match:
        return ParsedSmsResult(
            eligible=True,
            needs_review=True,
            reason="Financial keyword found but amount could not be extracted",
        )

    try:
        amount = to_money(amt_match.group(1))
    except ValueError:
        return ParsedSmsResult(eligible=True, needs_review=True, reason="Invalid amount format")

    low = text.lower()
    if any(k in low for k in ("reversed", "reversal", "refunded", "refund")):
        tx_type = "refund"
    elif any(k in low for k in ("atm", "cash withdrawal", "withdrawn from atm", "wdl")):
        tx_type = "cash_withdrawal"
    elif any(k in low for k in ("debited", "spent", "paid", "purchase", "sent", "charged")):
        tx_type = "expense"
    elif any(k in low for k in ("credited", "received", "deposited")):
        tx_type = "income"
    else:
        return ParsedSmsResult(
            eligible=True,
            amount=amount,
            needs_review=True,
            reason="Unknown transaction direction (debit/credit unclear)",
        )

    if "upi" in low:
        pay_method = "upi"
    elif "credit card" in low:
        pay_method = "credit_card"
    elif "debit card" in low or "atm" in low or "pos" in low:
        pay_method = "debit_card"
    elif any(k in low for k in ("neft", "imps", "rtgs")):
        pay_method = "bank_transfer"
    else:
        pay_method = "other"

    acct_match = ACCOUNT_MASK_PATTERN.search(text)
    ref_match = REF_PATTERN.search(text)
    merch_match = MERCHANT_PATTERN.search(text)

    merchant = merch_match.group(1).strip(" .,-") if merch_match else None
    if not merchant and sender:
        merchant = sender[:80]

    return ParsedSmsResult(
        eligible=True,
        amount=amount,
        transaction_type=tx_type,
        payment_method=pay_method,
        merchant=merchant,
        account_mask=acct_match.group(1) if acct_match else None,
        transaction_reference=ref_match.group(1) if ref_match else None,
        transaction_date=default_date or date.today(),
        needs_review=merchant is None,
        reason="Merchant unclear; queued for review" if merchant is None else None,
    )
