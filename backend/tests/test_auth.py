from tests.conftest import auth_headers, register_user


def test_register_login_and_me(client):
    data = register_user(client, "user1@example.com", "StrongPass1!")
    token = data["access_token"]
    assert data["user"]["email"] == "user1@example.com"
    assert "password_hash" not in data["user"]

    # Wrong password rejected
    bad = client.post("/api/auth/login", json={"email": "user1@example.com", "password": "wrong"})
    assert bad.status_code == 401

    # Valid login succeeds
    ok = client.post("/api/auth/login", json={"email": "user1@example.com", "password": "StrongPass1!"})
    assert ok.status_code == 200
    assert ok.json()["access_token"]

    # /me works with valid token
    me = client.get("/api/auth/me", headers=auth_headers(token))
    assert me.status_code == 200
    assert me.json()["full_name"] == "Aarav Sharma"


def test_protected_routes_reject_unauthenticated(client):
    for path in ("/api/auth/me", "/api/accounts", "/api/transactions", "/api/dashboard/summary"):
        r = client.get(path)
        assert r.status_code == 401, f"{path} returned {r.status_code}"


def test_cross_user_isolation(client):
    u1 = register_user(client, "alice@example.com", "Password123!", "Alice")
    u2 = register_user(client, "bob@example.com", "Password123!", "Bob")

    acc_resp = client.post(
        "/api/accounts",
        headers=auth_headers(u1["access_token"]),
        json={"account_name": "Alice Bank", "account_type": "bank", "opening_balance": 25000},
    )
    assert acc_resp.status_code == 201
    acc_id = acc_resp.json()["id"]

    # Bob cannot read or delete Alice's account
    assert client.get(f"/api/accounts/{acc_id}", headers=auth_headers(u2["access_token"])).status_code == 404
    assert client.delete(f"/api/accounts/{acc_id}", headers=auth_headers(u2["access_token"])).status_code == 404
    assert client.get("/api/accounts", headers=auth_headers(u2["access_token"])).json() == []


def test_password_reset_flow(client):
    register_user(client, "reset@example.com", "OldPass123!", "Reset User")
    forgot = client.post("/api/auth/forgot-password", json={"email": "reset@example.com"})
    assert forgot.status_code == 200
    token = forgot.json()["dev_reset_token"]
    assert token

    reset = client.post("/api/auth/reset-password", json={"token": token, "new_password": "NewPass456!"})
    assert reset.status_code == 200

    assert client.post("/api/auth/login", json={"email": "reset@example.com", "password": "OldPass123!"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "reset@example.com", "password": "NewPass456!"}).status_code == 200
