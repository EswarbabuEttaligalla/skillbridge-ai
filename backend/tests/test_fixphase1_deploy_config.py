"""Fix Phase 1 item 12: docker-compose / scripts / env-example defaults."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_compose_defaults_are_safe_and_zero_cost():
    compose = (ROOT / "docker-compose.yml").read_text()
    assert "OPENAI" not in compose
    # Sandbox (untrusted code execution) disabled by default everywhere.
    assert compose.count("SANDBOX_MODE: ${SANDBOX_MODE:-disabled}") == 2
    # Frontend is served on :8080 by compose; defaults must point there.
    assert "FRONTEND_URL: ${FRONTEND_URL:-http://localhost:8080}" in compose
    assert "CORS_ORIGINS: ${CORS_ORIGINS:-http://localhost:8080}" in compose


def test_restore_script_does_not_echo_database_url():
    script = (ROOT / "scripts" / "restore.sh").read_text()
    for line in script.splitlines():
        if line.strip().startswith("echo"):
            assert "DATABASE_URL" not in line, line


def test_env_example_has_no_openai():
    env_example = (ROOT / "backend" / ".env.example").read_text()
    assert "OPENAI" not in env_example
    assert "SANDBOX_MODE=disabled" in env_example
