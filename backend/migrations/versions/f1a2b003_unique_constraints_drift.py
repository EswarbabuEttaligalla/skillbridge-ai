"""Align migrated schema with models (drift found by `alembic check`).

Adds the 12 named unique constraints, 4 unique indexes and 1 missing
index declared in the models but never migrated under those names
(the ecosystem migrations created equivalent *unnamed* unique
constraints, which already prevent duplicates in migrated databases;
deduplication below therefore normally deletes nothing, and protects
any environment where those constraints are absent), and makes 4 JSON profile
columns NOT NULL. Duplicate rows are deduplicated first (earliest
created_at wins; child rows are repointed to the keeper where a delete
would otherwise cascade). Downgrade drops the constraints/indexes and
restores nullability; deduplication is not reversible.
"""

import sqlalchemy as sa
from alembic import op

revision = "f1a2b003"
down_revision = "f1a2b002"
branch_labels = None
depends_on = None

# (table, constraint name, columns)
UNIQUE_CONSTRAINTS = [
    ("blocks", "uq_block_pair", ["blocker_id", "blocked_id"]),
    ("bookmarks", "uq_bookmark", ["post_id", "user_id"]),
    ("community_members", "uq_community_member", ["community_id", "user_id"]),
    ("connections", "uq_connection_pair", ["pair_key"]),
    ("direct_conversations", "uq_dm_pair", ["pair_key"]),
    ("event_registrations", "uq_event_registration", ["event_id", "user_id"]),
    ("follows", "uq_follow_pair", ["follower_id", "followee_id"]),
    ("post_votes", "uq_post_vote", ["post_id", "user_id"]),
    ("project_applications", "uq_project_application", ["project_id", "applicant_id"]),
    ("project_members", "uq_project_member", ["project_id", "user_id"]),
    ("saved_events", "uq_saved_event", ["event_id", "user_id"]),
    ("study_group_members", "uq_study_group_member", ["group_id", "user_id"]),
]

# (index name, table, column) that must become unique
UNIQUE_INDEXES = [
    ("ix_communities_slug", "communities", "slug"),
    ("ix_connections_pair_key", "connections", "pair_key"),
    ("ix_direct_conversations_pair_key", "direct_conversations", "pair_key"),
    ("ix_notification_preferences_user_id", "notification_preferences", "user_id"),
]

# Legacy auto-named unique constraints created by earlier migrations
# (unnamed in migration code; PostgreSQL assigned these names). They are
# equivalent to the named constraints / unique indexes above and must be
# dropped, otherwise `alembic check` reports them as removed-constraint
# drift and duplicate unique indexes accumulate. (table, legacy name, cols)
LEGACY_UNIQUE_CONSTRAINTS = [
    ("blocks", "blocks_blocker_id_blocked_id_key", ["blocker_id", "blocked_id"]),
    ("bookmarks", "bookmarks_post_id_user_id_key", ["post_id", "user_id"]),
    ("communities", "communities_slug_key", ["slug"]),
    (
        "community_members",
        "community_members_community_id_user_id_key",
        ["community_id", "user_id"],
    ),
    ("connections", "connections_pair_key_key", ["pair_key"]),
    ("direct_conversations", "direct_conversations_pair_key_key", ["pair_key"]),
    (
        "event_registrations",
        "event_registrations_event_id_user_id_key",
        ["event_id", "user_id"],
    ),
    ("follows", "follows_follower_id_followee_id_key", ["follower_id", "followee_id"]),
    ("notification_preferences", "notification_preferences_user_id_key", ["user_id"]),
    ("post_votes", "post_votes_post_id_user_id_key", ["post_id", "user_id"]),
    (
        "project_applications",
        "project_applications_project_id_applicant_id_key",
        ["project_id", "applicant_id"],
    ),
    (
        "project_members",
        "project_members_project_id_user_id_key",
        ["project_id", "user_id"],
    ),
    ("saved_events", "saved_events_event_id_user_id_key", ["event_id", "user_id"]),
    (
        "study_group_members",
        "study_group_members_group_id_user_id_key",
        ["group_id", "user_id"],
    ),
]

# (column, backfill JSON literal)
NOT_NULL_JSON = [
    ("achievements", "[]"),
    ("certifications", "[]"),
    ("learning_interests", "[]"),
    ("visibility", "{}"),
]


def _dedupe(bind, table: str, columns: list[str], repoint=None) -> None:
    """Delete duplicate rows for ``columns``, keeping the earliest.

    ``repoint(bind, keeper_id, dupe_id)`` runs before each delete for
    tables whose children must move to the keeper instead of cascading.
    """
    cols = ", ".join(columns)
    rows = bind.execute(
        sa.text(f"SELECT id, {cols} FROM {table} ORDER BY created_at ASC, id ASC")  # noqa: S608
    ).fetchall()
    seen: dict[tuple, object] = {}
    for row in rows:
        key = tuple(str(v) for v in row[1:])
        if key not in seen:
            seen[key] = row[0]
            continue
        if repoint is not None:
            repoint(bind, seen[key], row[0])
        bind.execute(sa.text(f"DELETE FROM {table} WHERE id = :id"), {"id": row[0]})  # noqa: S608


def _repoint_conversation(bind, keeper_id, dupe_id) -> None:
    bind.execute(
        sa.text("UPDATE direct_messages SET conversation_id = :keep WHERE conversation_id = :dupe"),
        {"keep": keeper_id, "dupe": dupe_id},
    )


def _repoint_community(bind, keeper_id, dupe_id) -> None:
    # Members already in the keeper community would clash on
    # (community_id, user_id); drop those, move the rest, move posts.
    bind.execute(
        sa.text(
            "DELETE FROM community_members WHERE community_id = :dupe AND user_id IN "
            "(SELECT user_id FROM community_members WHERE community_id = :keep)"
        ),
        {"keep": keeper_id, "dupe": dupe_id},
    )
    bind.execute(
        sa.text("UPDATE community_members SET community_id = :keep WHERE community_id = :dupe"),
        {"keep": keeper_id, "dupe": dupe_id},
    )
    bind.execute(
        sa.text("UPDATE community_posts SET community_id = :keep WHERE community_id = :dupe"),
        {"keep": keeper_id, "dupe": dupe_id},
    )


def _unique_constraints(bind, table: str) -> list[dict]:
    return sa.inspect(bind).get_unique_constraints(table)


def _legacy_to_drop(existing: list[dict], table: str) -> list[str]:
    """Names of legacy constraints present in ``existing`` for ``table``.

    Matches by exact legacy name, or by identical columns under any name
    that is not the model-declared ``uq_*`` replacement (covers databases
    where PostgreSQL truncated/renamed the auto-generated name).
    """
    named = {name for t, name, _c in UNIQUE_CONSTRAINTS if t == table}
    legacy = [(name, cols) for t, name, cols in LEGACY_UNIQUE_CONSTRAINTS if t == table]
    drop = []
    for constraint in existing:
        name = constraint.get("name")
        if not name or name in named:
            continue
        cols = list(constraint.get("column_names") or [])
        if any(name == legacy_name or cols == legacy_cols for legacy_name, legacy_cols in legacy):
            drop.append(name)
    return drop


def _drop_legacy_constraints(bind) -> None:
    for table in {t for t, _n, _c in LEGACY_UNIQUE_CONSTRAINTS}:
        for name in _legacy_to_drop(_unique_constraints(bind, table), table):
            with op.batch_alter_table(table) as batch:
                batch.drop_constraint(name, type_="unique")


def upgrade() -> None:
    bind = op.get_bind()
    # 1. Dedupe before adding any unique constraint/index.
    _dedupe(bind, "communities", ["slug"], repoint=_repoint_community)
    _dedupe(bind, "direct_conversations", ["pair_key"], repoint=_repoint_conversation)
    _dedupe(bind, "notification_preferences", ["user_id"])
    for table, _name, columns in UNIQUE_CONSTRAINTS:
        if table == "direct_conversations":
            continue  # already deduped with repointing above
        _dedupe(bind, table, columns)

    # 2. Backfill NULL JSON, then NOT NULL.
    is_postgres = bind.dialect.name == "postgresql"
    for column, literal in NOT_NULL_JSON:
        if is_postgres:
            bind.execute(
                sa.text(
                    f"UPDATE student_profiles SET {column} = CAST(:v AS JSON) "  # noqa: S608
                    f"WHERE {column} IS NULL"
                ),
                {"v": literal},
            )
        else:
            bind.execute(
                sa.text(f"UPDATE student_profiles SET {column} = :v WHERE {column} IS NULL"),  # noqa: S608
                {"v": literal},
            )
    with op.batch_alter_table("student_profiles") as batch:
        for column, _literal in NOT_NULL_JSON:
            batch.alter_column(column, existing_type=sa.JSON(), nullable=False)

    # 3. Drop legacy auto-named equivalents, then add named constraints
    #    (idempotent: skip any already present).
    _drop_legacy_constraints(bind)
    for table, name, columns in UNIQUE_CONSTRAINTS:
        if name in {c.get("name") for c in _unique_constraints(bind, table)}:
            continue
        with op.batch_alter_table(table) as batch:
            batch.create_unique_constraint(name, columns)

    # 4. Unique indexes (replace the existing non-unique ones) + missing index.
    inspector = sa.inspect(bind)
    for index_name, table, column in UNIQUE_INDEXES:
        existing = {ix["name"] for ix in inspector.get_indexes(table)}
        if index_name in existing:
            op.drop_index(index_name, table_name=table)
        op.create_index(index_name, table, [column], unique=True)
    existing = {ix["name"] for ix in inspector.get_indexes("project_tasks")}
    if "ix_project_tasks_created_by" not in existing:
        op.create_index("ix_project_tasks_created_by", "project_tasks", ["created_by"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "ix_project_tasks_created_by" in {ix["name"] for ix in inspector.get_indexes("project_tasks")}:
        op.drop_index("ix_project_tasks_created_by", table_name="project_tasks")
    for index_name, table, column in UNIQUE_INDEXES:
        op.drop_index(index_name, table_name=table)
        op.create_index(index_name, table, [column], unique=False)
    for table, name, _columns in reversed(UNIQUE_CONSTRAINTS):
        if name not in {c.get("name") for c in _unique_constraints(bind, table)}:
            continue
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(name, type_="unique")
    # Restore the pre-migration legacy constraints (safe/idempotent).
    for table, name, columns in LEGACY_UNIQUE_CONSTRAINTS:
        existing = _unique_constraints(bind, table)
        if name in {c.get("name") for c in existing}:
            continue
        if any(list(c.get("column_names") or []) == columns for c in existing):
            continue
        with op.batch_alter_table(table) as batch:
            batch.create_unique_constraint(name, columns)
    with op.batch_alter_table("student_profiles") as batch:
        for column, _literal in NOT_NULL_JSON:
            batch.alter_column(column, existing_type=sa.JSON(), nullable=True)
