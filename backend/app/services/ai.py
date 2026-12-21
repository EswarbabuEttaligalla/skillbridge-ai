"""AI provider abstraction.

Deterministic local engines are the default and are what tests exercise.
When OPENAI_API_KEY is configured, structured extraction / feedback can be
delegated to OpenAI with validated JSON outputs, timeouts and fallbacks —
model output is always validated before use and never sets scores directly.
"""

import json
import logging
import urllib.error
import urllib.request

from app.core.config import get_settings

logger = logging.getLogger("skillbridge.ai")
PROMPT_VERSION = "2026-12-21.v1"


def openai_configured() -> bool:
    return bool(get_settings().openai_api_key)


def openai_json(system: str, user: str, timeout: float = 20.0) -> dict | None:
    """Call OpenAI chat completions expecting a JSON object; None on any failure."""
    settings = get_settings()
    if not settings.openai_api_key:
        return None
    payload = json.dumps(
        {
            "model": settings.openai_model,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system + f" (prompt {PROMPT_VERSION})"},
                {"role": "user", "content": user[:12000]},
            ],
            "temperature": 0.2,
        }
    ).encode()
    request = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=payload,
        headers={"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read())
        content = body["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        return parsed if isinstance(parsed, dict) else None
    except (urllib.error.URLError, KeyError, ValueError, TimeoutError) as exc:
        logger.warning("OpenAI call failed, falling back to local engine: %s", type(exc).__name__)
        return None
