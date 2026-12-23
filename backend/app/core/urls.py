"""Server-side validation for user-supplied URLs rendered as links.

Stored ``javascript:``/``data:`` URLs are stored XSS when the frontend
renders them into ``href`` attributes, so every URL field is validated
here at write time and re-checked at read time (rows stored before this
validation existed must not be emitted as clickable links).
"""

import re
from urllib.parse import urlparse

_CONTROL_OR_SPACE = re.compile(r"[\s\x00-\x1f\x7f]")


def validate_http_url(value: str | None) -> str | None:
    """Return the cleaned URL, None for empty input; raise ValueError if
    the value is not a plain http(s) URL with a host."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if _CONTROL_OR_SPACE.search(cleaned):
        raise ValueError("Enter a valid http(s) URL")
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError("Enter a valid http(s) URL")
    # Embedded credentials are a phishing vector and never legitimate here.
    if parsed.username or parsed.password:
        raise ValueError("Enter a valid http(s) URL without embedded credentials")
    if not parsed.hostname:
        raise ValueError("Enter a valid http(s) URL")
    return cleaned


def safe_http_url(value: str | None) -> str | None:
    """Read-side guard for legacy rows: emit only valid http(s) URLs."""
    try:
        return validate_http_url(value)
    except ValueError:
        return None
