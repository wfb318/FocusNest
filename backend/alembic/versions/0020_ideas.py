"""Capture personal ideas with pinning and optimistic revisions."""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0020_ideas"
down_revision = "0019_admin_and_presence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    precise = sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")
    op.create_table(
        "ideas",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("pinned", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("revision", sa.String(36), nullable=False),
        sa.Column("created_at", precise, nullable=False),
        sa.Column("updated_at", precise, nullable=False),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index(
        "ix_ideas_user_pinned_created", "ideas", ["user_id", "pinned", "created_at", "id"]
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT 1 FROM ideas LIMIT 1")):
        raise RuntimeError("Back up and remove ideas before downgrading")
    op.drop_index("ix_ideas_user_pinned_created", table_name="ideas")
    op.drop_table("ideas")
