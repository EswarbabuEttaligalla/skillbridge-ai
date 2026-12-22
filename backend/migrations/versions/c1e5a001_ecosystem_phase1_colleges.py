"""Ecosystem phase 1: college directory, affiliation states, requests,
notifications (used by ecosystem events from phase 1 onwards). Additive."""

import sqlalchemy as sa
from alembic import op

revision = "c1e5a001"
down_revision = "b74d8d6fa272"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for col, typ in [
        ("university", sa.String(240)),
        ("country", sa.String(120)),
        ("institution_type", sa.String(80)),
        ("website_url", sa.String(500)),
        ("logo_url", sa.String(500)),
        ("description", sa.Text()),
    ]:
        op.add_column("institutions", sa.Column(col, typ, nullable=True))
    op.add_column(
        "institutions",
        sa.Column("directory_status", sa.String(20), nullable=False, server_default="approved"),
    )
    op.create_index("ix_institutions_directory_status", "institutions", ["directory_status"])
    op.add_column(
        "institution_memberships",
        sa.Column("affiliation_status", sa.String(20), nullable=False, server_default="verified"),
    )
    op.create_index(
        "ix_institution_memberships_affiliation_status",
        "institution_memberships",
        ["affiliation_status"],
    )
    op.create_table(
        "institution_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(240), nullable=False),
        sa.Column("university", sa.String(240)),
        sa.Column("city", sa.String(120)),
        sa.Column("state", sa.String(120)),
        sa.Column("country", sa.String(120)),
        sa.Column("institution_type", sa.String(80)),
        sa.Column("website_url", sa.String(500)),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reviewed_by", sa.Uuid()),
        sa.Column("institution_id", sa.Uuid()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_institution_requests_requested_by", "institution_requests", ["requested_by"])
    op.create_index("ix_institution_requests_status", "institution_requests", ["status"])
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(60), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("link", sa.String(300)),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_kind", "notifications", ["kind"])
    op.create_index("ix_notifications_is_read", "notifications", ["is_read"])
    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("muted_kinds", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index("ix_notification_preferences_user_id", "notification_preferences", ["user_id"])


def downgrade() -> None:
    op.drop_table("notification_preferences")
    op.drop_table("notifications")
    op.drop_table("institution_requests")
    op.drop_index("ix_institution_memberships_affiliation_status", "institution_memberships")
    op.drop_column("institution_memberships", "affiliation_status")
    op.drop_index("ix_institutions_directory_status", "institutions")
    for col in ["description", "logo_url", "website_url", "institution_type", "country", "university"]:
        op.drop_column("institutions", col)
    op.drop_column("institutions", "directory_status")
