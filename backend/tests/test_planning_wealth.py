from datetime import date, timedelta
from decimal import Decimal
from tests.conftest import auth_headers, register_user


def test_budget_allocation_and_daily_allowance_alerts(client):
    user = register_user(client, "budget@example.com", "SecurePass123!")
    h = auth_headers(user["access_token"])
    today = date.today()
    month = today.strftime("%Y-%m")

    resp = client.post(
        "/api/budgets",
        headers=h,
        json={
            "budget_month": month,
            "total_income": 55000,
            "rent_amount": 15000,
            "utilities_amount": 2800,
            "emi_amount": 0,
            "subscriptions_amount": 0,
            "transport_allowance": 3000,
            "grocery_allowance": 5000,
            "savings_target": 8000,
            "emergency_reserve_target": 2000,
            "investment_allocation": 5000,
        },
    )
    assert resp.status_code == 201, resp.text
    b = resp.json()
    assert Decimal(str(b["total_fixed_commitments"])) == Decimal("17800.00")
    assert b["warnings"] == []

    # Over-allocation warning
    over = client.post(
        "/api/budgets",
        headers=h,
        json={
            "budget_month": month,
            "total_income": 20000,
            "rent_amount": 22000,
            "utilities_amount": 1000,
        },
    ).json()
    assert len(over["warnings"]) >= 1

    # Realistic budget for threshold alert test
    client.post(
        "/api/budgets",
        headers=h,
        json={
            "budget_month": month,
            "total_income": 10000,
            "rent_amount": 0,
            "utilities_amount": 0,
            "discretionary_budget": 10000,
        },
    )
    acc = client.post("/api/accounts", headers=h, json={"account_name": "Main", "account_type": "bank", "opening_balance": 20000}).json()
    client.post(
        "/api/transactions",
        headers=h,
        json={
            "account_id": acc["id"],
            "transaction_type": "expense",
            "amount": 8000,
            "transaction_date": today.isoformat(),
            "description": "Large purchase",
            "payment_method": "debit_card",
        },
    )
    allow = client.get("/api/budgets/allowance", headers=h).json()
    assert allow["utilization_percent"] == 80.0
    assert any("75%" in a for a in allow["alerts"])

    notifs = client.get("/api/notifications", headers=h).json()
    assert any(n["notification_type"] == "budget_threshold" for n in notifs)


def test_recurring_detection_savings_debt_and_investments(client):
    user = register_user(client, "wealth@example.com", "SecurePass123!")
    h = auth_headers(user["access_token"])
    acc = client.post("/api/accounts", headers=h, json={"account_name": "Main Bank", "account_type": "bank", "opening_balance": 100000}).json()

    # Two monthly Netflix charges -> recurring suggestion
    d1 = (date.today() - timedelta(days=30)).isoformat()
    d2 = date.today().isoformat()
    for d in (d1, d2):
        client.post(
            "/api/transactions",
            headers=h,
            json={
                "account_id": acc["id"],
                "transaction_type": "expense",
                "amount": 649,
                "transaction_date": d,
                "merchant": "Netflix",
                "description": "Netflix subscription",
                "payment_method": "credit_card",
            },
        )
    suggested = client.post("/api/recurring/detect", headers=h).json()
    assert len(suggested) == 1
    assert suggested[0]["confirmed_by_user"] is False
    assert suggested[0]["status"] == "suggested"

    # Savings goal contribution does NOT count as ordinary expense
    goal = client.post(
        "/api/savings/goals",
        headers=h,
        json={"goal_name": "Emergency Fund", "target_amount": 50000, "current_amount": 10000, "priority": "high"},
    ).json()
    updated_goal = client.post(
        f"/api/savings/goals/{goal['id']}/contributions",
        headers=h,
        json={
            "entry_type": "contribution",
            "amount": 15000,
            "contribution_date": d2,
            "source_account_id": acc["id"],
            "record_transaction": True,
        },
    ).json()
    assert Decimal(str(updated_goal["current_amount"])) == Decimal("25000.00")
    assert updated_goal["progress_percent"] == 50.0

    # Debt payment with unknown split doesn't fabricate principal/interest
    debt = client.post(
        "/api/debts",
        headers=h,
        json={"debt_name": "Laptop Loan", "principal_amount": 60000, "outstanding_balance": 45000, "emi_amount": 5000},
    ).json()
    debt_after = client.post(
        f"/api/debts/{debt['id']}/payments",
        headers=h,
        json={"amount": 5000, "payment_date": d2},
    ).json()
    assert debt_after["payments"][0]["is_split_known"] is False
    assert debt_after["payments"][0]["principal_portion"] is None

    # Debt payment with known split reduces outstanding balance exactly
    debt_split = client.post(
        f"/api/debts/{debt['id']}/payments",
        headers=h,
        json={"amount": 5000, "principal_portion": 4500, "interest_portion": 500, "payment_date": d2},
    ).json()
    assert Decimal(str(debt_split["outstanding_balance"])) == Decimal("40500.00")

    # Investments
    inv = client.post(
        "/api/investments",
        headers=h,
        json={
            "investment_name": "Nifty 50 Index Fund",
            "investment_type": "mutual_fund",
            "quantity": 100,
            "purchase_price": 150,
            "purchase_date": d1,
            "current_valuation": 16500,
        },
    ).json()
    assert Decimal(str(inv["unrealised_gain_loss"])) == Decimal("1500.00")
