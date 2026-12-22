"""Redis client construction: REDIS_URL (rediss:// TLS) with timeouts."""

import sys
import types

from app.core import permissions
from app.core.config import get_settings


def test_get_redis_uses_redis_url_with_timeouts(monkeypatch):
    captured = {}

    class FakeRedis:
        @staticmethod
        def from_url(url, **kwargs):
            captured["url"] = url
            captured.update(kwargs)
            return object()

    fake_module = types.SimpleNamespace(Redis=FakeRedis)
    monkeypatch.setitem(sys.modules, "redis", fake_module)
    monkeypatch.setattr(get_settings(), "redis_url", "rediss://default:placeholder@example.test:6379")
    monkeypatch.setattr(permissions, "_redis_client", None)
    permissions._get_redis()
    assert captured["url"].startswith("rediss://")
    assert captured["socket_connect_timeout"] == 2
    assert captured["socket_timeout"] == 2
    monkeypatch.setattr(permissions, "_redis_client", None)
