import pytest
from pydantic import ValidationError

from app.core.config import Settings
from tests.conftest import auth_headers, register_student
from tests.test_rbac_isolation import make_institution, make_staff


def test_password_policy_rejects_common_and_personal_passwords(client):
    for password in ("password123", "onlylettershere", "PriyaRiver42"):
        res = client.post(
            "/api/v1/auth/register",
            json={"email": "priya@example.com", "password": password, "full_name": "Priya Student"},
        )
        assert res.status_code == 422, (password, res.text)


def test_resend_verification_and_sessions(client):
    body = register_student(client)
    headers = auth_headers(body)
    res = client.post("/api/v1/auth/resend-verification", headers=headers)
    assert res.status_code == 202
    token = res.json()["dev_verification_token"]
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    again = client.post("/api/v1/auth/resend-verification", headers=headers)
    assert "already verified" in again.json()["detail"]

    sessions = client.get("/api/v1/auth/sessions", headers=headers)
    assert sessions.status_code == 200
    assert len(sessions.json()) == 1
    assert sessions.json()[0]["is_current"] is True
    session_id = sessions.json()[0]["id"]
    assert client.delete(f"/api/v1/auth/sessions/{session_id}", headers=headers).status_code == 204
    assert client.post("/api/v1/auth/refresh", json={}).status_code == 401


def test_join_institution_after_registration_and_code_rotation(client, admin_headers):
    inst = make_institution(client, admin_headers, "INST-J")
    assert inst["join_code"].startswith("SB-")
    student = register_student(client, email="late@example.com", name="Late Joiner")
    headers = auth_headers(student)

    # Public code alone no longer joins a new institution.
    bad = client.post("/api/v1/institutions/join", headers=headers, json={"join_code": "INST-J"})
    assert bad.status_code == 422
    joined = client.post("/api/v1/institutions/join", headers=headers, json={"join_code": inst["join_code"]})
    assert joined.status_code == 200, joined.text
    assert joined.json()["institution_name"] == "Institute INST-J"

    # Students never see the join code.
    listed = client.get("/api/v1/institutions", headers=headers)
    assert listed.json()[0]["join_code"] is None

    rotated = client.post(f"/api/v1/institutions/{inst['id']}/rotate-join-code", headers=admin_headers)
    assert rotated.status_code == 200
    assert rotated.json()["join_code"] != inst["join_code"]


def test_staff_management_lifecycle(client, admin_headers):
    inst = make_institution(client, admin_headers, "INST-S")
    officer = make_staff(client, admin_headers, inst["id"], "officer@s.example.com")
    college_admin = make_staff(
        client, admin_headers, inst["id"], "cadmin@s.example.com", role="college_admin"
    )

    staff = client.get(f"/api/v1/institutions/{inst['id']}/staff", headers=college_admin)
    assert staff.status_code == 200
    assert {row["email"] for row in staff.json()} == {"officer@s.example.com", "cadmin@s.example.com"}
    officer_id = next(r["user_id"] for r in staff.json() if r["email"] == "officer@s.example.com")
    admin_id = next(r["user_id"] for r in staff.json() if r["email"] == "cadmin@s.example.com")

    # Placement officers cannot manage staff; college admins cannot remove peers.
    assert client.get(f"/api/v1/institutions/{inst['id']}/staff", headers=officer).status_code == 403
    assert (
        client.delete(
            f"/api/v1/institutions/{inst['id']}/staff/{admin_id}", headers=college_admin
        ).status_code
        == 422
    )  # own access
    removed = client.delete(f"/api/v1/institutions/{inst['id']}/staff/{officer_id}", headers=college_admin)
    assert removed.status_code == 204
    # Deactivated: login now fails and student data is untouched.
    # (Password is the one set after the forced temporary-password change.)
    login = client.post(
        "/api/v1/auth/login", json={"email": "officer@s.example.com", "password": "WillowStream66!"}
    )
    assert login.status_code == 403


def test_department_name_uniqueness_and_updates(client, admin_headers):
    inst = make_institution(client, admin_headers, "INST-D")
    first = client.post(
        f"/api/v1/institutions/{inst['id']}/departments",
        headers=admin_headers,
        json={"name": "Computer Science", "code": "CSE"},
    )
    assert first.status_code == 201
    dup_name = client.post(
        f"/api/v1/institutions/{inst['id']}/departments",
        headers=admin_headers,
        json={"name": "Computer Science", "code": "CS2"},
    )
    assert dup_name.status_code == 409
    renamed = client.patch(
        f"/api/v1/institutions/{inst['id']}/departments/{first.json()['id']}",
        headers=admin_headers,
        json={"name": "Computer Science & Engineering"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Computer Science & Engineering"

    updated = client.patch(
        f"/api/v1/institutions/{inst['id']}", headers=admin_headers, json={"city": "Bengaluru"}
    )
    assert updated.status_code == 200
    assert updated.json()["city"] == "Bengaluru"


def test_student_pagination_metadata(client, admin_headers):
    inst = make_institution(client, admin_headers, "INST-P")
    for i in range(3):
        register_student(
            client, email=f"s{i}@example.com", name=f"Student {i}", institution_code=inst["join_code"]
        )
    page = client.get("/api/v1/students", headers=admin_headers, params={"limit": 2, "offset": 0})
    assert page.status_code == 200
    body = page.json()
    assert body["total"] == 3 and len(body["items"]) == 2
    page2 = client.get("/api/v1/students", headers=admin_headers, params={"limit": 2, "offset": 2})
    assert len(page2.json()["items"]) == 1
    assert {r["email"] for r in body["items"]}.isdisjoint({r["email"] for r in page2.json()["items"]})


def test_expanded_profile_validation(client):
    student = register_student(client)
    headers = auth_headers(student)
    ok = client.put(
        "/api/v1/students/me/profile",
        headers=headers,
        json={
            "specialisation": "Artificial Intelligence",
            "current_academic_year": 3,
            "current_semester": 5,
            "primary_target_role": "Backend Developer",
            "secondary_target_roles": ["Full Stack Developer"],
            "preferred_domains": ["Web Development", "Databases"],
            "preferred_learning_format": "hands_on_projects",
            "preparation_goals": "Placement-ready by final year",
            "target_preparation_months": 8,
            "phone": "+91 98765 43210",
        },
    )
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["target_roles"] == ["Backend Developer", "Full Stack Developer"]
    assert body["profile_completeness"] > 0

    for payload in (
        {"primary_target_role": "Wizard"},
        {"github_url": "javascript:alert(1)"},
        {"phone": "not-a-phone"},
        {"preferred_learning_format": "telepathy"},
        {"current_semester": 99},
    ):
        res = client.put("/api/v1/students/me/profile", headers=headers, json=payload)
        assert res.status_code == 422, payload


def test_security_headers_and_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["database"] == "ok"
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"
    assert res.headers["x-request-id"]


def test_production_config_fails_fast():
    with pytest.raises(ValidationError):
        Settings(environment="production")
    ok = Settings(
        environment="production",
        database_url="postgresql+psycopg://u:p@db:5432/skillbridge",
        jwt_secret="x" * 40,
        cookie_secure=True,
        expose_dev_tokens=False,
        frontend_url="https://skillbridge.example.com",
        sandbox_mode="disabled",
        _env_file=None,
    )
    assert ok.environment == "production"
