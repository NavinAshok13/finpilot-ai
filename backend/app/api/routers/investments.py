from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.decimal_utils import money_float, to_money, to_qty, ZERO
from app.models.user import User
from app.models.wealth import Investment
from app.schemas.common import MessageResponse
from app.schemas.wealth import InvestmentCreate, InvestmentOut, InvestmentUpdate
from app.services.accounting import log_audit

router = APIRouter(prefix="/investments", tags=["Investments"])


def _serialize_inv(inv: Investment) -> InvestmentOut:
    invested = to_money(inv.quantity * inv.purchase_price)
    current = to_money(inv.current_valuation)
    gain = to_money(current - invested)
    pct = float((gain / invested * Decimal("100")).quantize(Decimal("0.01"))) if invested > ZERO else 0.0
    return InvestmentOut(
        id=inv.id,
        investment_name=inv.investment_name,
        investment_type=inv.investment_type,
        symbol=inv.symbol,
        quantity=inv.quantity,
        purchase_price=inv.purchase_price,
        purchase_date=inv.purchase_date,
        invested_amount=invested,
        current_valuation=current,
        unrealised_gain_loss=gain,
        gain_loss_percent=pct,
        last_valuation_update=inv.last_valuation_update,
        notes=inv.notes,
        created_at=inv.created_at,
    )


@router.get("", response_model=list[InvestmentOut])
def list_investments(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = db.scalars(
        select(Investment)
        .where(Investment.user_id == user.id)
        .order_by(Investment.created_at.desc())
    ).all()
    return [_serialize_inv(i) for i in items]


@router.get("/summary")
def portfolio_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    settings = get_settings()
    items = db.scalars(select(Investment).where(Investment.user_id == user.id)).all()
    total_invested = ZERO
    total_value = ZERO
    by_type: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for inv in items:
        invested = to_money(inv.quantity * inv.purchase_price)
        current = to_money(inv.current_valuation)
        total_invested += invested
        total_value += current
        by_type[inv.investment_type] += current

    gain = to_money(total_value - total_invested)
    gain_pct = float((gain / total_invested * Decimal("100")).quantize(Decimal("0.01"))) if total_invested > ZERO else 0.0
    allocation = [
        {
            "type": k,
            "value": money_float(v),
            "percentage": float((v / total_value * Decimal("100")).quantize(Decimal("0.01"))) if total_value > ZERO else 0.0,
        }
        for k, v in by_type.items()
    ]
    return {
        "total_invested": money_float(total_invested),
        "current_portfolio_value": money_float(total_value),
        "unrealised_gain_loss": money_float(gain),
        "gain_loss_percent": gain_pct,
        "allocation": allocation,
        "market_data_api_configured": settings.is_market_api_configured,
        "valuation_note": (
            "Valuations use manually entered amounts with last updated timestamps."
            if not settings.is_market_api_configured
            else "Market data API configured; manual updates also supported."
        ),
    }


@router.post("", response_model=InvestmentOut, status_code=status.HTTP_201_CREATED)
def create_investment(
    payload: InvestmentCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    qty = to_qty(payload.quantity)
    price = to_money(payload.purchase_price)
    valuation = to_money(payload.current_valuation) if payload.current_valuation is not None else to_money(qty * price)
    inv = Investment(
        user_id=user.id,
        investment_name=payload.investment_name.strip(),
        investment_type=payload.investment_type,
        symbol=payload.symbol.strip().upper() if payload.symbol else None,
        quantity=qty,
        purchase_price=price,
        purchase_date=payload.purchase_date,
        current_valuation=valuation,
        last_valuation_update=datetime.now(timezone.utc),
        notes=payload.notes,
    )
    db.add(inv)
    db.flush()
    log_audit(db, user.id, "investment_created", "investment", str(inv.id))
    db.commit()
    db.refresh(inv)
    return _serialize_inv(inv)


@router.put("/{investment_id}", response_model=InvestmentOut)
def update_investment(
    investment_id: UUID,
    payload: InvestmentUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = db.get(Investment, investment_id)
    if not inv or inv.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investment not found")
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        if field == "quantity" and value is not None:
            value = to_qty(value)
        elif field in ("purchase_price", "current_valuation") and value is not None:
            value = to_money(value)
        elif field == "symbol" and value is not None:
            value = value.strip().upper()
        setattr(inv, field, value)
    if "current_valuation" in data:
        inv.last_valuation_update = datetime.now(timezone.utc)
    db.commit()
    db.refresh(inv)
    return _serialize_inv(inv)


@router.delete("/{investment_id}", response_model=MessageResponse)
def delete_investment(
    investment_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = db.get(Investment, investment_id)
    if not inv or inv.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investment not found")
    db.delete(inv)
    db.commit()
    return MessageResponse(message="Investment deleted.")
