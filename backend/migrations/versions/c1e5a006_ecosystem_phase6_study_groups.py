"""Ecosystem phase 6: study groups. Additive."""

import sqlalchemy as sa
from alembic import op

revision = "c1e5a006"
down_revision = "c1e5a005"
branch_labels = None
depends_on = None


def _t(name, cols, uniques=()):
    op.create_table(
        name, sa.Column("id", sa.Uuid(), nullable=False), *cols,
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"), *[sa.UniqueConstraint(*u) for u in uniques],
    )


def _fk(name, table):
    return sa.Column(name, sa.Uuid(), sa.ForeignKey(f"{table}.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    _t("study_groups", [
        _fk("owner_id", "users"), sa.Column("name", sa.String(180), nullable=False),
        sa.Column("topic", sa.String(80), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("weekly_target", sa.String(240), nullable=False),
        sa.Column("resources", sa.JSON(), nullable=False),
        sa.Column("is_public", sa.Boolean(), nullable=False),
    ])
    _t("study_group_members", [
        _fk("group_id", "study_groups"), _fk("user_id", "users"),
        sa.Column("role", sa.String(20), nullable=False),
    ], uniques=[("group_id", "user_id")])
    _t("study_checkins", [
        _fk("group_id", "study_groups"), _fk("user_id", "users"),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
    ])
    _t("study_sessions", [
        _fk("group_id", "study_groups"), _fk("created_by", "users"),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("meeting_url", sa.String(500)),
    ])
    for tbl, col in [("study_groups", "owner_id"), ("study_groups", "topic"),
                     ("study_group_members", "group_id"), ("study_group_members", "user_id"),
                     ("study_checkins", "group_id"), ("study_checkins", "user_id"),
                     ("study_sessions", "group_id"), ("study_sessions", "created_by")]:
        op.create_index(f"ix_{tbl}_{col}", tbl, [col])


def downgrade() -> None:
    for tbl in ["study_sessions", "study_checkins", "study_group_members", "study_groups"]:
        op.drop_table(tbl)
