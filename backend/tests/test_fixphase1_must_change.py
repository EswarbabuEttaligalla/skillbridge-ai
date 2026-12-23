"""Fix Phase 1 item 3: must_change_password for staff/admin-created accounts."""

from tests.conftest import auth_headers, register_student
from tests.test_rbac_isolation import make_institution


def _login(client, email, password="CedarBridge55!"):
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()


def test_staff_created_account_must_change_password(client, admin_headers):
    inst = make_institution(client, admin_headers, "MCP-A")
    created = client.post(
        f"/api/v1/institutions/{inst['id']}/staff",
        headers=admin_headers,
        json={
            "email": "officer@mcp-a.example.com",
            "password": "CedarBridge55!",
            "full_name": "Officer",
            "role": "placement_officer",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["must_change_password"] is True

    body = _login(client, "officer@mcp-a.example.com")
    assert body["user"]["must_change_password"] is True
    h = auth_headers(body)
    # Only me / change-password / logout are allowed until changed.
    me = client.get("/api/v1/auth/me", headers=h)
    assert me.status_code == 200 and me.json()["must_change_password"] is True
    blocked = client.get("/api/v1/institutions", headers=h)
    assert blocked.status_code == 403, blocked.text
    assert blocked.json()["detail"]["code"] == "must_change_password"
    # Refresh is not in the allowlist either.
    assert client.post("/api/v1/auth/refresh", json={}).status_code == 403

    # Re-login (refresh revocation above) and change the password.
    body = _login(client, "officer@mcp-a.example.com")
    h = auth_headers(body)
    changed = client.post(
        "/api/v1/auth/change-password",
        headers=h,
        json={"current_password": "CedarBridge55!", "new_password": "WillowStream66!"},
    )
    assert changed.status_code == 200, changed.text
    body = _login(client, "officer@mcp-a.example.com", "WillowStream66!")
    assert body["user"]["must_change_password"] is False
    assert client.get("/api/v1/institutions", headers=auth_headers(body)).status_code == 200


def test_admin_created_student_and_self_registered_not_forced(client, admin_headers):
    created = client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={
            "email": "made-student@example.com",
            "password": "CedarBridge55!",
            "full_name": "Made Student",
            "role": "student",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["must_change_password"] is False
    body = register_student(client, email="self-reg@example.com")
    assert body["user"]["must_change_password"] is False


def test_admin_created_platform_admin_forced(client, admin_headers):
    created = client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={
            "email": "second-platform@example.com",
            "password": "CedarBridge55!",
            "full_name": "Second Platform",
            "role": "platform_admin",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["must_change_password"] is True
    body = _login(client, "second-platform@example.com")
    blocked = client.get("/api/v1/admin/users", headers=auth_headers(body))
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["code"] == "must_change_password"
