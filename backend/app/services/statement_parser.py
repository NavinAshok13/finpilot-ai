"""Bank statement parser for CSV (primary) and text-based PDF (secondary).

Security & privacy:
- Parses uploaded bytes in memory; temporary files are not retained.
- Supports configurable column mapping for CSVs.
- Safely handles missing descriptions, varied Indian/ISO date formats,
  debit/credit columns, signed amounts, and currency symbols.
- For PDFs, uses text extraction via pypdf. If insufficient text is extracted
  (e.g. scanned/image-based PDF), returns a clear error instead of guessing.
"""

import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from dateutil import parser as date_parser
from pypdf import PdfReader
from app.core.decimal_utils import to_money, ZERO

DATE_CANDIDATES = ["date", "txn date", "transaction date", "value date", "posting date", "trans date"]
DESC_CANDIDATES = ["description", "narration", "particulars", "remarks", "details", "transaction details", "merchant"]
DEBIT_CANDIDATES = ["debit", "withdrawal", "withdrawal amt", "dr", "debit amount", "amount debited", "spent"]
CREDIT_CANDIDATES = ["credit", "deposit", "deposit amt", "cr", "credit amount", "amount credited", "received"]
AMOUNT_CANDIDATES = ["amount", "txn amount", "transaction amount", "value"]
TYPE_CANDIDATES = ["type", "dr/cr", "cr/dr", "transaction type", "txn type"]
REF_CANDIDATES = ["ref", "reference", "utr", "chq./ref.no.", "ref no", "reference no", "transaction id", "txn id", "cheque no"]
BALANCE_CANDIDATES = ["balance", "closing balance", "running balance", "available balance"]


def _clean_header(h: str) -> str:
    return re.sub(r"\s+", " ", (h or "").strip().lower())


def detect_column_mapping(headers: list[str]) -> dict[str, Optional[str]]:
    cleaned = {_clean_header(h): h for h in headers}

    def match(candidates: list[str]) -> Optional[str]:
        for cand in candidates:
            if cand in cleaned:
                return cleaned[cand]
        for cand in candidates:
            for ch, orig in cleaned.items():
                if cand in ch:
                    return orig
        return None

    return {
        "date": match(DATE_CANDIDATES),
        "description": match(DESC_CANDIDATES),
        "debit": match(DEBIT_CANDIDATES),
        "credit": match(CREDIT_CANDIDATES),
        "amount": match(AMOUNT_CANDIDATES),
        "type": match(TYPE_CANDIDATES),
        "reference": match(REF_CANDIDATES),
        "balance": match(BALANCE_CANDIDATES),
    }


def parse_date_flexible(raw: str | None) -> Optional[date]:
    if not raw:
        return None
    s = str(raw).strip()
    if not s:
        return None
    # ISO format first
    for fmt in (
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%d-%m-%y",
        "%d/%m/%y",
        "%d %b %Y",
        "%d %b %y",
        "%d-%b-%Y",
        "%d-%b-%y",
        "%d %B %Y",
        "%Y/%m/%d",
    ):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    try:
        return date_parser.parse(s, dayfirst=True).date()
    except (ValueError, OverflowError):
        return None


def parse_amount_flexible(raw: str | None) -> Optional[Decimal]:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s in ("-", "--", "N/A", "na", "nil", "NIL"):
        return None
    s = s.replace("₹", "").replace("Rs.", "").replace("Rs", "").replace("INR", "").replace("$", "").replace(",", "").strip()
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1].strip()
    if s.upper().endswith("DR"):
        s = s[:-2].strip()
        negative = True
    elif s.upper().endswith("CR"):
        s = s[:-2].strip()
    try:
        val = to_money(s)
        return -val if negative and val > ZERO else val
    except ValueError:
        return None


def infer_transaction_type(description: str, is_credit: bool) -> tuple[str, str]:
    desc_l = (description or "").lower()
    if any(k in desc_l for k in ("atm", "cash wdl", "cash withdrawal", "atm wdl", "atw")):
        return "cash_withdrawal", "debit_card"
    if any(k in desc_l for k in ("cash dep", "cash deposit", "cdm")):
        return "cash_deposit", "cash"
    if any(k in desc_l for k in ("self transfer", "own account", "internal transfer")):
        return "transfer", "bank_transfer"
    if is_credit:
        if "refund" in desc_l or "reversal" in desc_l or "cashback" in desc_l:
            return "refund", "bank_transfer"
        return "income", "bank_transfer"
    if "upi" in desc_l:
        return "expense", "upi"
    if "pos" in desc_l or "card" in desc_l:
        return "expense", "debit_card"
    if any(k in desc_l for k in ("neft", "imps", "rtgs", "netbanking")):
        return "expense", "bank_transfer"
    return "expense", "other"


def extract_merchant_name(description: str) -> Optional[str]:
    desc = (description or "").strip()
    if not desc:
        return None
    # Handle common Indian UPI narration: UPI/123456789/Swiggy/swiggy@axis
    parts = [p.strip() for p in re.split(r"[/|]", desc) if p.strip()]
    if parts and parts[0].upper() in ("UPI", "IMPS", "NEFT", "POS", "ATM"):
        for part in parts[1:]:
            if not re.fullmatch(r"[\d\-]+", part) and "@" not in part and len(part) >= 2:
                return part[:100]
    cleaned = re.sub(r"\s+", " ", desc)
    return cleaned[:100]


def parse_csv_statement(
    content_bytes: bytes,
    column_mapping: Optional[dict[str, Optional[str]]] = None,
) -> tuple[list[str], dict[str, Optional[str]], list[dict]]:
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = content_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("Unable to decode CSV file encoding. Please save as UTF-8 CSV.")

    sample = text[:4096]
    delimiter = ","
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","

    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if not reader.fieldnames:
        raise ValueError("CSV file has no header row.")

    headers = [h.strip() for h in reader.fieldnames if h is not None]
    detected = detect_column_mapping(headers)
    mapping = dict(detected)
    if column_mapping:
        for k, v in column_mapping.items():
            if v in headers:
                mapping[k] = v

    rows: list[dict] = []
    for idx, raw_row in enumerate(reader, start=1):
        # Skip completely empty lines
        norm_row = {(k.strip() if k else ""): (v.strip() if isinstance(v, str) else "") for k, v in raw_row.items()}
        if not any(norm_row.values()):
            continue

        errors: list[str] = []
        raw_date = norm_row.get(mapping.get("date") or "", "") if mapping.get("date") else ""
        parsed_date = parse_date_flexible(raw_date)
        if not parsed_date:
            errors.append(f"Invalid or missing date: '{raw_date}'")

        desc = norm_row.get(mapping.get("description") or "", "") if mapping.get("description") else ""
        if not desc:
            errors.append("Missing transaction description")
            desc = "(Missing description)"

        amount: Optional[Decimal] = None
        is_credit = False

        debit_col = mapping.get("debit")
        credit_col = mapping.get("credit")
        amount_col = mapping.get("amount")
        type_col = mapping.get("type")

        debit_val = parse_amount_flexible(norm_row.get(debit_col, "")) if debit_col else None
        credit_val = parse_amount_flexible(norm_row.get(credit_col, "")) if credit_col else None
        amt_val = parse_amount_flexible(norm_row.get(amount_col, "")) if amount_col else None

        if debit_val is not None and abs(debit_val) > ZERO:
            amount = abs(debit_val)
            is_credit = False
        elif credit_val is not None and abs(credit_val) > ZERO:
            amount = abs(credit_val)
            is_credit = True
        elif amt_val is not None and abs(amt_val) > ZERO:
            type_raw = norm_row.get(type_col, "").lower() if type_col else ""
            if type_raw in ("cr", "credit", "deposit", "income"):
                is_credit = True
                amount = abs(amt_val)
            elif type_raw in ("dr", "debit", "withdrawal", "expense"):
                is_credit = False
                amount = abs(amt_val)
            elif amt_val > ZERO and type_col is None and (debit_col or credit_col):
                amount = amt_val
                is_credit = False
            elif amt_val < ZERO:
                amount = abs(amt_val)
                is_credit = False
            else:
                amount = abs(amt_val)
                is_credit = False
        else:
            errors.append("Invalid or missing debit/credit amount")

        ref = norm_row.get(mapping.get("reference") or "", "") if mapping.get("reference") else ""
        balance_val = parse_amount_flexible(norm_row.get(mapping.get("balance") or "", "")) if mapping.get("balance") else None

        tx_type, pay_method = infer_transaction_type(desc, is_credit)
        merchant = extract_merchant_name(desc)

        rows.append(
            {
                "row_index": idx,
                "transaction_date": parsed_date.isoformat() if parsed_date else None,
                "description": desc[:255],
                "merchant": merchant,
                "amount": amount,
                "transaction_type": tx_type,
                "payment_method": pay_method,
                "transaction_reference": ref[:120] if ref else None,
                "balance_after": balance_val,
                "is_valid": len(errors) == 0,
                "errors": errors,
            }
        )

    return headers, mapping, rows


PDF_LINE_PATTERN = re.compile(
    r"^\s*(\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{4}[-/]\d{2}[-/]\d{2}|\d{1,2}\s+[A-Za-z]{3}\s+\d{2,4})\s+(.+?)\s+([+-]?(?:₹|Rs\.?|INR)?\s*[\d,]+\.\d{2})\s*(CR|DR|Credit|Debit)?(?:\s+([+-]?[\d,]+\.\d{2}))?\s*$",
    re.IGNORECASE,
)


def parse_pdf_statement(content_bytes: bytes) -> tuple[list[dict], Optional[str]]:
    """Extract transactions from text-based PDF statements.

    Returns (rows, warning_message). Raises ValueError when PDF is scanned or unreadable.
    """
    try:
        reader = PdfReader(io.BytesIO(content_bytes))
    except Exception as exc:
        raise ValueError(f"Unable to read PDF file: {exc}") from exc

    full_text_parts: list[str] = []
    for page in reader.pages:
        try:
            page_text = page.extract_text() or ""
            if page_text.strip():
                full_text_parts.append(page_text)
        except Exception:
            continue

    combined = "\n".join(full_text_parts).strip()
    if len(combined) < 30:
        raise ValueError(
            "This PDF appears to be scanned or image-based with no selectable text. "
            "Please export your bank statement as CSV (or a text-based PDF) to import reliably."
        )

    rows: list[dict] = []
    idx = 0
    for line in combined.splitlines():
        line_clean = re.sub(r"\s+", " ", line).strip()
        if not line_clean:
            continue
        m = PDF_LINE_PATTERN.match(line_clean)
        if not m:
            continue
        raw_date, desc, raw_amt, dr_cr, raw_bal = m.groups()
        parsed_date = parse_date_flexible(raw_date)
        amt = parse_amount_flexible(raw_amt)
        bal = parse_amount_flexible(raw_bal) if raw_bal else None
        if not parsed_date or amt is None or amt == ZERO:
            continue
        idx += 1
        marker = (dr_cr or "").upper()
        if marker in ("CR", "CREDIT"):
            is_credit = True
        elif marker in ("DR", "DEBIT"):
            is_credit = False
        else:
            is_credit = amt > ZERO and raw_amt.strip().startswith("+")
        tx_type, pay_method = infer_transaction_type(desc, is_credit)
        rows.append(
            {
                "row_index": idx,
                "transaction_date": parsed_date.isoformat(),
                "description": desc.strip()[:255],
                "merchant": extract_merchant_name(desc),
                "amount": abs(amt),
                "transaction_type": tx_type,
                "payment_method": pay_method,
                "transaction_reference": None,
                "balance_after": bal,
                "is_valid": True,
                "errors": [],
            }
        )

    if not rows:
        raise ValueError(
            "Text was extracted from the PDF, but no transaction rows matched standard bank statement formats. "
            "Please upload a CSV export with columns for Date, Description, and Debit/Credit."
        )

    warning = (
        "PDF extraction is best-effort for text-based statements. "
        "Please review every row carefully before confirming the import."
    )
    return rows, warning
