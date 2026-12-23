"""Platform admin operations: college approval, suspension, reports,
announcements, role matrix, bootstrap safety."""

import pytest

from app.db.session import SessionLocal
from app.models.entities import Role
from app.services import core as svc
from tests.conftest import auth_headers, register_student


def _staff_headers(client, admin_headers, email, role):
    res = client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={
            "email": email,
            "password": "GranitePeak88!",
            "full_name": "Staff User",
            "role": role,
        },
    )
    assert res.status_code == 201, res.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "GranitePeak88!"})
    assert login.status_code == 200, login.text
    # Staff-created accounts must change the temporary password first.
    changed = client.post(
        "/api/v1/auth/change-password",
        headers=auth_headers(login.json()),
        json={"current_password": "GranitePeak88!", "new_password": "WillowStream66!"},
    )
    assert changed.status_code == 200, changed.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "WillowStream66!"})
    assert login.status_code == 200, login.text
    return auth_headers(login.json())


def test_college_request_full_workflow(client, admin_headers):
    student = register_student(client, email="req1@example.com")
    h = auth_headers(student)
    res = client.post(
        "/api/v1/college-requests",
        headers=h,
        json={
            "name": "Delta Institute",
            "city": "Surat",
            "state": "Gujarat",
            "website_url": "https://delta.example.edu",
        },
    )
    assert res.status_code == 201, res.text
    rid = res.json()["id"]
    # Duplicate pending request blocked (normalised).
    dupe = client.post(
        "/api/v1/college-requests",
        headers=h,
        json={"name": "Delta  Institute!", "city": "surat", "state": "Gujarat"},
    )
    assert dupe.status_code == 409
    # Invalid website rejected.
    bad = client.post(
        "/api/v1/college-requests",
        headers=h,
        json={"name": "Epsilon College", "website_url": "javascript:alert(1)"},
    )
    assert bad.status_code == 422
    # Submission notification exists.
    notes = client.get("/api/v1/notifications", headers=h).json()["items"]
    assert any(n["kind"] == "college_request_submitted" for n in notes)
    # Admin queue with filter/search/pagination + requester info.
    queue = client.get("/api/v1/admin/college-requests?status=pending&q=delta", headers=admin_headers).json()
    assert queue["total"] == 1
    assert queue["items"][0]["requested_by_email"] == "req1@example.com"
    # Reject without reason -> 422; with reason -> rejected + notified.
    assert (
        client.post(
            f"/api/v1/admin/college-requests/{rid}/decide",
            headers=admin_headers,
            json={"approve": False},
        ).status_code
        == 422
    )
    res = client.post(
        f"/api/v1/admin/college-requests/{rid}/decide",
        headers=admin_headers,
        json={"approve": False, "reason": "Website does not match the college"},
    )
    assert res.json()["status"] == "rejected"
    assert res.json()["decision_reason"] == "Website does not match the college"
    assert res.json()["reviewed_at"]
    mine = client.get("/api/v1/college-requests/mine", headers=h).json()
    assert mine[0]["decision_reason"] == "Website does not match the college"
    notes = client.get("/api/v1/notifications", headers=h).json()["items"]
    assert any(n["kind"] == "college_request_rejected" and "Website" in n["body"] for n in notes)
    # Already reviewed -> 409.
    assert (
        client.post(
            f"/api/v1/admin/college-requests/{rid}/decide",
            headers=admin_headers,
            json={"approve": True},
        ).status_code
        == 409
    )


def test_college_approval_duplicate_links_existing(client, admin_headers):
    # Existing college created directly.
    res = client.post(
        "/api/v1/institutions",
        headers=admin_headers,
        json={"name": "Zeta College", "code": "ZETA", "city": "Indore", "state": "MP"},
    )
    assert res.status_code == 201, res.text
    student = register_student(client, email="req2@example.com")
    h = auth_headers(student)
    # Same name+city is already in directory -> 409 at submission.
    assert (
        client.post(
            "/api/v1/college-requests",
            headers=h,
            json={"name": "Zeta College", "city": "Indore", "state": "MP"},
        ).status_code
        == 409
    )
    # Different city, same name: allowed (not incorrectly merged).
    res = client.post(
        "/api/v1/college-requests",
        headers=h,
        json={"name": "Zeta College", "city": "Bhopal", "state": "MP"},
    )
    assert res.status_code == 201, res.text
    rid = res.json()["id"]
    res = client.post(
        f"/api/v1/admin/college-requests/{rid}/decide",
        headers=admin_headers,
        json={"approve": True},
    )
    assert res.json()["status"] == "approved"
    found = client.get("/api/v1/colleges", params={"q": "zeta"}).json()
    assert len(found) == 2  # two distinct institutions, not merged


def test_role_matrix_admin_endpoints(client, admin_headers):
    student = register_student(client, email="matrix-s@example.com")
    hs = auth_headers(student)
    officer = _staff_headers(client, admin_headers, "officer@example.com", "placement_officer")
    college_admin = _staff_headers(client, admin_headers, "cadmin@example.com", "college_admin")
    for headers in (hs, officer, college_admin):
        assert client.get("/api/v1/admin/college-requests", headers=headers).status_code == 403
        assert client.get("/api/v1/admin/reports", headers=headers).status_code == 403
        assert client.get("/api/v1/admin/overview", headers=headers).status_code == 403
        assert client.get("/api/v1/admin/system", headers=headers).status_code == 403
        assert (
            client.post(
                "/api/v1/admin/announcements",
                headers=headers,
                json={"title": "Hi there", "body": "Nope"},
            ).status_code
            == 403
        )
    assert client.get("/api/v1/admin/overview", headers=admin_headers).status_code == 200
    # Self-promotion via profile update is impossible (no role field accepted).
    res = client.put("/api/v1/students/me/profile", headers=hs, json={"role": "platform_admin"})
    assert res.status_code in (200, 422)
    me = client.get("/api/v1/auth/me", headers=hs).json()
    assert me["role"] == "student"


def test_user_suspension_and_reactivation(client, admin_headers):
    student = register_student(client, email="suspend@example.com", password="GranitePeak88!")
    h = auth_headers(student)
    users = client.get("/api/v1/admin/users?search=suspend@example.com", headers=admin_headers).json()
    uid = users["items"][0]["id"]
    # Reason required.
    assert (
        client.patch(
            f"/api/v1/admin/users/{uid}/status",
            headers=admin_headers,
            json={"is_active": False},
        ).status_code
        == 422
    )
    res = client.patch(
        f"/api/v1/admin/users/{uid}/status",
        headers=admin_headers,
        json={"is_active": False, "reason": "Abuse reports"},
    )
    assert res.json()["is_active"] is False
    # Existing token and login both blocked.
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401
    assert client.post(
        "/api/v1/auth/login",
        json={"email": "suspend@example.com", "password": "GranitePeak88!"},
    ).status_code in (401, 403)
    res = client.patch(
        f"/api/v1/admin/users/{uid}/status",
        headers=admin_headers,
        json={"is_active": True},
    )
    assert res.json()["is_active"] is True
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "suspend@example.com", "password": "GranitePeak88!"},
        ).status_code
        == 200
    )


def test_reports_announcements_and_assign_staff(client, admin_headers):
    a = register_student(client, email="rep-a@example.com", name="Reporter A")
    b = register_student(client, email="rep-b@example.com", name="Reported B")
    ha = auth_headers(a)
    # Report nonexistent target -> 404; valid report; duplicate returns same.
    assert (
        client.post(
            "/api/v1/reports",
            headers=ha,
            json={
                "target_type": "user",
                "target_id": "00000000-0000-0000-0000-000000000001",
                "reason": "spam",
            },
        ).status_code
        == 404
    )
    target_id = client.get("/api/v1/auth/me", headers=auth_headers(b)).json()["id"]
    r1 = client.post(
        "/api/v1/reports",
        headers=ha,
        json={"target_type": "user", "target_id": target_id, "reason": "spam messages"},
    )
    assert r1.status_code == 201
    r2 = client.post(
        "/api/v1/reports",
        headers=ha,
        json={"target_type": "user", "target_id": target_id, "reason": "spam again"},
    )
    assert r2.json().get("duplicate") is True
    queue = client.get("/api/v1/admin/reports?status=open", headers=admin_headers).json()
    assert queue["total"] == 1
    rid = queue["items"][0]["id"]
    res = client.post(
        f"/api/v1/admin/reports/{rid}/decide",
        headers=admin_headers,
        json={"status": "actioned", "note": "Warned the user"},
    )
    assert res.json()["status"] == "actioned"
    notes = client.get("/api/v1/notifications", headers=ha).json()["items"]
    assert any(n["kind"] == "report_resolved" for n in notes)
    # Announcement reaches students.
    res = client.post(
        "/api/v1/admin/announcements",
        headers=admin_headers,
        json={"title": "Maintenance Sunday", "body": "Brief downtime", "audience": "students"},
    )
    assert res.status_code == 201, res.text
    anns = client.get("/api/v1/announcements", headers=ha).json()
    assert any(x["title"] == "Maintenance Sunday" for x in anns)
    # Assign existing user as placement officer.
    inst = client.post(
        "/api/v1/institutions",
        headers=admin_headers,
        json={"name": "Assign College", "code": "ASSIGN"},
    ).json()
    res = client.post(
        f"/api/v1/institutions/{inst['id']}/staff/assign",
        headers=admin_headers,
        json={"email": "rep-b@example.com", "role": "placement_officer"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["role"] == "placement_officer"


def test_bootstrap_refuses_second_admin(client, admin_headers, monkeypatch):
    import scripts.seed_admin as seed

    monkeypatch.setenv("SEED_ADMIN_EMAIL", "second-admin@example.com")
    monkeypatch.setenv("SEED_ADMIN_PASSWORD", "GranitePeak88!Long")
    monkeypatch.delenv("SEED_ADMIN_ALLOW_ADDITIONAL", raising=False)
    with pytest.raises(SystemExit, match="already exists"):
        seed.main()
    # Existing non-admin email never silently promoted.
    register_student(client, email="plain@example.com")
    monkeypatch.setenv("SEED_ADMIN_EMAIL", "plain@example.com")
    monkeypatch.setenv("SEED_ADMIN_ALLOW_ADDITIONAL", "true")
    with pytest.raises(SystemExit, match="non-admin"):
        seed.main()
    db = SessionLocal()
    try:
        assert svc.get_user_by_email(db, "plain@example.com").role == Role.student
    finally:
        db.close()


def test_assessment_finish_requires_most_questions(client, admin_headers):
    student = register_student(client, email="farm@example.com")
    h = auth_headers(student)
    attempt = client.post(
        "/api/v1/assessments/attempts",
        headers=h,
        json={"category": "Python", "total_questions": 5},
    ).json()
    nxt = client.get(f"/api/v1/assessments/attempts/{attempt['id']}/next", headers=h).json()
    q = nxt["question"]
    res = client.post(
        f"/api/v1/assessments/attempts/{attempt['id']}/answers",
        headers=h,
        json={"question_id": q["id"], "answer": q["options"][0] if q.get("options") else "x"},
    )
    assert res.status_code == 200, res.text
    assert "explanation" not in res.json()["feedback"]  # withheld until complete
    finish = client.post(f"/api/v1/assessments/attempts/{attempt['id']}/finish", headers=h, json={})
    assert finish.status_code == 422  # 1/5 cannot farm verified proficiency


def test_unverified_claimant_hidden_from_staff_list(client, admin_headers):
    inst = client.post(
        "/api/v1/institutions",
        headers=admin_headers,
        json={"name": "Hidden College", "code": "HIDDEN"},
    ).json()
    student = register_student(client, email="claimant@example.com")
    h = auth_headers(student)
    assert client.post(f"/api/v1/colleges/{inst['id']}/select", headers=h, json={}).status_code == 200
    officer = _staff_headers(client, admin_headers, "hidden-officer@example.com", "placement_officer")
    # Assign officer to institution via admin assign endpoint.
    res = client.post(
        f"/api/v1/institutions/{inst['id']}/staff/assign",
        headers=admin_headers,
        json={"email": "hidden-officer@example.com", "role": "placement_officer"},
    )
    assert res.status_code in (200, 409), res.text
    listed = client.get("/api/v1/students", headers=officer).json()
    emails = [i["email"] for i in listed["items"]]
    assert "claimant@example.com" not in emails


def test_production_requires_sandbox_disabled():
    from pydantic import ValidationError

    from app.core.config import Settings

    with pytest.raises(ValidationError, match="SANDBOX_MODE"):
        Settings(
            environment="production",
            database_url="postgresql+psycopg://u:p@host:5432/db",
            jwt_secret="x" * 40,
            cookie_secure=True,
            expose_dev_tokens=False,
            frontend_url="https://skillbridge-ai-flax-zeta.vercel.app",
            sandbox_mode="local",
            _env_file=None,
        )


def test_block_enforcement_and_private_group_invite(client, admin_headers):
    a = register_student(client, email="block-a@example.com", name="Block A")
    b = register_student(client, email="block-b@example.com", name="Block B")
    ha, hb = auth_headers(a), auth_headers(b)
    a_id = client.get("/api/v1/auth/me", headers=ha).json()["id"]
    b_id = client.get("/api/v1/auth/me", headers=hb).json()["id"]
    # connect
    conn = client.post(f"/api/v1/connections/{b_id}", headers=ha, json={}).json()
    client.post(f"/api/v1/connections/{conn['id']}/respond", headers=hb, json={"approve": True})
    client.post(f"/api/v1/follows/{b_id}", headers=ha, json={})
    # private group + invite + accept
    group = client.post(
        "/api/v1/study-groups",
        headers=ha,
        json={"name": "Private DSA", "topic": "DSA", "is_public": False},
    ).json()
    assert client.get(f"/api/v1/study-groups/{group['id']}", headers=hb).status_code == 404
    assert (
        client.post(f"/api/v1/study-groups/{group['id']}/accept-invite", headers=hb, json={}).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/study-groups/{group['id']}/invite", headers=ha, json={"user_id": b_id}
        ).status_code
        == 200
    )
    accepted = client.post(f"/api/v1/study-groups/{group['id']}/accept-invite", headers=hb, json={})
    assert accepted.status_code == 200 and accepted.json()["is_member"] is True
    # DM pagination fields
    client.post(f"/api/v1/messages/{b_id}", headers=ha, json={"body": "hello"})
    hist = client.get(f"/api/v1/messages/{b_id}?limit=1&offset=0", headers=ha).json()
    assert hist["total"] >= 1 and "has_more" in hist
    # block: conversation list hides, profile hidden, messaging blocked
    assert client.post(f"/api/v1/blocks/{b_id}", headers=ha, json={}).status_code == 200
    convs = client.get("/api/v1/messages/conversations", headers=ha).json()
    assert all((i["student"] or {}).get("user_id") != b_id for i in convs["items"])
    assert client.post(f"/api/v1/messages/{b_id}", headers=ha, json={"body": "again"}).status_code in (
        403,
        404,
    )
    assert client.get(f"/api/v1/students/{b_id}/public-profile", headers=ha).status_code == 404
    assert a_id != b_id
