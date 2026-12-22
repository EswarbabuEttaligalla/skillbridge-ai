"""Ecosystem phase 5: communities and discussions. Additive."""

import sqlalchemy as sa
from alembic import op

revision = "c1e5a005"
down_revision = "c1e5a004"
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


def _fk(name, table, ondelete="CASCADE"):
    return sa.Column(name, sa.Uuid(), sa.ForeignKey(f"{table}.id", ondelete=ondelete), nullable=False)


def upgrade() -> None:
    _t("communities", [
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("topic", sa.String(80), nullable=False),
        sa.Column("institution_id", sa.Uuid(), sa.ForeignKey("institutions.id", ondelete="CASCADE")),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("is_official", sa.Boolean(), nullable=False),
    ], uniques=[("slug",)])
    _t("community_members", [
        _fk("community_id", "communities"), _fk("user_id", "users"),
        sa.Column("role", sa.String(20), nullable=False),
    ], uniques=[("community_id", "user_id")])
    _t("community_posts", [
        _fk("community_id", "communities"), _fk("author_id", "users"),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("is_removed", sa.Boolean(), nullable=False),
    ])
    _t("post_comments", [
        _fk("post_id", "community_posts"), _fk("author_id", "users"),
        sa.Column("parent_id", sa.Uuid(), sa.ForeignKey("post_comments.id", ondelete="CASCADE")),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("is_answer", sa.Boolean(), nullable=False),
        sa.Column("is_removed", sa.Boolean(), nullable=False),
    ])
    _t("post_votes", [_fk("post_id", "community_posts"), _fk("user_id", "users")],
       uniques=[("post_id", "user_id")])
    _t("bookmarks", [_fk("post_id", "community_posts"), _fk("user_id", "users")],
       uniques=[("post_id", "user_id")])
    for tbl, col in [("communities", "slug"), ("communities", "topic"),
                     ("communities", "institution_id"), ("community_members", "community_id"),
                     ("community_members", "user_id"), ("community_posts", "community_id"),
                     ("community_posts", "author_id"), ("post_comments", "post_id"),
                     ("post_comments", "author_id"), ("post_votes", "post_id"),
                     ("post_votes", "user_id"), ("bookmarks", "post_id"), ("bookmarks", "user_id")]:
        op.create_index(f"ix_{tbl}_{col}", tbl, [col])


def downgrade() -> None:
    for tbl in ["bookmarks", "post_votes", "post_comments", "community_posts",
                "community_members", "communities"]:
        op.drop_table(tbl)
