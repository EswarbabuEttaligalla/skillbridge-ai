"""f1a2b003 legacy-constraint replacement (PostgreSQL alembic check fix).

Unit tests cover legacy selection for all 14 auto-named constraints.
The PostgreSQL integration test runs when SKILLBRIDGE_TEST_POSTGRES_URL
is set (CI provides it): legacy DB -> upgrade -> no legacy constraints,
named constraints present, duplicates rejected, `alembic check` clean,
downgrade restores legacy, re-upgrade clean. Fresh-DB head upgrade is
covered by the CI migration step plus the SQLite drift test.
"""

import importlib.util
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]


def _load_migration():
    spec = importlib.util.spec_from_file_location(
        "drift_migration",
        BACKEND / "migrations" / "versions" / "f1a2b003_unique_constraints_drift.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_all_14_legacy_constraints_selected_for_drop():
    module = _load_migration()
    assert len(module.LEGACY_UNIQUE_CONSTRAINTS) == 14
    for table, legacy_name, columns in module.LEGACY_UNIQUE_CONSTRAINTS:
        existing = [{"name": legacy_name, "column_names": columns}]
        assert module._legacy_to_drop(existing, table) == [legacy_name]


def test_named_replacements_and_unrelated_constraints_kept():
    module = _load_migration()
    existing = [
        {"name": "uq_block_pair", "column_names": ["blocker_id", "blocked_id"]},
        {"name": "some_other_key", "column_names": ["created_at"]},
        {"name": None, "column_names": ["blocker_id", "blocked_id"]},
    ]
    assert module._legacy_to_drop(existing, "blocks") == []
    # Renamed/truncated legacy constraint matched by columns.
    renamed = [{"name": "blocks_blocker_blocked_key1", "column_names": ["blocker_id", "blocked_id"]}]
    assert module._legacy_to_drop(renamed, "blocks") == ["blocks_blocker_blocked_key1"]


def _alembic(url, *args):
    env = {**os.environ, "DATABASE_URL": url, "ENVIRONMENT": "development"}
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


@pytest.mark.skipif(
    not os.environ.get("SKILLBRIDGE_TEST_POSTGRES_URL"),
    reason="PostgreSQL integration: set SKILLBRIDGE_TEST_POSTGRES_URL (CI does)",
)
def test_postgres_legacy_upgrade_downgrade_and_check():
    import sqlalchemy as sa

    base_url = os.environ["SKILLBRIDGE_TEST_POSTGRES_URL"]
    schema = f"migtest_{uuid.uuid4().hex[:12]}"
    admin = sa.create_engine(base_url)
    with admin.begin() as conn:
        conn.execute(sa.text(f'CREATE SCHEMA "{schema}"'))
    sep = "&" if "?" in base_url else "?"
    url = f"{base_url}{sep}options=-csearch_path%3D{schema}"
    module = _load_migration()
    try:
        # Legacy state: pre-f1a2b003 schema has auto-named constraints.
        _alembic(url, "upgrade", "f1a2b002")
        engine = sa.create_engine(url)
        with engine.connect() as conn:
            legacy = {
                c["name"]
                for table, _n, _cols in module.LEGACY_UNIQUE_CONSTRAINTS
                for c in sa.inspect(conn).get_unique_constraints(table)
            }
        assert {n for _t, n, _c in module.LEGACY_UNIQUE_CONSTRAINTS} <= legacy

        _alembic(url, "upgrade", "head")
        with engine.connect() as conn:
            inspector = sa.inspect(conn)
            remaining = {
                c["name"]
                for table, _n, _cols in module.LEGACY_UNIQUE_CONSTRAINTS
                for c in inspector.get_unique_constraints(table)
            }
            named = {
                c["name"]
                for table, _n, _cols in module.UNIQUE_CONSTRAINTS
                for c in inspector.get_unique_constraints(table)
            }
        assert not ({n for _t, n, _c in module.LEGACY_UNIQUE_CONSTRAINTS} & remaining)
        assert {n for _t, n, _c in module.UNIQUE_CONSTRAINTS} <= named
        _alembic(url, "check")  # schema matches models

        # Duplicate prevention still enforced (unique index on slug).
        insert = sa.text(
            "INSERT INTO communities (id, slug, name, description, topic, is_official,"
            " created_at, updated_at) VALUES (:id, 'dupe-slug', 'A', '', 'general',"
            " false, now(), now())"
        )
        with engine.begin() as conn:
            conn.execute(insert, {"id": uuid.uuid4()})
        with pytest.raises(sa.exc.IntegrityError), engine.begin() as conn:
            conn.execute(insert, {"id": uuid.uuid4()})

        # Downgrade restores legacy constraints; re-upgrade is clean.
        _alembic(url, "downgrade", "-1")
        with engine.connect() as conn:
            restored = {
                c["name"]
                for table, _n, _cols in module.LEGACY_UNIQUE_CONSTRAINTS
                for c in sa.inspect(conn).get_unique_constraints(table)
            }
        assert {n for _t, n, _c in module.LEGACY_UNIQUE_CONSTRAINTS} <= restored
        _alembic(url, "upgrade", "head")
        _alembic(url, "check")
        engine.dispose()
    finally:
        with admin.begin() as conn:
            conn.execute(sa.text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()
