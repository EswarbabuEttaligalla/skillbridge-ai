"""Fix Phase 1 item 1: stored-XSS URL validation + security headers."""

import json
from pathlib import Path

from tests.conftest import auth_headers, register_student

BAD_URLS = [
    "javascript:alert(1)",
    "JaVaScRiPt:alert(1)",
    "data:text/html,<script>alert(1)</script>",
    "vbscript:msgbox(1)",
    "//evil.example.com/x",
    "https:evil.example.com",
    "http://exa mple.com",
    "https://user:pass@evil.example.com/",
    "ftp://example.com/file",
]


def _student(client, email="url-student@example.com"):
    return auth_headers(register_student(client, email=email))


def test_collab_project_github_url_validated(client):
    h = _student(client)
    for bad in BAD_URLS:
        res = client.post(
            "/api/v1/collab-projects",
            headers=h,
            json={
                "title": "URL test project",
                "description": "A project used to verify URL validation rules.",
                "github_url": bad,
            },
        )
        assert res.status_code == 422, (bad, res.text)
    ok = client.post(
        "/api/v1/collab-projects",
        headers=h,
        json={
            "title": "URL test project",
            "description": "A project used to verify URL validation rules.",
            "github_url": "https://github.com/example/project",
        },
    )
    assert ok.status_code == 201, ok.text
    pid = ok.json()["id"]
    bad_patch = client.patch(
        f"/api/v1/collab-projects/{pid}", headers=h, json={"github_url": "javascript:alert(1)"}
    )
    assert bad_patch.status_code == 422


def test_student_project_github_url_validated(client):
    h = _student(client, "url-proj@example.com")
    projects = client.get("/api/v1/projects/recommendations", headers=h).json()["projects"]
    assert projects
    pid = projects[0]["id"]
    for bad in ("javascript:alert(1)", "https://", "http://a b.com"):
        res = client.put(f"/api/v1/projects/{pid}/mine", headers=h, json={"github_url": bad})
        assert res.status_code == 422, (bad, res.text)


def test_study_resources_and_meeting_url_validated(client):
    h = _student(client, "url-study@example.com")
    bad = client.post(
        "/api/v1/study-groups",
        headers=h,
        json={"name": "URL group", "topic": "Python", "resources": ["javascript:alert(1)"]},
    )
    assert bad.status_code == 422, bad.text
    ok = client.post(
        "/api/v1/study-groups",
        headers=h,
        json={"name": "URL group", "topic": "Python", "resources": ["https://docs.python.org/3/"]},
    )
    assert ok.status_code == 201, ok.text
    gid = ok.json()["id"]
    bad_session = client.post(
        f"/api/v1/study-groups/{gid}/sessions",
        headers=h,
        json={
            "title": "Weekly sync",
            "scheduled_at": "2027-01-01T10:00:00Z",
            "meeting_url": "javascript:alert(1)",
        },
    )
    assert bad_session.status_code == 422, bad_session.text


def test_event_external_url_validated(client):
    h = _student(client, "url-event@example.com")
    payload = {
        "title": "URL validation hackathon",
        "description": "An event used to verify external URL validation rules.",
        "category": "hackathon",
        "starts_at": "2027-02-01T09:00:00Z",
        "external_url": "javascript:alert(1)",
    }
    assert client.post("/api/v1/events", headers=h, json=payload).status_code == 422
    payload["external_url"] = "https://example.com/hackathon"
    assert client.post("/api/v1/events", headers=h, json=payload).status_code == 201


def test_legacy_stored_bad_url_not_rendered_in_output(client):
    """Rows stored before validation must not be emitted as clickable URLs."""
    from app.db.session import SessionLocal
    from app.models.ecosystem import CollabProject
    from app.models.entities import User

    h = _student(client, "url-legacy@example.com")
    db = SessionLocal()
    user = db.query(User).filter_by(email="url-legacy@example.com").one()
    db.add(
        CollabProject(
            owner_id=user.id,
            title="Legacy project",
            description="Created before URL validation existed in the API.",
            github_url="javascript:alert(1)",
        )
    )
    db.commit()
    db.close()
    rows = client.get("/api/v1/collab-projects", headers=h).json()
    legacy = next(r for r in rows if r["title"] == "Legacy project")
    assert legacy["github_url"] is None


def test_backend_security_headers(client):
    res = client.get("/health")
    assert res.status_code == 200
    csp = res.headers.get("content-security-policy", "")
    assert "default-src 'none'" in csp
    assert "frame-ancestors 'none'" in csp
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("referrer-policy")
    assert res.headers.get("x-frame-options") == "DENY"


def test_frontend_header_configs():
    root = Path(__file__).resolve().parents[2]
    vercel = json.loads((root / "frontend" / "vercel.json").read_text())
    headers = {}
    for entry in vercel.get("headers", []):
        for item in entry.get("headers", []):
            headers[item["key"].lower()] = item["value"]
    assert "default-src 'self'" in headers["content-security-policy"]
    assert "frame-ancestors 'none'" in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"]
    nginx = (root / "frontend" / "nginx.conf").read_text()
    assert "Content-Security-Policy" in nginx
    assert "X-Content-Type-Options" in nginx
    assert "Referrer-Policy" in nginx
    assert "X-Frame-Options" in nginx
