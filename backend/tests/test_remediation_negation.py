"""Remediation: negated/aspirational/learning resume mentions are not evidence."""

from app.services.resume import (
    analyse_resume,
    compare_resume_to_job,
    find_non_evidenced_skills,
    find_skills,
    parse_job_description,
    parse_resume,
)

NEGATED = (
    "No experience with Python. Never used Docker or SQL. "
    "Currently learning React. Interested in learning Kubernetes. "
    "Built web apps with JavaScript and HTML."
)


def test_negated_aspirational_learning_not_evidenced():
    skills = {s["skill"] for s in find_skills(NEGATED)}
    assert skills == {"JavaScript", "HTML"}
    excluded = {e["skill"]: e["context"] for e in find_non_evidenced_skills(NEGATED)}
    assert excluded["Python"] == "negated"
    assert excluded["Docker"] == "negated"
    assert excluded["SQL"] == "negated"
    assert excluded["React"] == "learning"
    assert excluded["Kubernetes"] == "aspirational"


def test_negated_resume_coverage_not_inflated():
    parsed = parse_resume(NEGATED)
    job = parse_job_description("Required: Python, Docker, SQL, JavaScript")
    result = compare_resume_to_job(parsed, analyse_resume(NEGATED, parsed), job)
    assert result["required_skill_coverage_percent"] == 25
    assert result["semantic_required_coverage_percent"] == 25
    assert result["matched_required_skills"] == ["JavaScript"]


def test_positive_mentions_still_evidenced():
    text = "Built APIs with Python and FastAPI. Machine learning models with PyTorch."
    skills = {s["skill"] for s in find_skills(text)}
    assert {"Python", "FastAPI", "Machine Learning", "PyTorch"} <= skills


def test_job_description_detection_unaffected():
    job = parse_job_description("No experience required. We use Python and Docker daily.")
    assert "Python" in job["required_skills"] and "Docker" in job["required_skills"]
