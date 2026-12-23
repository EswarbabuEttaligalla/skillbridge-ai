"""users.must_change_password for staff/admin-created accounts.

Additive; existing users default to false (no forced change for accounts
that already chose their own password).
"""

import sqlalchemy as sa
from alembic import op

revision = "f1a2b001"
down_revision = "e1a2b001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "must_change_password")
