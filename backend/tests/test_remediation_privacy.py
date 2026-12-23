"""Remediation adversarial tests: Phase 6 block/visibility enforcement."""

from app.db.session import SessionLocal
from app.models.entities import StudentProfile, User
from app.models.platform import EvidenceType
from app.services.catalogue import ensure_catalogue, record_evidence
from tests.conftest import auth_headers, register_student


def _user_id(email):
    db = SessionLocal()
    uid = str(db.query(User).filter_by(email=email).one().id)
    db.close()
    return uid


def _make_answerer(email, *, skills_visible=True, active=True):
    db = SessionLocal()
    ensure_catalogue(db)
    user = db.query(User).filter_by(email=email).one()
    profile = db.query(StudentProfile).filter_by(user_id=user.id).one()
    profile.is_public = True
    profile.visibility = {"skills": skills_visible}
    user.is_active = active
    record_evidence(db, user.id, "SQL", EvidenceType.assessment_verified, 8.0)
    db.commit()
    db.close()


def _post_question(client, headers, title="How to optimise SQL database queries?"):
    comms = client.get("/api/v1/communities", headers=headers).json()
    cid = comms[0]["id"]
    client.post(f"/api/v1/communities/{cid}/join", json={}, headers=headers)
    res = client.post(
        f"/api/v1/communities/{cid}/posts",
        json={
            "kind": "question",
            "title": title,
            "body": "relational database queries slow",
            "tags": ["SQL"],
        },
        headers=headers,
    )
    assert res.status_code in (200, 201), res.text
    return res.json()


def test_blocked_author_hidden_from_unanswered_and_duplicates(client):
    me = auth_headers(register_student(client, email="me@example.com"))
    author = auth_headers(register_student(client, email="author@example.com", name="Author"))
    _post_question(client, author)
    # Visible before block.
    intel = client.get("/api/v1/community-intelligence", headers=me).json()
    assert any("optimise SQL" in q["title"] for q in intel["unanswered_questions"])
    # I block the author -> hidden from unanswered and duplicates.
    assert client.post(f"/api/v1/blocks/{_user_id('author@example.com')}", headers=me).status_code in (
        200,
        201,
    )
    intel = client.get("/api/v1/community-intelligence", headers=me).json()
    assert not any("optimise SQL" in q["title"] for q in intel["unanswered_questions"])
    dup = client.post(
        "/api/v1/communities/suggest-tags",
        json={"title": "How to optimise SQL database queries?", "body": "relational database queries slow"},
        headers=me,
    ).json()
    assert dup["possible_duplicates"] == []


def test_block_reverse_direction_also_hides(client):
    me = auth_headers(register_student(client, email="me2@example.com"))
    author = auth_headers(register_student(client, email="author2@example.com", name="Author2"))
    _post_question(client, author)
    # Author blocks me -> their content hidden from me too.
    client.post(f"/api/v1/blocks/{_user_id('me2@example.com')}", headers=author)
    intel = client.get("/api/v1/community-intelligence", headers=me).json()
    assert not any("optimise SQL" in q["title"] for q in intel["unanswered_questions"])


def test_answerers_respect_visibility_block_and_active(client):
    me = auth_headers(register_student(client, email="me3@example.com"))
    asker = auth_headers(register_student(client, email="asker@example.com", name="Asker"))
    _post_question(client, asker)
    register_student(client, email="visible@example.com", name="Visible")
    register_student(client, email="skillhidden@example.com", name="SkillHidden")
    register_student(client, email="blockedans@example.com", name="BlockedAns")
    register_student(client, email="inactive@example.com", name="Inactive")
    _make_answerer("visible@example.com")
    _make_answerer("skillhidden@example.com", skills_visible=False)
    _make_answerer("blockedans@example.com")
    _make_answerer("inactive@example.com", active=False)
    client.post(f"/api/v1/blocks/{_user_id('blockedans@example.com')}", headers=me)
    intel = client.get("/api/v1/community-intelligence", headers=me).json()
    names = [a["name"] for a in intel["knowledgeable_answerers"]]
    assert "Visible" in names
    assert "SkillHidden" not in names, "skills-visibility off must hide verified skills"
    assert "BlockedAns" not in names
    assert "Inactive" not in names


def test_team_recommendations_owner_only(client):
    owner = auth_headers(register_student(client, email="owner@example.com"))
    other = auth_headers(register_student(client, email="other@example.com"))
    created = client.post(
        "/api/v1/collab-projects",
        json={
            "title": "AI study app",
            "description": "Build a study planner with backend APIs",
            "technologies": ["Python"],
            "required_skills": ["Python", "SQL"],
            "roles_needed": ["Backend developer"],
        },
        headers=owner,
    )
    assert created.status_code == 201, created.text
    pid = created.json()["id"]
    res = client.get(f"/api/v1/collab-projects/{pid}/team-recommendations", headers=owner)
    assert res.status_code == 200, res.text
    assert res.json()["project"]["id"] == pid
    assert client.get(f"/api/v1/collab-projects/{pid}/team-recommendations", headers=other).status_code == 404
