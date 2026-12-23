"""Fix Phase 1 item 2: staff creation/assignment privilege parity."""

from app.db.session import SessionLocal
from app.models.entities import User
from tests.conftest import auth_headers, register_student
from tests.test_rbac_isolation import make_institution, make_staff


def test_college_admin_cannot_create_college_admin(client, admin_headers):
    inst = make_institution(client, admin_headers, "STAFF-A")
    college_admin = make_staff(
        client, admin_headers, inst["id"], "cadmin@staff-a.example.com", role="college_admin"
    )
    # Creating another college_admin: platform_admin only (parity with
    # assign/remove). Creating a placement_officer stays allowed.
    denied = client.post(
        f"/api/v1/institutions/{inst['id']}/staff",
        headers=college_admin,
        json={
            "email": "peer-admin@staff-a.example.com",
            "password": "CedarBridge55!",
            "full_name": "Peer Admin",
            "role": "college_admin",
        },
    )
    assert denied.status_code == 403, denied.text
    ok = client.post(
        f"/api/v1/institutions/{inst['id']}/staff",
        headers=college_admin,
        json={
            "email": "officer@staff-a.example.com",
            "password": "CedarBridge55!",
            "full_name": "Officer",
            "role": "placement_officer",
        },
    )
    assert ok.status_code == 201, ok.text
    # Platform admin can still create a college_admin.
    ok2 = client.post(
        f"/api/v1/institutions/{inst['id']}/staff",
        headers=admin_headers,
        json={
            "email": "second-admin@staff-a.example.com",
            "password": "CedarBridge55!",
            "full_name": "Second Admin",
            "role": "college_admin",
        },
    )
    assert ok2.status_code == 201, ok2.text


def test_assign_rejects_deactivated_and_other_institution(client, admin_headers):
    inst_a = make_institution(client, admin_headers, "ASSIGN-A")
    inst_b = make_institution(client, admin_headers, "ASSIGN-B")

    # Student verified at institution B cannot be conscripted into A.
    register_student(
        client, email="student-b@example.com", name="Student B", institution_code=inst_b["join_code"]
    )
    res = client.post(
        f"/api/v1/institutions/{inst_a['id']}/staff/assign",
        headers=admin_headers,
        json={"email": "student-b@example.com", "role": "placement_officer"},
    )
    assert res.status_code == 409, res.text

    # Deactivated account cannot be reactivated via assign.
    register_student(client, email="deactivated@example.com", name="Deactivated")
    db = SessionLocal()
    user = db.query(User).filter_by(email="deactivated@example.com").one()
    user.is_active = False
    db.commit()
    db.close()
    res = client.post(
        f"/api/v1/institutions/{inst_a['id']}/staff/assign",
        headers=admin_headers,
        json={"email": "deactivated@example.com", "role": "placement_officer"},
    )
    assert res.status_code == 422, res.text
    db = SessionLocal()
    user = db.query(User).filter_by(email="deactivated@example.com").one()
    assert user.is_active is False and user.role.value == "student"
    db.close()

    # Platform admin account cannot be reassigned (pre-existing rule kept).
    res = client.post(
        f"/api/v1/institutions/{inst_a['id']}/staff/assign",
        headers=admin_headers,
        json={"email": "admin@skillbridge.example.com", "role": "placement_officer"},
    )
    assert res.status_code == 422, res.text


def test_assign_revokes_refresh_tokens_on_role_change(client, admin_headers):
    inst = make_institution(client, admin_headers, "ASSIGN-C")
    tokens = register_student(
        client, email="promote-me@example.com", password="GranitePeak88!", name="Promote Me"
    )
    headers = auth_headers(tokens)
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    res = client.post(
        f"/api/v1/institutions/{inst['id']}/staff/assign",
        headers=admin_headers,
        json={"email": "promote-me@example.com", "role": "placement_officer"},
    )
    assert res.status_code == 200, res.text
    # The pre-promotion refresh cookie must no longer mint sessions.
    refresh = client.post("/api/v1/auth/refresh", json={})
    assert refresh.status_code == 401, refresh.text
    # Fresh login works and carries the new role.
    login = client.post(
        "/api/v1/auth/login", json={"email": "promote-me@example.com", "password": "GranitePeak88!"}
    )
    assert login.status_code == 200
    assert login.json()["user"]["role"] == "placement_officer"
