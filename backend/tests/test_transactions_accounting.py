from datetime import date
from decimal import Decimal
from tests.conftest import auth_headers, register_user


def test_mandatory_atm_withdrawal_accounting_rule(client):
    """Mandatory acceptance test from project brief:
    Starting bank balance: ₹10,000.
    1. Record an ATM withdrawal of ₹2,000.
    2. Bank balance must become ₹8,000.
    3. Cash balance must increase by ₹2,000.
    4. Total expenses must remain unchanged (₹0).
    5. Record a cash purchase of ₹300.
    6. Cash balance must become ₹1,700.
    7. Total expenses must increase by ₹300.
    """
    user = register_user(client, "acct@example.com", "SecurePass123!")
    h = auth_headers(user["access_token"])
    today = date.today().isoformat()

    bank = client.post(
        "/api/accounts",
        headers=h,
        json={"account_name": "Primary Bank", "account_type": "bank", "opening_balance": 10000},
    ).json()
    cash = client.post(
        "/api/accounts",
        headers=h,
        json={"account_name": "Cash Wallet", "account_type": "cash", "opening_balance": 0},
    ).json()

    # 1. ATM withdrawal of ₹2,000
    w_resp = client.post(
        "/api/transactions",
        headers=h,
        json={
            "account_id": bank["id"],
            "destination_account_id": cash["id"],
            "transaction_type": "cash_withdrawal",
            "amount": 2000,
            "transaction_date": today,
            "description": "ATM Cash Withdrawal",
            "payment_method": "debit_card",
        },
    )
    assert w_resp.status_code == 201, w_resp.text

    # Verify balances and expenses
    bank_after = client.get(f"/api/accounts/{bank['id']}", headers=h).json()
    cash_after = client.get(f"/api/accounts/{cash['id']}", headers=h).json()
    assert Decimal(str(bank_after["current_balance"])) == Decimal("8000.00")
    assert Decimal(str(cash_after["current_balance"])) == Decimal("2000.00")

    summary1 = client.get("/api/dashboard/summary", headers=h).json()
    assert Decimal(str(summary1["monthly_expenses"])) == Decimal("0.00")

    # 5. Record cash purchase of ₹300
    c_resp = client.post(
        "/api/transactions",
        headers=h,
        json={
            "account_id": cash["id"],
            "transaction_type": "expense",
            "amount": 300,
            "transaction_date": today,
            "description": "Local Grocery Market",
            "payment_method": "cash",
        },
    )
    assert c_resp.status_code == 201, c_resp.text

    cash_final = client.get(f"/api/accounts/{cash['id']}", headers=h).json()
    assert Decimal(str(cash_final["current_balance"])) == Decimal("1700.00")

    summary2 = client.get("/api/dashboard/summary", headers=h).json()
    assert Decimal(str(summary2["monthly_expenses"])) == Decimal("300.00")
    assert Decimal(str(summary2["bank_balance"])) == Decimal("8000.00")
    assert Decimal(str(summary2["cash_in_hand"])) == Decimal("1700.00")


def test_transfer_edit_delete_and_duplicate_flagging(client):
    user = register_user(client, "txuser@example.com", "SecurePass123!")
    h = auth_headers(user["access_token"])
    today = date.today().isoformat()

    a1 = client.post("/api/accounts", headers=h, json={"account_name": "Checking", "account_type": "bank", "opening_balance": 15000}).json()
    a2 = client.post("/api/accounts", headers=h, json={"account_name": "Savings", "account_type": "savings", "opening_balance": 5000}).json()

    # Transfer does not count as income or expense
    tr = client.post(
        "/api/transactions",
        headers=h,
        json={
            "account_id": a1["id"],
            "destination_account_id": a2["id"],
            "transaction_type": "transfer",
            "amount": 4000,
            "transaction_date": today,
            "description": "Internal transfer to savings",
            "payment_method": "bank_transfer",
        },
    )
    assert tr.status_code == 201
    assert Decimal(str(client.get(f"/api/accounts/{a1['id']}", headers=h).json()["current_balance"])) == Decimal("11000.00")
    assert Decimal(str(client.get(f"/api/accounts/{a2['id']}", headers=h).json()["current_balance"])) == Decimal("9000.00")
    assert Decimal(str(client.get("/api/dashboard/summary", headers=h).json()["monthly_expenses"])) == Decimal("0.00")

    # Income + Expense + Categorization + Duplicate detection
    exp = client.post(
        "/api/transactions",
        headers=h,
        json={
            "account_id": a1["id"],
            "transaction_type": "expense",
            "amount": 450,
            "transaction_date": today,
            "description": "Swiggy lunch order",
            "merchant": "Swiggy",
            "payment_method": "upi",
            "transaction_reference": "UTR987654321",
        },
    ).json()
    assert exp["category_name"] == "Restaurants"
    assert exp["needs_review"] is False

    dup = client.post(
        "/api/transactions",
        headers=h,
        json={
            "account_id": a1["id"],
            "transaction_type": "expense",
            "amount": 450,
            "transaction_date": today,
            "description": "Swiggy lunch order",
            "merchant": "Swiggy",
            "payment_method": "upi",
            "transaction_reference": "UTR987654321",
        },
    ).json()
    assert dup["needs_review"] is True

    # Delete duplicate -> balance restores cleanly
    del_resp = client.delete(f"/api/transactions/{dup['id']}", headers=h)
    assert del_resp.status_code == 200
    assert Decimal(str(client.get(f"/api/accounts/{a1['id']}", headers=h).json()["current_balance"])) == Decimal("10550.00")

    # Edit remaining expense amount -> balance adjusts accurately
    upd = client.put(f"/api/transactions/{exp['id']}", headers=h, json={"amount": 550})
    assert upd.status_code == 200
    assert Decimal(str(client.get(f"/api/accounts/{a1['id']}", headers=h).json()["current_balance"])) == Decimal("10450.00")
