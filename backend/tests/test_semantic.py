"""Phase 1 zero-cost semantic resume/JD matching."""

from app.services.resume import (
    analyse_resume,
    compare_resume_to_job,
    parse_job_description,
    parse_resume,
)
from app.services.semantic import SemanticMatcher, find_synonym_skills

RESUME = """Jane Doe
jane@example.com
Summary
Backend developer building web services.
Experience
- Built backend services with FastAPI and PostgreSQL for 5000 users
- Containerised deployments and automated testing pipelines
Projects
- Chatbot using natural language processing and vector search
Education
B.Tech Computer Science 2026
Skills
Python, FastAPI, PostgreSQL, Docker
"""


def _report(jd_text):
    parsed = parse_resume(RESUME)
    return compare_resume_to_job(parsed, analyse_resume(RESUME, parsed), parse_job_description(jd_text))


def test_related_skills_credit_semantic_coverage():
    report = _report("Backend Engineer\nRequired: REST APIs, SQL, Python.\n")
    assert report["engine"] == "local-semantic-tfidf"
    assert report["required_skill_coverage_percent"] == 33  # exact only
    assert report["semantic_required_coverage_percent"] > 80
    by_skill = {e["skill"]: e for e in report["match_explanations"]}
    assert by_skill["REST APIs"]["match_type"] == "related_skill"
    assert by_skill["REST APIs"]["via"] == "FastAPI"
    assert by_skill["SQL"]["via"] == "PostgreSQL"
    assert by_skill["Python"]["match_type"] == "exact"
    assert all(e["evidence"] for e in report["match_explanations"])


def test_synonym_phrases_in_jd_and_resume():
    job = parse_job_description(
        "Role\nRequired: experience building web services and relational databases.\n"
    )
    assert "REST APIs" in job["required_skills"]
    assert "SQL" in job["required_skills"]
    assert find_synonym_skills("built web services") == {"REST APIs": "web services"}


def test_unrelated_skills_do_not_false_match():
    report = _report("Role\nRequired: Cybersecurity, Computer Vision, Azure.\n")
    assert report["semantic_required_coverage_percent"] == 0
    assert all(e["match_type"] == "missing" for e in report["match_explanations"])


def test_missing_evidence_and_required_vs_preferred():
    report = _report("Role\nRequired: Python, Kubernetes.\nPreferred: Docker, React.\n")
    by_skill = {e["skill"]: e for e in report["match_explanations"]}
    assert by_skill["Python"]["kind"] == "required"
    assert by_skill["React"]["kind"] == "preferred"
    assert by_skill["React"]["strength"] == 0.0
    assert by_skill["Kubernetes"]["strength"] == 0.5  # related via Docker
    assert report["semantic_preferred_coverage_percent"] == 50


def test_semantic_match_never_verifies_proficiency():
    parsed = parse_resume(RESUME)
    assert all(s["evidence_type"] == "RESUME_MENTIONED" for s in parsed["skills"])
    report = SemanticMatcher().match_requirements(parsed, ["REST APIs"], [])
    assert "not verified proficiency" in report["semantic_note"]


def test_semantic_failure_falls_back_to_deterministic(monkeypatch):
    import app.services.resume as resume_svc

    class Boom:
        def match_requirements(self, *a):
            raise RuntimeError("boom")

    monkeypatch.setattr(resume_svc, "SemanticMatcher", Boom)
    report = _report("Required: Python, FastAPI, SQL, Docker")
    assert report["engine"] == "local-deterministic-fallback"
    assert report["required_skill_coverage_percent"] == 75
    assert report["semantic_required_coverage_percent"] == 75
