"""Ecosystem phase 4: collaboration marketplace. Additive."""

import sqlalchemy as sa
from alembic import op

revision = "c1e5a004"
down_revision = "c1e5a003"
branch_labels = None
depends_on = None


def _t(name, cols, uniques=()):
    op.create_table(
        name,
        sa.Column("id", sa.Uuid(), nullable=False),
        *cols,
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        *[sa.UniqueConstraint(*u) for u in uniques],
    )


def _fk(name, table):
    return sa.Column(name, sa.Uuid(), sa.ForeignKey(f"{table}.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    _t("collab_projects", [
        _fk("owner_id", "users"), sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("technologies", sa.JSON(), nullable=False),
        sa.Column("required_skills", sa.JSON(), nullable=False),
        sa.Column("roles_needed", sa.JSON(), nullable=False),
        sa.Column("positions", sa.Integer(), nullable=False),
        sa.Column("difficulty", sa.String(20), nullable=False),
        sa.Column("duration_weeks", sa.Integer()),
        sa.Column("application_deadline", sa.DateTime(timezone=True)),
        sa.Column("github_url", sa.String(500)),
        sa.Column("status", sa.String(20), nullable=False),
    ])
    _t("project_applications", [
        _fk("project_id", "collab_projects"), _fk("applicant_id", "users"),
        sa.Column("role", sa.String(120), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
    ], uniques=[("project_id", "applicant_id")])
    _t("project_members", [
        _fk("project_id", "collab_projects"), _fk("user_id", "users"),
        sa.Column("role", sa.String(120), nullable=False),
    ], uniques=[("project_id", "user_id")])
    _t("project_tasks", [
        _fk("project_id", "collab_projects"), sa.Column("title", sa.String(240), nullable=False),
        sa.Column("assignee_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(20), nullable=False), _fk("created_by", "users"),
    ])
    _t("project_updates", [
        _fk("project_id", "collab_projects"), _fk("author_id", "users"),
        sa.Column("body", sa.Text(), nullable=False),
    ])
    for tbl, col in [("collab_projects", "owner_id"), ("collab_projects", "status"),
                     ("project_applications", "project_id"), ("project_applications", "applicant_id"),
                     ("project_applications", "status"), ("project_members", "project_id"),
                     ("project_members", "user_id"), ("project_tasks", "project_id"),
                     ("project_tasks", "status"), ("project_updates", "project_id"),
                     ("project_updates", "author_id")]:
        op.create_index(f"ix_{tbl}_{col}", tbl, [col])


def downgrade() -> None:
    for tbl in ["project_updates", "project_tasks", "project_members",
                "project_applications", "collab_projects"]:
        op.drop_table(tbl)
