"""Phase 4 complementary teammate matching evaluation."""

from app.db.session import SessionLocal
from app.models.entities import StudentProfile, User
from app.models.platform import EvidenceType
from app.services.catalogue import ensure_catalogue, record_evidence
from tests.conftest import auth_headers, register_student


def _make_public(email, verified_skill=None):
    db = SessionLocal()
    ensure_catalogue(db)
    user = db.query(User).filter_by(email=email).one()
    profile = db.query(StudentProfile).filter_by(user_id=user.id).one()
    profile.is_public = True
    profile.availability = "Open to project collaboration"
    profile.learning_interests = ["AI"]
    if verified_skill:
        record_evidence(db, user.id, verified_skill, EvidenceType.assessment_verified, 8.0)
    db.commit()
    db.close()


def test_teammates_complementary_and_privacy(client):
    me = auth_headers(register_student(client, email="me@example.com"))
    register_student(client, email="dev@example.com", name="Dev")
    register_student(client, email="hidden@example.com", name="Hidden")
    _make_public("dev@example.com", verified_skill="Python")
    # hidden stays private even with verified skill
    db = SessionLocal()
    ensure_catalogue(db)
    hidden = db.query(User).filter_by(email="hidden@example.com").one()
    db.query(StudentProfile).filter_by(user_id=hidden.id).one().is_public = False
    record_evidence(db, hidden.id, "Python", EvidenceType.assessment_verified, 9.0)
    db.commit()
    db.close()
    res = client.get("/api/v1/discover/teammates?needed=Python", headers=me)
    assert res.status_code == 200, res.text
    names = [t["name"] for t in res.json()["teammates"]]
    assert "Dev" in names and "Hidden" not in names
    dev = next(t for t in res.json()["teammates"] if t["name"] == "Dev")
    assert "Python" in dev["complementary_verified_skills"]
    assert dev["reasons"] and "email" not in str(dev).lower()
