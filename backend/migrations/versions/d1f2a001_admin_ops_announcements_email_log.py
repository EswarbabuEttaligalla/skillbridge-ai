"""Admin operations: decision reasons, announcements, email delivery log.

Additive only; existing records preserved.
"""

import sqlalchemy as sa
from alembic import op

revision = "d1f2a001"
down_revision = "c1e5a009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "institution_requests",
        sa.Column("normalized_key", sa.String(500), server_default="", nullable=False),
    )
    op.add_column("institution_requests", sa.Column("decision_reason", sa.Text()))
    op.add_column(
        "institution_requests", sa.Column("reviewed_at", sa.DateTime(timezone=True))
    )
    op.create_index(
        "ix_institution_requests_normalized_key", "institution_requests", ["normalized_key"]
    )
    op.add_column("reports", sa.Column("resolution_note", sa.Text()))
    op.add_column("reports", sa.Column("reviewed_at", sa.DateTime(timezone=True)))
    op.create_table(
        "announcements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("author_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("audience", sa.String(20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_announcements_author_id", "announcements", ["author_id"])
    op.create_index("ix_announcements_audience", "announcements", ["audience"])
    op.create_index("ix_announcements_is_active", "announcements", ["is_active"])
    op.create_table(
        "email_deliveries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("recipient", sa.String(320), nullable=False),
        sa.Column("kind", sa.String(60), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error_type", sa.String(120)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in ("recipient", "kind", "status"):
        op.create_index(f"ix_email_deliveries_{col}", "email_deliveries", [col])


def downgrade() -> None:
    op.drop_table("email_deliveries")
    op.drop_table("announcements")
    op.drop_column("reports", "reviewed_at")
    op.drop_column("reports", "resolution_note")
    op.drop_index("ix_institution_requests_normalized_key", table_name="institution_requests")
    op.drop_column("institution_requests", "reviewed_at")
    op.drop_column("institution_requests", "decision_reason")
    op.drop_column("institution_requests", "normalized_key")
