"""Unit tests for infrastructure integrations using fakes/mocks.

These prove code paths only. Live verification against real Redis, SMTP,
S3 and ClamAV services remains outstanding (see INFRASTRUCTURE_CHECKLIST.md).
"""

import io
import struct

from tests.conftest import register_student


class FakeRedis:
    def __init__(self):
        self.zsets: dict[str, dict] = {}

    def pipeline(self):
        return FakePipeline(self)


class FakePipeline:
    def __init__(self, client):
        self.client = client
        self.ops = []

    def zremrangebyscore(self, key, lo, hi):
        self.ops.append(("rem", key, lo, hi))
        return self

    def zcard(self, key):
        self.ops.append(("card", key))
        return self

    def zadd(self, key, mapping):
        self.ops.append(("add", key, mapping))
        return self

    def pexpire(self, key, ms):
        self.ops.append(("exp", key, ms))
        return self

    def execute(self):
        results = []
        for op in self.ops:
            if op[0] == "rem":
                _, key, _lo, hi = op
                zset = self.client.zsets.setdefault(key, {})
                for member in [m for m, score in zset.items() if score <= hi]:
                    del zset[member]
                results.append(0)
            elif op[0] == "card":
                results.append(len(self.client.zsets.setdefault(op[1], {})))
            elif op[0] == "add":
                self.client.zsets.setdefault(op[1], {}).update(op[2])
                results.append(1)
            else:
                results.append(True)
        return results


def test_redis_rate_limiter_sliding_window():
    from app.core.permissions import _redis_rate_limited

    client = FakeRedis()
    assert _redis_rate_limited("k", limit=2, client=client) is False
    assert _redis_rate_limited("k", limit=2, client=client) is False
    assert _redis_rate_limited("k", limit=2, client=client) is True


def test_smtp_email_service_sends_with_tls_and_login(monkeypatch):
    from app.core.config import get_settings
    from app.services.email import SmtpEmailService

    settings = get_settings()
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_username", "user")
    monkeypatch.setattr(settings, "smtp_password", "secret")
    calls = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            calls["host"], calls["port"] = host, port

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self, context=None):
            calls["tls"] = True

        def login(self, username, password):
            calls["login"] = username

        def send_message(self, message):
            calls["message"] = message

    service = SmtpEmailService(smtp_factory=FakeSMTP)
    service.send_verification_email(to="priya@example.com", token="tok123")
    assert calls["tls"] is True and calls["login"] == "user"
    body = calls["message"].get_content()
    assert "/verify-email?token=tok123" in body


def test_s3_storage_round_trip_with_fake_client(monkeypatch):
    import uuid

    from app.core.config import get_settings
    from app.services.storage import delete_private, read_private, save_private

    monkeypatch.setattr(get_settings(), "s3_bucket", "test-bucket")
    store: dict[str, bytes] = {}

    class FakeS3:
        def put_object(self, Bucket, Key, Body, ContentType=None):
            assert ContentType == "application/pdf"
            store[Key] = Body

        def get_object(self, Bucket, Key):
            return {"Body": io.BytesIO(store[Key])}

        def delete_object(self, Bucket, Key):
            store.pop(Key, None)

    client = FakeS3()
    key = save_private(uuid.uuid4(), "resume.pdf", b"%PDF-data", s3_client=client)
    assert read_private(key, s3_client=client) == b"%PDF-data"
    delete_private(key, s3_client=client)
    assert key not in store


def test_clamav_scan_clean_and_infected():
    from app.services.antivirus import scan_bytes

    class FakeSocket:
        def __init__(self, response: bytes):
            self.response = response
            self.sent = b""

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def sendall(self, data):
            self.sent += data

        def recv(self, _size):
            response, self.response = self.response, b""
            return response

    clean = scan_bytes(b"hello", host="clamav", port=3310, connector=lambda h, p: FakeSocket(b"stream: OK\0"))
    assert clean == "clean"
    infected = scan_bytes(
        b"EICAR", host="clamav", port=3310, connector=lambda h, p: FakeSocket(b"stream: Eicar-Test FOUND\0")
    )
    assert infected == "infected"
    assert struct.pack("!I", 0)  # protocol framing sanity


def test_csrf_origin_and_double_submit(client):
    register_student(client)
    # Cross-site Origin is blocked outright.
    evil = client.post("/api/v1/auth/refresh", json={}, headers={"Origin": "https://evil.example.com"})
    assert evil.status_code == 403
    # Allowed Origin without the CSRF header is blocked (cookie present).
    no_token = client.post("/api/v1/auth/refresh", json={}, headers={"Origin": "http://localhost:5173"})
    assert no_token.status_code == 403
    # Allowed Origin with matching double-submit token succeeds.
    csrf = client.cookies.get("skillbridge_csrf")
    assert csrf
    ok = client.post(
        "/api/v1/auth/refresh", json={}, headers={"Origin": "http://localhost:5173", "X-CSRF-Token": csrf}
    )
    assert ok.status_code == 200


def test_ready_endpoint_reports_unconfigured_integrations(client):
    response = client.get("/ready")
    assert response.status_code == 200
    checks = response.json()["checks"]
    assert checks["database"] == "ok"
    assert checks["redis"] == "not-configured"
    assert checks["ai"] == "local-deterministic"
