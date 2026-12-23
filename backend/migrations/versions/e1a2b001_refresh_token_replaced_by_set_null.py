"""Refresh-token rotation self-FK: ON DELETE SET NULL.

The original FK had no ondelete rule, so deleting a user whose refresh
tokens had rotated (replaced_by_id chain) violated the FK and account
self-deletion returned 409 in production. Account deletion now also
removes dependents explicitly in code; this aligns the schema.
"""

import sqlalchemy as sa
from alembic import op

revision = "e1a2b001"
down_revision = "d1f2a001"
branch_labels = None
depends_on = None


def _fk_name() -> str | None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for fk in inspector.get_foreign_keys("refresh_tokens"):
        if fk["constrained_columns"] == ["replaced_by_id"]:
            return fk["name"]
    return None


def upgrade() -> None:
    name = _fk_name()
    with op.batch_alter_table("refresh_tokens") as batch:
        if name:
            batch.drop_constraint(name, type_="foreignkey")
        batch.create_foreign_key(
            "fk_refresh_tokens_replaced_by_id",
            "refresh_tokens",
            ["replaced_by_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("refresh_tokens") as batch:
        batch.drop_constraint("fk_refresh_tokens_replaced_by_id", type_="foreignkey")
        batch.create_foreign_key(
            "fk_refresh_tokens_replaced_by_id",
            "refresh_tokens",
            ["replaced_by_id"],
            ["id"],
        )
