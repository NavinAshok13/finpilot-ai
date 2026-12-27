from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from typing import Any

TWOPLACES = Decimal("0.01")
FOURPLACES = Decimal("0.0001")
ZERO = Decimal("0.00")


def to_decimal(value: Any, places: Decimal = TWOPLACES) -> Decimal:
    """Safely convert any numeric/string input to a quantized Decimal."""
    if value is None or value == "":
        return ZERO
    if isinstance(value, Decimal):
        return value.quantize(places, rounding=ROUND_HALF_UP)
    try:
        cleaned = str(value).strip().replace(",", "")
        if not cleaned:
            return ZERO
        return Decimal(cleaned).quantize(places, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal value: {value!r}") from exc


def to_money(value: Any) -> Decimal:
    return to_decimal(value, TWOPLACES)


def to_qty(value: Any) -> Decimal:
    return to_decimal(value, FOURPLACES)


def money_float(value: Decimal | None) -> float:
    """Serialize Decimal safely at JSON boundary (not used for calculations)."""
    if value is None:
        return 0.0
    return float(to_money(value))


def money_str(value: Decimal | None) -> str:
    if value is None:
        return "0.00"
    return str(to_money(value))
