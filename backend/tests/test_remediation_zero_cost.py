"""Regression: strict zero-cost architecture — no external AI call paths.

A config-gated OpenAI path remained in resume parsing and assistant RAG:
setting OPENAI_API_KEY would have sent student content to a paid API.
It is removed entirely; deterministic local engines are the only path,
and a stray OPENAI_API_KEY env var must not break startup (extra=ignore)
or trigger any network call.
"""

import pathlib
import urllib.request

from app.services.resume import parse_resume

APP_DIR = pathlib.Path(__file__).resolve().parent.parent / "app"


def test_no_openai_references_in_application_code():
    offenders = []
    for path in APP_DIR.rglob("*.py"):
        if path.name == "seed_data.py":
            continue  # taxonomy/resource data mentioning the API as a skill
        text = path.read_text().lower()
        if "openai" in text or "api.openai.com" in text:
            offenders.append(str(path.relative_to(APP_DIR)))
    assert offenders == []


def test_ai_service_module_removed():
    assert not (APP_DIR / "services" / "ai.py").exists()


def test_resume_parsing_makes_no_network_calls(monkeypatch):
    def boom(*args, **kwargs):  # pragma: no cover - must never be called
        raise AssertionError("external network call attempted")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    monkeypatch.setenv("OPENAI_API_KEY", "dummy-key-must-be-ignored")
    parsed = parse_resume(
        "Education\nBTech Computer Science\nExperience\n"
        "Built web applications using JavaScript and HTML for students."
    )
    assert parsed["parser"] == "local-deterministic"
    assert "JavaScript" in {s["skill"] for s in parsed["skills"]}


def test_ready_reports_local_ai(client):
    res = client.get("/ready")
    assert res.status_code == 200
    checks = res.json()["checks"]
    assert checks["ai"] == "local-deterministic"
    assert "openai" not in checks


def test_settings_ignore_stray_openai_env(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    monkeypatch.setenv("OPENAI_MODEL", "whatever")
    from app.core.config import Settings

    settings = Settings()  # must not raise
    assert not hasattr(settings, "openai_api_key")
