"""Regression: short/needs_ocr resumes must expose analysis=null, not {}.

The production UI crashed because an empty analysis object is truthy in JS
and the page mapped over analysis.checks (undefined).
"""

from tests.conftest import auth_headers, register_student
from tests.test_platform import make_pdf, upload

SHORT_TEXT = (
    "SkillBridge UI Audit Test Resume\n"
    "No experience with Python.\nNever used Docker or SQL.\n"
    "Currently learning React.\nInterested in learning Kubernetes.\n"
    "Built applications using JavaScript and HTML."
)


def test_short_resume_needs_ocr_analysis_is_null(client):
    headers = auth_headers(register_student(client))
    res = upload(client, headers, make_pdf(SHORT_TEXT), "audit-test-resume.pdf")
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "needs_ocr"
    assert body["analysis"] is None
    assert body["skills_mentioned"] == []
    detail = client.get(f"/api/v1/resumes/{body['id']}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["analysis"] is None
    listing = client.get("/api/v1/resumes", headers=headers)
    assert listing.status_code == 200
    assert listing.json()[0]["quality_score"] is None


def test_invalid_pdf_still_rejected(client):
    headers = auth_headers(register_student(client))
    bad = upload(client, headers, b"not a pdf at all", "resume.pdf")
    assert bad.status_code == 422
