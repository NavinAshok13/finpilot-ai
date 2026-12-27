import io
from decimal import Decimal
from tests.conftest import auth_headers, register_user


def test_csv_preview_duplicates_invalid_and_confirm(client):
    user = register_user(client, "import@example.com", "SecurePass123!")
    h = auth_headers(user["access_token"])
    acc = client.post("/api/accounts", headers=h, json={"account_name": "HDFC Bank", "account_type": "bank", "opening_balance": 50000}).json()

    csv_content = (
        "Date,Description,Debit,Credit,Reference\n"
        "2026-12-01,UPI/111/Swiggy Food,450.00,,REF10001\n"
        "02/12/2026,Salary Payroll December,,55000.00,REF10002\n"
        "bad-date,,120.00,,\n"
        "2026-12-03,ATM Cash Withdrawal,2000.00,,REF10003\n"
    ).encode("utf-8")

    preview = client.post(
        "/api/transactions/import/preview",
        headers=h,
        data={"account_id": acc["id"]},
        files={"file": ("stmt.csv", io.BytesIO(csv_content), "text/csv")},
    )
    assert preview.status_code == 200, preview.text
    pdata = preview.json()
    assert pdata["total_rows"] == 4
    assert pdata["valid_rows"] == 3
    assert pdata["invalid_rows"] == 1
    assert pdata["duplicate_rows"] == 0

    confirm_rows = [
        {
            "row_index": r["row_index"],
            "transaction_date": r["transaction_date"],
            "description": r["description"],
            "merchant": r["merchant"],
            "amount": r["amount"],
            "transaction_type": r["transaction_type"],
            "payment_method": r["payment_method"],
            "category_id": r["category_id"],
            "transaction_reference": r["transaction_reference"],
            "include": r["include"],
        }
        for r in pdata["rows"]
        if r["is_valid"]
    ]

    conf = client.post(
        "/api/transactions/import/confirm",
        headers=h,
        json={"account_id": acc["id"], "file_name": "stmt.csv", "file_type": "csv", "rows": confirm_rows},
    )
    assert conf.status_code == 201, conf.text
    assert conf.json()["imported_rows"] == 3

    # Re-uploading same statement flags duplicates!
    preview2 = client.post(
        "/api/transactions/import/preview",
        headers=h,
        data={"account_id": acc["id"]},
        files={"file": ("stmt.csv", io.BytesIO(csv_content), "text/csv")},
    ).json()
    assert preview2["duplicate_rows"] == 3

    # Bank balance = 50000 - 450 + 55000 - 2000 = 102550
    bank_after = client.get(f"/api/accounts/{acc['id']}", headers=h).json()
    assert Decimal(str(bank_after["current_balance"])) == Decimal("102550.00")


def test_invalid_pdf_returns_clear_error(client):
    user = register_user(client, "pdf@example.com", "SecurePass123!")
    h = auth_headers(user["access_token"])
    acc = client.post("/api/accounts", headers=h, json={"account_name": "Bank", "account_type": "bank", "opening_balance": 1000}).json()

    resp = client.post(
        "/api/transactions/import/preview",
        headers=h,
        data={"account_id": acc["id"]},
        files={"file": ("scanned.pdf", io.BytesIO(b"not a real pdf"), "application/pdf")},
    )
    assert resp.status_code == 400
    assert "pdf" in resp.json()["detail"].lower()
