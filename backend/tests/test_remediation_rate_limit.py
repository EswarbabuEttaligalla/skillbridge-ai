"""Remediation: AI endpoint rate limiting (per-user, safe fallback)."""

from app.core import permissions
from app.core.config import get_settings
from tests.conftest import auth_headers, register_student


def test_ai_rate_limit_per_user_isolation(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_rate_limit_per_minute", 3)
    permissions._hits.clear()
    me = auth_headers(register_student(client, email="rl-me@example.com"))
    other = auth_headers(register_student(client, email="rl-other@example.com"))
    for _ in range(3):
        assert client.get("/api/v1/assistant/mentor", headers=me).status_code == 200
    assert client.get("/api/v1/assistant/mentor", headers=me).status_code == 429
    # Another student is unaffected.
    assert client.get("/api/v1/assistant/mentor", headers=other).status_code == 200
    permissions._hits.clear()


def test_mentor_history_item_cap(client):
    me = auth_headers(register_student(client, email="rl-hist@example.com"))
    res = client.post(
        "/api/v1/assistant/mentor/ask",
        json={"question": "What are my gaps?", "history": ["x" * 1001]},
        headers=me,
    )
    assert res.status_code == 422


def test_mentor_ask_local_engine_with_citations(client):
    me = auth_headers(register_student(client, email="rl-mentor@example.com"))
    res = client.post(
        "/api/v1/assistant/mentor/ask",
        json={"question": "What skills am I missing for my target role?"},
        headers=me,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["engine"] == "local-deterministic-nlp"
    assert isinstance(body["citations"], list)
