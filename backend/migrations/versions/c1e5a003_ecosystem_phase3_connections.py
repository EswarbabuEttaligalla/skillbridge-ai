"""Ecosystem phase 3: connections, follows, blocks, reports. Additive."""

import sqlalchemy as sa
from alembic import op

revision = "c1e5a003"
down_revision = "c1e5a002"
branch_labels = None
depends_on = None


def _table(name, cols, uniques=()):
    op.create_table(
        name,
        sa.Column("id", sa.Uuid(), nullable=False),
        *cols,
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        *[sa.UniqueConstraint(*u) for u in uniques],
    )


def _user_col(name):
    return sa.Column(name, sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    _table(
        "connections",
        [
            _user_col("requester_id"),
            _user_col("addressee_id"),
            sa.Column("pair_key", sa.String(80), nullable=False),
            sa.Column("status", sa.String(20), nullable=False),
        ],
        uniques=[("pair_key",)],
    )
    _table("follows", [_user_col("follower_id"), _user_col("followee_id")],
           uniques=[("follower_id", "followee_id")])
    _table("blocks", [_user_col("blocker_id"), _user_col("blocked_id")],
           uniques=[("blocker_id", "blocked_id")])
    _table(
        "reports",
        [
            _user_col("reporter_id"),
            sa.Column("target_type", sa.String(40), nullable=False),
            sa.Column("target_id", sa.Uuid(), nullable=False),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("status", sa.String(20), nullable=False),
            sa.Column("reviewed_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        ],
    )
    for tbl, col in [
        ("connections", "requester_id"), ("connections", "addressee_id"),
        ("connections", "pair_key"), ("connections", "status"),
        ("follows", "follower_id"), ("follows", "followee_id"),
        ("blocks", "blocker_id"), ("blocks", "blocked_id"),
        ("reports", "reporter_id"), ("reports", "target_type"),
        ("reports", "target_id"), ("reports", "status"),
    ]:
        op.create_index(f"ix_{tbl}_{col}", tbl, [col])


def downgrade() -> None:
    for tbl in ["reports", "blocks", "follows", "connections"]:
        op.drop_table(tbl)
