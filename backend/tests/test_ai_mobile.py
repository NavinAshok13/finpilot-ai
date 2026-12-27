from datetime import date
from tests.conftest import auth_headers, register_user
from app.services.sms_parser import parse_bank_sms


def test_ai_assistant_fallback_and_isolation(client):
    u1 = register_user(client, "ai1@example.com", "SecurePass123!")
    u2 = register_user(client, "ai2@example.com", "SecurePass123!")
    h1 = auth_headers(u1["access_token"])
    h2 = auth_headers(u2["access_token"])

    acc1 = client.post("/api/accounts", headers=h1, json={"account_name": "U1 Bank", "account_type": "bank", "opening_balance": 20000}).json()
    client.post(
        "/api/transactions",
        headers=h1,
        json={
            "account_id": acc1["id"],
            "transaction_type": "expense",
            "amount": 750,
            "transaction_date": date.today().isoformat(),
            "description": "Zomato dinner",
            "merchant": "Zomato",
            "payment_method": "upi",
        },
    )

    r1 = client.post("/api/ai/chat", headers=h1, json={"message": "How much did I spend today?"}).json()
    assert r1["provider"] == "rule_based_fallback"
    assert "750.00" in r1["answer"]
    assert "not configured" in r1["answer"].lower()

    # User 2 must never see User 1's ₹750 spend
    r2 = client.post("/api/ai/chat", headers=h2, json={"message": "How much did I spend today?"}).json()
    assert "750.00" not in r2["answer"]
    assert "0.00" in r2["answer"]


def test_sms_parser_rejects_otps_and_parses_bank_alerts():
    otp = parse_bank_sms("Your OTP for login is 482910. Do not share this code with anyone.")
    assert otp.eligible is False

    personal = parse_bank_sms("Hey are we meeting for coffee at 5pm?")
    assert personal.eligible is False

    debit = parse_bank_sms("INR 450.00 debited from A/c XX1234 on 12-12-26 via UPI to Swiggy Ref 612345678901.")
    assert debit.eligible is True
    assert str(debit.amount) == "450.00"
    assert debit.transaction_type == "expense"
    assert debit.payment_method == "upi"
    assert debit.account_mask == "1234"
    assert debit.transaction_reference == "612345678901"

    atm = parse_bank_sms("Rs.2000.00 withdrawn from ATM using Debit Card XX5678 on 12-12-26.")
    assert atm.eligible is True
    assert atm.transaction_type == "cash_withdrawal"
    assert str(atm.amount) == "2000.00"

    credit = parse_bank_sms("Your A/c XX1234 is credited with Rs 55,000.00 on 01-12-26 by NEFT Salary Ref NEFT998877.")
    assert credit.eligible is True
    assert credit.transaction_type == "income"
    assert str(credit.amount) == "55000.00"


def test_mobile_sync_idempotency_and_revocation(client):
    user = register_user(client, "mob@example.com", "SecurePass123!")
    h = auth_headers(user["access_token"])
    client.post("/api/accounts", headers=h, json={"account_name": "Bank XX1234", "account_type": "bank", "account_mask": "1234", "opening_balance": 10000})

    dev = client.post(
        "/api/mobile/device/register",
        headers=h,
        json={"device_name": "Pixel Test", "device_identifier": "android-dev-001", "sms_permission_granted": True},
    )
    assert dev.status_code == 201

    payload = {
        "device_identifier": "android-dev-001",
        "transactions": [
            {
                "idempotency_key": "sms-hash-001",
                "amount": 320,
                "transaction_type": "expense",
                "transaction_date": date.today().isoformat(),
                "merchant": "Blinkit",
                "description": "UPI Blinkit",
                "account_mask": "1234",
                "transaction_reference": "UPI00112233",
                "payment_method": "upi",
            }
        ],
    }
    first = client.post("/api/mobile/transactions/sync", headers=h, json=payload).json()
    assert first["synced"] == 1
    assert first["duplicates"] == 0

    second = client.post("/api/mobile/transactions/sync", headers=h, json=payload).json()
    assert second["synced"] == 0
    assert second["duplicates"] == 1

    # Revoking device blocks further syncs
    rev = client.post("/api/mobile/device/revoke", headers=h, json={"device_identifier": "android-dev-001"})
    assert rev.status_code == 200
    blocked = client.post("/api/mobile/transactions/sync", headers=h, json=payload)
    assert blocked.status_code == 403
