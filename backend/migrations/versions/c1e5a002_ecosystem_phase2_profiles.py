"""Ecosystem phase 2: public profile fields. Additive."""

import sqlalchemy as sa
from alembic import op

revision = "c1e5a002"
down_revision = "c1e5a001"
branch_labels = None
depends_on = None

COLS = [
    ("display_name", sa.String(160)),
    ("headline", sa.String(200)),
    ("achievements", sa.JSON()),
    ("certifications", sa.JSON()),
    ("learning_interests", sa.JSON()),
    ("availability", sa.String(60)),
    ("visibility", sa.JSON()),
]


def upgrade() -> None:
    for name, typ in COLS:
        op.add_column("student_profiles", sa.Column(name, typ, nullable=True))
    op.add_column(
        "student_profiles",
        sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade() -> None:
    op.drop_column("student_profiles", "is_public")
    for name, _ in reversed(COLS):
        op.drop_column("student_profiles", name)
