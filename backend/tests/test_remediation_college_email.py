"""Regression: college-decision email must not block admin operations.

The decision email was sent synchronously inside the admin request —
the same blocking class as the auth SMTP hangs. It now runs as a
background task after the response; failure is delivery-logged and
never fails the decision or removes the in-app notification.
"""

import time

from fastapi import BackgroundTasks

import app.api.v1.ecosystem as eco_mod
from tests.conftest import auth_headers, register_student


class FailingEmail:
    def send_notification_email(self, **kwargs):
        raise OSError("smtp unreachable")


class SlowEmail:
    def __init__(self):
        self.sent = []

    def send_notification_email(self, **kwargs):
        time.sleep(2)
        self.sent.append(kwargs)


def _make_request(client, email, name):
    student = register_student(client, email=email)
    res = client.post(
        "/api/v1/college-requests",
        headers=auth_headers(student),
        json={"name": name, "city": "Pune", "state": "Maharashtra"},
    )
    assert res.status_code == 201, res.text
    return student, res.json()["id"]


def test_decision_email_queued_as_background_task():
    background = BackgroundTasks()
    eco_mod._queue_decision_email(
        background, to="s@example.com", subject="s", body="b"
    )
    assert len(background.tasks) == 1
    assert background.tasks[0].func is eco_mod._deliver_decision_email


def test_decision_succeeds_when_smtp_fails(client, admin_headers, monkeypatch):
    student, rid = _make_request(client, "decide-fail@example.com", "Fail Mail College")
    monkeypatch.setattr(eco_mod, "get_email_service", lambda: FailingEmail())
    res = client.post(
        f"/api/v1/admin/college-requests/{rid}/decide",
        headers=admin_headers,
        json={"approve": False, "reason": "Not verifiable"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "rejected"
    notes = client.get(
        "/api/v1/notifications", headers=auth_headers(student)
    ).json()["items"]
    assert any(n["kind"] == "college_request_rejected" for n in notes)


def test_decision_with_slow_smtp_still_completes_and_delivers_once(
    client, admin_headers, monkeypatch
):
    _, rid = _make_request(client, "decide-slow@example.com", "Slow Mail College")
    slow = SlowEmail()
    monkeypatch.setattr(eco_mod, "get_email_service", lambda: slow)
    res = client.post(
        f"/api/v1/admin/college-requests/{rid}/decide",
        headers=admin_headers,
        json={"approve": True},
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "approved"
    # Background task ran (TestClient drains it) and delivered exactly once.
    assert len(slow.sent) == 1
    assert slow.sent[0]["to"] == "decide-slow@example.com"
    assert slow.sent[0]["kind"] == "college_request_decision"
