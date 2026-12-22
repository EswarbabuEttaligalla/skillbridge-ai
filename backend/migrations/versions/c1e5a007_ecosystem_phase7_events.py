"""Ecosystem phase 7: events and opportunities. Additive."""

import sqlalchemy as sa
from alembic import op

revision = "c1e5a007"
down_revision = "c1e5a006"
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
    _t("events", [
        _fk("organizer_id", "users"),
        sa.Column("institution_id", sa.Uuid(), sa.ForeignKey("institutions.id", ondelete="SET NULL")),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("location", sa.String(240)),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True)),
        sa.Column("registration_deadline", sa.DateTime(timezone=True)),
        sa.Column("external_url", sa.String(500)),
        sa.Column("capacity", sa.Integer()),
        sa.Column("verification_status", sa.String(20), nullable=False),
    ])
    _t("event_registrations", [
        _fk("event_id", "events"), _fk("user_id", "users"),
        sa.Column("status", sa.String(20), nullable=False),
    ], uniques=[("event_id", "user_id")])
    _t("saved_events", [_fk("event_id", "events"), _fk("user_id", "users")],
       uniques=[("event_id", "user_id")])
    for tbl, col in [("events", "organizer_id"), ("events", "institution_id"),
                     ("events", "category"), ("events", "verification_status"),
                     ("event_registrations", "event_id"), ("event_registrations", "user_id"),
                     ("saved_events", "event_id"), ("saved_events", "user_id")]:
        op.create_index(f"ix_{tbl}_{col}", tbl, [col])


def downgrade() -> None:
    for tbl in ["saved_events", "event_registrations", "events"]:
        op.drop_table(tbl)
