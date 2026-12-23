"""Fix Phase 1 item 9: migration drift (unique constraints/indexes/NOT NULL).

Runs Alembic against a disposable SQLite database: upgrade to the
pre-drift revision, insert duplicate rows + NULL JSON, upgrade to head
(dedupe must keep the earliest row), then `alembic check` must be clean
and a downgrade/upgrade cycle must succeed.
"""

import os
import sqlite3
import subprocess
import sys
import uuid
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def _alembic(db_path, *args):
    env = {
        **os.environ,
        "DATABASE_URL": f"sqlite:///{db_path}",
        "ENVIRONMENT": "development",
    }
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result


def test_drift_migration_dedupes_and_check_is_clean(tmp_path):
    db_path = tmp_path / "drift.db"
    _alembic(db_path, "upgrade", "f1a2b002")

    # Note: migrated DBs already have equivalent *unnamed* unique
    # constraints, so duplicate rows cannot be inserted here; the dedupe
    # helper itself is unit-tested below on a scratch table.
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO blocks (id, blocker_id, blocked_id, created_at, updated_at) VALUES (?,?,?,?,?)",
        (uuid.uuid4().hex, uuid.uuid4().hex, uuid.uuid4().hex, "2026-01-01", "2026-01-01"),
    )
    conn.execute(
        "INSERT INTO communities (id, slug, name, description, topic, is_official,"
        " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
        (uuid.uuid4().hex, "only-slug", "Only", "", "general", 0, "2026-01-01", "2026-01-01"),
    )
    # NULL JSON profile columns (pre-fix schema allowed them).
    user_id = uuid.uuid4().hex
    conn.execute(
        "INSERT INTO users (id, email, password_hash, full_name, role, is_active,"
        " is_email_verified, must_change_password, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            user_id,
            "drift@example.com",
            "x",
            "Drift",
            "student",
            1,
            0,
            0,
            "2026-01-01",
            "2026-01-01",
        ),
    )
    conn.execute(
        "INSERT INTO student_profiles (id, user_id, target_roles, secondary_target_roles,"
        " preferred_domains, achievements, certifications, learning_interests, visibility,"
        " is_public, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            uuid.uuid4().hex,
            user_id,
            "[]",
            "[]",
            "[]",
            None,
            None,
            None,
            None,
            1,
            "2026-01-01",
            "2026-01-01",
        ),
    )
    conn.commit()
    conn.close()

    _alembic(db_path, "upgrade", "head")

    conn = sqlite3.connect(db_path)
    assert conn.execute("SELECT COUNT(*) FROM blocks").fetchone()[0] == 1
    assert conn.execute("SELECT name FROM communities WHERE slug='only-slug'").fetchall() == [("Only",)]
    profile = conn.execute(
        "SELECT achievements, certifications, learning_interests, visibility FROM student_profiles"
    ).fetchone()
    assert profile == ("[]", "[]", "[]", "{}"), profile
    conn.close()

    # No remaining drift between models and migrated schema.
    _alembic(db_path, "check")
    # Downgrade/upgrade cycle for the drift migration.
    _alembic(db_path, "downgrade", "-1")
    _alembic(db_path, "upgrade", "head")
    _alembic(db_path, "check")


def test_dedupe_helper_keeps_earliest():
    """_dedupe deletes later duplicates, keeping the earliest row."""
    import importlib.util

    import sqlalchemy as sa

    spec = importlib.util.spec_from_file_location(
        "drift_migration",
        BACKEND / "migrations" / "versions" / "f1a2b003_unique_constraints_drift.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = sa.create_engine("sqlite://")
    with engine.begin() as bind:
        bind.execute(
            sa.text(
                "CREATE TABLE scratch (id TEXT, a TEXT, b TEXT, created_at TEXT)"
            )
        )
        bind.execute(
            sa.text("INSERT INTO scratch VALUES ('keep','x','y','2026-01-01')")
        )
        bind.execute(
            sa.text("INSERT INTO scratch VALUES ('dupe','x','y','2026-01-02')")
        )
        bind.execute(
            sa.text("INSERT INTO scratch VALUES ('other','x','z','2026-01-03')")
        )
        module._dedupe(bind, "scratch", ["a", "b"])
        rows = bind.execute(sa.text("SELECT id FROM scratch ORDER BY id")).fetchall()
    assert rows == [("keep",), ("other",)]
