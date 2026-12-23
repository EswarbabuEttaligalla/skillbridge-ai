"""Fix Phase 1 item 5: evidence provenance + resume-evidence revocation."""

import uuid

from app.db.session import SessionLocal
from app.models.entities import User
from app.models.platform import EvidenceType, Resume, StudentSkill
from app.services.catalogue import record_evidence
from tests.conftest import auth_headers, register_student


def _user_id(email):
    db = SessionLocal()
    uid = db.query(User).filter_by(email=email).one().id
    db.close()
    return uid


def test_lower_proficiency_does_not_overwrite_provenance(client):
    register_student(client, email="evidence@example.com")
    uid = _user_id("evidence@example.com")
    db = SessionLocal()
    row = record_evidence(
        db,
        uid,
        "Python",
        EvidenceType.assessment_verified,
        8.0,
        source_ref="assessment:strong",
        evidence={"attempt": "strong"},
        confidence=0.95,
    )
    db.commit()
    # A weaker later signal must not replace proficiency or provenance.
    row = record_evidence(
        db,
        uid,
        "Python",
        EvidenceType.assessment_verified,
        4.0,
        source_ref="assessment:weak",
        evidence={"attempt": "weak"},
        confidence=0.8,
    )
    db.commit()
    assert row.proficiency == 8.0
    assert row.source_ref == "assessment:strong"
    assert row.evidence == {"attempt": "strong"}
    assert row.confidence == 0.95
    # Equal proficiency (newer) refreshes provenance.
    row = record_evidence(
        db,
        uid,
        "Python",
        EvidenceType.assessment_verified,
        8.0,
        source_ref="assessment:equal-newer",
        evidence={"attempt": "equal"},
        confidence=0.9,
    )
    db.commit()
    assert row.source_ref == "assessment:equal-newer"
    assert row.confidence == 0.9
    # Improvement replaces everything.
    row = record_evidence(
        db,
        uid,
        "Python",
        EvidenceType.assessment_verified,
        9.0,
        source_ref="assessment:best",
        evidence={"attempt": "best"},
        confidence=0.95,
    )
    db.commit()
    assert row.proficiency == 9.0 and row.source_ref == "assessment:best"
    db.close()


def _make_resume(db, uid, skills, *, is_active):
    resume = Resume(
        user_id=uid,
        filename="resume.pdf",
        content_type="application/pdf",
        size_bytes=100,
        storage_key=f"test/{uuid.uuid4()}.pdf",
        sha256="x" * 64,
        status="processed",
        is_active=is_active,
        extraction={
            "skills": [
                {"skill": s, "confidence": 0.8, "evidence_snippet": s, "matched_as": s} for s in skills
            ]
        },
        analysis={"skills_mentioned": skills},
    )
    db.add(resume)
    db.flush()
    for skill in skills:
        record_evidence(
            db,
            uid,
            skill,
            EvidenceType.resume_mentioned,
            proficiency=4.0,
            confidence=0.8,
            source_ref=f"resume:{resume.id}",
            evidence={"snippet": skill},
        )
    db.commit()
    return resume.id


def _resume_evidence(uid):
    db = SessionLocal()
    rows = (
        db.query(StudentSkill)
        .filter_by(user_id=uid, evidence_type=EvidenceType.resume_mentioned)
        .all()
    )
    out = [(r.source_ref, r.proficiency) for r in rows]
    db.close()
    return out


def test_resume_delete_revokes_sole_evidence(client):
    h = auth_headers(register_student(client, email="resume-del@example.com"))
    uid = _user_id("resume-del@example.com")
    db = SessionLocal()
    rid = _make_resume(db, uid, ["Python"], is_active=True)
    db.close()
    assert len(_resume_evidence(uid)) == 1
    res = client.delete(f"/api/v1/resumes/{rid}", headers=h)
    assert res.status_code == 204, res.text
    assert _resume_evidence(uid) == []


def test_resume_delete_keeps_evidence_from_other_resume(client):
    h = auth_headers(register_student(client, email="resume-keep@example.com"))
    uid = _user_id("resume-keep@example.com")
    db = SessionLocal()
    first = _make_resume(db, uid, ["Python"], is_active=True)
    second = _make_resume(db, uid, ["Python"], is_active=False)
    db.close()
    # Evidence currently points at the second (equal proficiency, newer).
    res = client.delete(f"/api/v1/resumes/{second}", headers=h)
    assert res.status_code == 204, res.text
    rows = _resume_evidence(uid)
    assert len(rows) == 1
    assert rows[0][0] == f"resume:{first}"


def test_resume_deactivate_revokes_unbacked_evidence(client):
    h = auth_headers(register_student(client, email="resume-deact@example.com"))
    uid = _user_id("resume-deact@example.com")
    db = SessionLocal()
    _make_resume(db, uid, ["Python"], is_active=True)
    other = _make_resume(db, uid, ["SQL"], is_active=False)
    db.close()
    assert len(_resume_evidence(uid)) == 2
    # Activating the SQL resume deactivates the Python one: Python evidence
    # (backed by no other resume) is revoked, SQL evidence remains.
    res = client.post(f"/api/v1/resumes/{other}/activate", headers=h)
    assert res.status_code == 200, res.text
    rows = _resume_evidence(uid)
    assert len(rows) == 1
    assert rows[0][0] == f"resume:{other}"
