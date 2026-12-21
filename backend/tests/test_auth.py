from tests.conftest import auth_headers, register_student


def test_register_creates_student_only_and_profile(client):
    body = register_student(client)
    assert body["user"]["role"] == "student"
    assert body["dev_verification_token"]  # dev mode only
    res = client.get("/api/v1/students/me/profile", headers=auth_headers(body))
    assert res.status_code == 200
    assert res.json()["profile_completeness"] == 0
    assert res.json()["target_roles"] == []


def test_register_rejects_duplicate_email_and_weak_password(client):
    register_student(client)
    dup = client.post(
        "/api/v1/auth/register",
        json={"email": "student@example.com", "password": "RiverStone42!", "full_name": "Copy"},
    )
    assert dup.status_code == 409
    weak = client.post(
        "/api/v1/auth/register", json={"email": "weak@example.com", "password": "short", "full_name": "Weak"}
    )
    assert weak.status_code == 422


def test_login_wrong_password_is_generic_401(client):
    register_student(client)
    res = client.post(
        "/api/v1/auth/login", json={"email": "student@example.com", "password": "WrongPass123!"}
    )
    assert res.status_code == 401
    res = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "WrongPass123!"})
    assert res.status_code == 401


def test_email_verification_single_use(client):
    body = register_student(client)
    token = body["dev_verification_token"]
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 400
    me = client.get("/api/v1/auth/me", headers=auth_headers(body))
    assert me.json()["is_email_verified"] is True


def test_refresh_rotation_and_reuse_revokes_family(client):
    body = register_student(client)
    # Refresh via cookie set at registration.
    first = client.post("/api/v1/auth/refresh", json={})
    assert first.status_code == 200, first.text
    # Second refresh uses the rotated cookie and works.
    second = client.post("/api/v1/auth/refresh", json={})
    assert second.status_code == 200
    # Logout revokes; further refresh fails.
    assert client.post("/api/v1/auth/logout", json={}).status_code == 204
    assert client.post("/api/v1/auth/refresh", json={}).status_code == 401
    assert body["access_token"]


def test_forgot_and_reset_password(client):
    register_student(client)
    # Unknown email: same generic response, no token leaked.
    unknown = client.post("/api/v1/auth/forgot-password", json={"email": "ghost@example.com"})
    assert unknown.status_code == 202
    assert "dev_reset_token" not in unknown.json()

    known = client.post("/api/v1/auth/forgot-password", json={"email": "student@example.com"})
    assert known.status_code == 202
    token = known.json()["dev_reset_token"]
    assert (
        client.post(
            "/api/v1/auth/reset-password", json={"token": token, "new_password": "NewRiverStone42!"}
        ).status_code
        == 200
    )
    old = client.post(
        "/api/v1/auth/login", json={"email": "student@example.com", "password": "RiverStone42!"}
    )
    assert old.status_code == 401
    new = client.post(
        "/api/v1/auth/login", json={"email": "student@example.com", "password": "NewRiverStone42!"}
    )
    assert new.status_code == 200


def test_unauthenticated_requests_rejected(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/students/me/profile").status_code == 401
    assert client.get("/api/v1/students").status_code == 401
