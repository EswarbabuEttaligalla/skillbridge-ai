"""assessment_served_questions: bind answers to questions actually served.

Additive new table. In-progress attempts from before this migration have
no served rows; their next /next call serves (and records) a question,
so they remain completable.
"""

import sqlalchemy as sa
from alembic import op

revision = "f1a2b002"
down_revision = "f1a2b001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "assessment_served_questions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["attempt_id"], ["assessment_attempts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["question_id"], ["assessment_questions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("attempt_id", "question_id", name="uq_attempt_served_question"),
    )
    op.create_index(
        "ix_assessment_served_questions_attempt_id",
        "assessment_served_questions",
        ["attempt_id"],
    )
    op.create_index(
        "ix_assessment_served_questions_question_id",
        "assessment_served_questions",
        ["question_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_assessment_served_questions_question_id",
        table_name="assessment_served_questions",
    )
    op.drop_index(
        "ix_assessment_served_questions_attempt_id",
        table_name="assessment_served_questions",
    )
    op.drop_table("assessment_served_questions")
