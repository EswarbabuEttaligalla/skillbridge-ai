"""Regression tests for confirmed audit findings (local fixes, uncommitted).

1. remove_staff must reject a platform_admin target.
2. Institution-scoped communities enforce verified institution scope.
3. Resume extracted text is capped before parse; upload/reprocess rate-limited.
4. Assessment next_question/finish_attempt honour expires_at.
5. SMTP STARTTLS uses a verified TLS context; ENVIRONMENT is normalised.
"""

import ssl
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.db.session import SessionLocal
from app.models.ecosystem import CommunityMember
from app.models.entities import InstitutionMembership, Role, User
from app.models.platform import AssessmentAttempt
from app.services import core as svc
from app.services.resume import MAX_EXTRACTED_TEXT_CHARS, extract_docx, parse_resume
from tests.conftest import auth_headers, register_student
from tests.test_platform import RESUME_TEXT, make_docx, make_pdf, upload
from tests.test_rbac_isolation import make_institution, make_staff


def test_remove_staff_rejects_platform_admin_target(client, admin_headers):
    inst = make_institution(client, admin_headers, "AUDIT-STAFF")
    college_admin = make_staff(
        client, admin_headers, inst["id"], "cadmin@audit.example.com", role="college_admin"
    )
    db = SessionLocal()
    platform_admin = db.query(User).filter_by(email="admin@skillbridge.example.com").one()
    other_admin = svc.create_user(
        db,
        email="other-admin@audit.example.com",
        password="GranitePeak88!",
        full_name="Other Admin",
        role=Role.platform_admin,
    )
    for admin in (platform_admin, other_admin):
        db.add(
            InstitutionMembership(
                user_id=admin.id,
                institution_id=uuid.UUID(inst["id"]),
                role_in_institution=admin.role,
                affiliation_status="verified",
            )
        )
    db.commit()
    platform_admin_id, other_admin_id = platform_admin.id, other_admin.id
    db.close()

    # Neither a college admin nor another platform admin may remove one.
    for headers, target_id in (
        (college_admin, platform_admin_id),
        (admin_headers, other_admin_id),
    ):
        res = client.delete(f"/api/v1/institutions/{inst['id']}/staff/{target_id}", headers=headers)
        assert res.status_code == 403, res.text

    db = SessionLocal()
    for target_id in (platform_admin_id, other_admin_id):
        assert db.get(User, target_id).is_active is True
        assert (
            db.query(InstitutionMembership)
            .filter_by(user_id=target_id, institution_id=uuid.UUID(inst["id"]))
            .count()
            == 1
        )
    db.close()


def test_institution_scoped_community_scope_enforced(client, admin_headers):
    inst_a = make_institution(client, admin_headers, "AUDIT-A")
    inst_b = make_institution(client, admin_headers, "AUDIT-B")
    insider = register_student(
        client, email="insider@audit.example.com", name="Insider", institution_code=inst_a["join_code"]
    )
    peer = register_student(
        client, email="peer@audit.example.com", name="Peer", institution_code=inst_a["join_code"]
    )
    outsider_b = register_student(
        client, email="outsider-b@audit.example.com", name="Outsider B", institution_code=inst_b["join_code"]
    )
    outsider = register_student(client, email="outsider@audit.example.com", name="Outsider")
    h_in, h_peer = auth_headers(insider), auth_headers(peer)
    h_out_b, h_out = auth_headers(outsider_b), auth_headers(outsider)

    scoped = client.post(
        "/api/v1/communities",
        headers=h_in,
        json={"name": "Audit Scoped Community", "institution_id": inst_a["id"]},
    )
    assert scoped.status_code == 201, scoped.text
    scoped_id = scoped.json()["id"]
    post = client.post(
        f"/api/v1/communities/{scoped_id}/posts",
        headers=h_in,
        json={"title": "Scoped post title", "body": "Scoped post body for insiders."},
    )
    assert post.status_code == 201, post.text
    post_id = post.json()["id"]

    # Pre-existing community membership must not bypass institution scope.
    db = SessionLocal()
    db.add(CommunityMember(community_id=uuid.UUID(scoped_id), user_id=uuid.UUID(outsider["user"]["id"])))
    db.commit()
    db.close()

    for headers in (h_out, h_out_b):
        listed = client.get("/api/v1/communities", headers=headers)
        assert listed.status_code == 200
        assert scoped_id not in {c["id"] for c in listed.json()}
        assert client.get(f"/api/v1/communities/{scoped_id}", headers=headers).status_code == 404
        assert client.get(f"/api/v1/communities/{scoped_id}/posts", headers=headers).status_code == 404
        join = client.post(f"/api/v1/communities/{scoped_id}/join", headers=headers, json={})
        assert join.status_code == 404
        assert (
            client.post(
                f"/api/v1/communities/{scoped_id}/posts",
                headers=headers,
                json={"title": "Outsider post title", "body": "Outsider post body."},
            ).status_code
            == 404
        )
        assert client.get(f"/api/v1/posts/{post_id}", headers=headers).status_code == 404

    # Verified insiders retain full access.
    assert scoped_id in {c["id"] for c in client.get("/api/v1/communities", headers=h_peer).json()}
    assert client.get(f"/api/v1/communities/{scoped_id}", headers=h_peer).status_code == 200
    assert client.post(f"/api/v1/communities/{scoped_id}/join", headers=h_peer, json={}).status_code == 200
    assert client.get(f"/api/v1/communities/{scoped_id}/posts", headers=h_peer).status_code == 200
    assert (
        client.post(
            f"/api/v1/communities/{scoped_id}/posts",
            headers=h_peer,
            json={"title": "Peer post title", "body": "Peer post body."},
        ).status_code
        == 201
    )

    # Non-scoped communities are unaffected for outsiders.
    open_community = client.post(
        "/api/v1/communities", headers=h_in, json={"name": "Audit Open Community"}
    ).json()
    assert client.get(f"/api/v1/communities/{open_community['id']}", headers=h_out).status_code == 200
    join = client.post(f"/api/v1/communities/{open_community['id']}/join", headers=h_out, json={})
    assert join.status_code == 200
    assert (
        client.post(
            f"/api/v1/communities/{open_community['id']}/posts",
            headers=h_out,
            json={"title": "Open post title", "body": "Open post body."},
        ).status_code
        == 201
    )


def test_resume_extracted_text_capped_before_parse():
    text, _pages = extract_docx(make_docx("word " * 60_000))  # ~300k chars
    assert len(text) <= MAX_EXTRACTED_TEXT_CHARS

    parsed = parse_resume("Python developer\n" + "x " * 150_000 + "\nKubernetes")
    skills = {s["skill"] for s in parsed["skills"]}
    assert "Python" in skills
    assert "Kubernetes" not in skills  # beyond the cap: never parsed


def test_resume_upload_and_reprocess_rate_limited_per_user(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "resume_rate_limit_per_minute", 2)
    headers = auth_headers(register_student(client, email="resume-limit@audit.example.com"))
    res = upload(client, headers, make_pdf(RESUME_TEXT), "resume.pdf")
    assert res.status_code == 201, res.text
    resume_id = res.json()["id"]
    # Reprocess shares the same per-user bucket as upload.
    assert client.post(f"/api/v1/resumes/{resume_id}/reprocess", headers=headers).status_code == 200
    assert upload(client, headers, make_pdf(RESUME_TEXT), "resume2.pdf").status_code == 429
    # Another user is unaffected.
    other = auth_headers(register_student(client, email="resume-other@audit.example.com"))
    assert upload(client, other, make_pdf(RESUME_TEXT), "resume.pdf").status_code == 201


def _start_attempt(client, headers, category="Python"):
    res = client.post(
        "/api/v1/assessments/attempts", headers=headers, json={"category": category, "total_questions": 5}
    )
    assert res.status_code == 201, res.text
    return res.json()


def _answer(client, headers, attempt_id):
    nxt = client.get(f"/api/v1/assessments/attempts/{attempt_id}/next", headers=headers).json()
    question = nxt["question"]
    assert question is not None, nxt
    res = client.post(
        f"/api/v1/assessments/attempts/{attempt_id}/answers",
        headers=headers,
        json={
            "question_id": question["id"],
            "answer": question["options"][0] if question.get("options") else "index",
        },
    )
    assert res.status_code == 200, res.text


def _expire(attempt_id):
    db = SessionLocal()
    attempt = db.get(AssessmentAttempt, uuid.UUID(attempt_id))
    attempt.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    db.close()


def test_assessment_expiry_blocks_next_and_finish(client):
    headers = auth_headers(register_student(client, email="expiry@audit.example.com"))

    attempt = _start_attempt(client, headers)
    _expire(attempt["id"])
    nxt = client.get(f"/api/v1/assessments/attempts/{attempt['id']}/next", headers=headers)
    assert nxt.status_code == 200, nxt.text
    assert nxt.json()["question"] is None
    assert nxt.json()["attempt"]["status"] == "expired"

    # Even with >=80% answered, an expired attempt cannot be finished
    # (and therefore grants no verified proficiency).
    attempt2 = _start_attempt(client, headers)
    for _ in range(4):
        _answer(client, headers, attempt2["id"])
    _expire(attempt2["id"])
    finish = client.post(f"/api/v1/assessments/attempts/{attempt2['id']}/finish", headers=headers)
    assert finish.status_code == 422, finish.text
    listed = {a["id"]: a for a in client.get("/api/v1/assessments/attempts", headers=headers).json()}
    assert listed[attempt2["id"]]["status"] == "expired"
    assert listed[attempt2["id"]]["score_percent"] is None


def test_smtp_starttls_uses_verified_context(monkeypatch):
    from app.services.email import SmtpEmailService

    settings = get_settings()
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_username", "user")
    monkeypatch.setattr(settings, "smtp_password", "secret")
    calls = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self, context=None):
            calls["context"] = context

        def login(self, username, password):
            pass

        def send_message(self, message):
            pass

    SmtpEmailService(smtp_factory=FakeSMTP).send_verification_email(
        to="student@example.com", token="test-token"
    )
    context = calls["context"]
    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True


def test_environment_normalised_before_production_checks():
    with pytest.raises(ValidationError):
        Settings(environment=" Production ", _env_file=None)
    ok = Settings(
        environment="PRODUCTION",
        database_url="postgresql+psycopg://user:pass@host:5432/skillbridge",
        jwt_secret="x" * 40,
        cookie_secure=True,
        expose_dev_tokens=False,
        frontend_url="https://skillbridge.example.com",
        sandbox_mode="disabled",
        _env_file=None,
    )
    assert ok.environment == "production"
    assert Settings(environment=" Development ", _env_file=None).environment == "development"


def test_assessment_finish_rejects_cherry_picked_subset(client):
    headers = auth_headers(register_student(client, email="cherry@audit.example.com"))
    attempt = _start_attempt(client, headers)
    for _ in range(4):  # 4/5 = 80%: previously finishable
        _answer(client, headers, attempt["id"])
    finish = client.post(f"/api/v1/assessments/attempts/{attempt['id']}/finish", headers=headers)
    assert finish.status_code == 422, finish.text
    _answer(client, headers, attempt["id"])  # complete attempt
    finish = client.post(f"/api/v1/assessments/attempts/{attempt['id']}/finish", headers=headers)
    assert finish.status_code == 200, finish.text
    assert finish.json()["status"] == "completed"
