"""Ecosystem phase 9: accountability goals and activity. Additive."""

import sqlalchemy as sa
from alembic import op

revision = "c1e5a009"
down_revision = "c1e5a008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "weekly_goals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("target_count", sa.Integer(), nullable=False),
        sa.Column("progress_count", sa.Integer(), nullable=False),
        sa.Column("week_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_shared", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "activity_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("note", sa.String(300), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.Column("activity_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    for tbl, col in [("weekly_goals", "user_id"), ("activity_entries", "user_id"),
                     ("activity_entries", "kind")]:
        op.create_index(f"ix_{tbl}_{col}", tbl, [col])


def downgrade() -> None:
    op.drop_table("activity_entries")
    op.drop_table("weekly_goals")
