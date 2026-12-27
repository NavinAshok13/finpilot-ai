"""Deterministic, Decimal-safe accounting engine for FinPilot AI.

Core accounting rules:
- income: increases source account balance
- expense: decreases source account balance; counts as expense
- refund: increases source account balance; reduces net expense
- transfer: decreases source account, increases destination account; NOT income or expense
- cash_withdrawal: decreases bank/source account, increases cash account; NOT an expense
- cash_deposit: decreases cash account (or destination if provided), increases bank/source account; NOT income
- savings_contribution: decreases source account, increases destination (if provided); NOT an expense
- investment_contribution: decreases source account; NOT an expense (tracked in investment holdings)
- debt_repayment: decreases source account; NOT treated as an ordinary discretionary expense
"""

from decimal import Decimal
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.decimal_utils import to_money, ZERO
from app.models.account import FinancialAccount
from app.models.transaction import Transaction
from app.models.wealth import Debt, Investment
from app.models.system import AuditLog

NON_EXPENSE_TYPES = frozenset(
    {
        "income",
        "transfer",
        "cash_withdrawal",
        "cash_deposit",
        "savings_contribution",
        "investment_contribution",
        "debt_repayment",
    }
)


def log_audit(db: Session, user_id: UUID | None, action: str, entity_type: str, entity_id: str | None = None) -> None:
    db.add(
        AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
        )
    )


def get_or_create_cash_account(db: Session, user_id: UUID, currency: str = "INR") -> FinancialAccount:
    existing = db.scalars(
        select(FinancialAccount).where(
            FinancialAccount.user_id == user_id,
            FinancialAccount.account_type == "cash",
            FinancialAccount.is_active.is_(True),
        )
    ).first()
    if existing:
        return existing
    cash = FinancialAccount(
        user_id=user_id,
        account_name="Cash Wallet",
        account_type="cash",
        institution_name="Physical Cash",
        currency=currency,
        opening_balance=ZERO,
        current_balance=ZERO,
        balance_is_verified=True,
        is_active=True,
    )
    db.add(cash)
    db.flush()
    return cash


def get_account_deltas(
    tx_type: str,
    amount: Decimal,
    source_account_id: UUID,
    destination_account_id: UUID | None,
) -> list[tuple[UUID, Decimal]]:
    """Return list of (account_id, signed_delta) pairs for a transaction."""
    amt = to_money(amount)
    if tx_type in ("income", "refund"):
        return [(source_account_id, amt)]
    if tx_type == "expense":
        return [(source_account_id, -amt)]
    if tx_type in ("transfer", "cash_withdrawal", "savings_contribution"):
        deltas: list[tuple[UUID, Decimal]] = [(source_account_id, -amt)]
        if destination_account_id and destination_account_id != source_account_id:
            deltas.append((destination_account_id, amt))
        return deltas
    if tx_type == "cash_deposit":
        # Cash leaves wallet (destination_account_id if specified) and enters bank (source_account_id)
        deltas = [(source_account_id, amt)]
        if destination_account_id and destination_account_id != source_account_id:
            deltas.append((destination_account_id, -amt))
        return deltas
    if tx_type in ("investment_contribution", "debt_repayment"):
        return [(source_account_id, -amt)]
    return [(source_account_id, -amt)]


def apply_transaction_effect(db: Session, tx: Transaction, multiplier: int = 1) -> None:
    """Apply (multiplier=+1) or reverse (multiplier=-1) a transaction's effect on account balances."""
    if tx.is_pending:
        return
    deltas = get_account_deltas(
        tx.transaction_type,
        to_money(tx.amount),
        tx.account_id,
        tx.destination_account_id,
    )
    for acc_id, delta in deltas:
        account = db.get(FinancialAccount, acc_id)
        if account and account.user_id == tx.user_id:
            account.current_balance = to_money(account.current_balance) + (delta * multiplier)


def resolve_destination_account(
    db: Session,
    user_id: UUID,
    tx_type: str,
    source_account: FinancialAccount,
    destination_account_id: UUID | None,
) -> UUID | None:
    """Ensure ATM cash withdrawals and cash deposits automatically pair with a cash wallet when omitted."""
    if destination_account_id:
        dest = db.get(FinancialAccount, destination_account_id)
        if not dest or dest.user_id != user_id:
            raise ValueError("Destination account not found for user")
        return dest.id
    if tx_type == "cash_withdrawal" and source_account.account_type != "cash":
        cash = get_or_create_cash_account(db, user_id, source_account.currency)
        return cash.id
    if tx_type == "cash_deposit" and source_account.account_type != "cash":
        cash = get_or_create_cash_account(db, user_id, source_account.currency)
        return cash.id
    return None


def compute_net_worth(db: Session, user_id: UUID) -> dict[str, Decimal]:
    accounts = db.scalars(
        select(FinancialAccount).where(
            FinancialAccount.user_id == user_id,
            FinancialAccount.is_active.is_(True),
        )
    ).all()
    bank_balance = ZERO
    verified_bank_exists = False
    cash_in_hand = ZERO
    savings_accounts_balance = ZERO
    credit_card_liability = ZERO
    other_assets = ZERO

    for acc in accounts:
        bal = to_money(acc.current_balance)
        if acc.account_type == "bank":
            if acc.balance_is_verified:
                verified_bank_exists = True
                bank_balance += bal
        elif acc.account_type == "cash":
            cash_in_hand += bal
        elif acc.account_type == "savings":
            savings_accounts_balance += bal
        elif acc.account_type == "credit_card":
            # Positive balance stored on credit card represents owed amount unless negative
            if bal > ZERO:
                credit_card_liability += bal
            else:
                other_assets += abs(bal)
        else:
            other_assets += bal

    investments = db.scalars(select(Investment).where(Investment.user_id == user_id)).all()
    total_investments = sum((to_money(i.current_valuation) for i in investments), ZERO)

    debts = db.scalars(
        select(Debt).where(Debt.user_id == user_id, Debt.status == "active")
    ).all()
    total_debt_records = sum((to_money(d.outstanding_balance) for d in debts), ZERO)
    total_debt = total_debt_records + credit_card_liability

    total_assets = bank_balance + cash_in_hand + savings_accounts_balance + other_assets + total_investments
    net_worth = total_assets - total_debt

    return {
        "bank_balance": to_money(bank_balance),
        "verified_bank_exists": Decimal("1") if verified_bank_exists else Decimal("0"),
        "cash_in_hand": to_money(cash_in_hand),
        "savings_accounts_balance": to_money(savings_accounts_balance),
        "total_investments": to_money(total_investments),
        "total_debt": to_money(total_debt),
        "total_assets": to_money(total_assets),
        "net_worth": to_money(net_worth),
    }


def summarize_period_transactions(transactions: list[Transaction]) -> dict[str, Decimal]:
    """Compute exact income, gross expenses, refunds, net expenses, transfers, etc."""
    income = ZERO
    gross_expenses = ZERO
    refunds = ZERO
    transfers = ZERO
    cash_withdrawals = ZERO
    savings_contributions = ZERO
    investment_contributions = ZERO
    debt_repayments = ZERO

    for tx in transactions:
        if tx.is_pending:
            continue
        amt = to_money(tx.amount)
        tt = tx.transaction_type
        if tt == "income":
            income += amt
        elif tt == "expense":
            gross_expenses += amt
        elif tt == "refund":
            refunds += amt
        elif tt == "transfer":
            transfers += amt
        elif tt == "cash_withdrawal":
            cash_withdrawals += amt
        elif tt == "savings_contribution":
            savings_contributions += amt
        elif tt == "investment_contribution":
            investment_contributions += amt
        elif tt == "debt_repayment":
            debt_repayments += amt

    net_expenses = max(ZERO, gross_expenses - refunds)
    return {
        "income": to_money(income),
        "gross_expenses": to_money(gross_expenses),
        "refunds": to_money(refunds),
        "expenses": to_money(net_expenses),
        "net_cash_flow": to_money(income - net_expenses),
        "transfers": to_money(transfers),
        "cash_withdrawals": to_money(cash_withdrawals),
        "savings_contributions": to_money(savings_contributions),
        "investment_contributions": to_money(investment_contributions),
        "debt_repayments": to_money(debt_repayments),
    }
