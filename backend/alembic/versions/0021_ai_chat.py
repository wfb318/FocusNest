"""Encrypted personal AI configs, conversations, messages and bounded call records."""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0021_ai_chat"
down_revision = "0020_ideas"
branch_labels = None
depends_on = None

OPTIONS = {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"}
TIME = sa.DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")
BODY = sa.Text().with_variant(mysql.MEDIUMTEXT(), "mysql")


def identity():
    return [
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
    ]


def protected():
    return [
        sa.Column("revision", sa.String(36), nullable=False),
        sa.Column("encrypted_payload", BODY, nullable=False),
    ]


def timestamps():
    return [
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
    ]


def upgrade():
    op.create_table("ai_model_configs", *identity(), *protected(), *timestamps(), **OPTIONS)
    op.create_index("ix_ai_models_owner", "ai_model_configs", ["user_id", "created_at"])
    op.create_table(
        "ai_conversations",
        *identity(),
        sa.Column(
            "config_id", sa.String(36), sa.ForeignKey("ai_model_configs.id", ondelete="SET NULL")
        ),
        *protected(),
        sa.Column("next_sequence", sa.Integer(), nullable=False),
        *timestamps(),
        **OPTIONS,
    )
    op.create_index(
        "ix_ai_conversations_owner", "ai_conversations", ["user_id", "updated_at", "id"]
    )
    op.create_table(
        "ai_runs",
        *identity(),
        sa.Column(
            "conversation_id",
            sa.String(36),
            sa.ForeignKey("ai_conversations.id", ondelete="SET NULL"),
        ),
        sa.Column("active_user_id", sa.String(36)),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("config_id", sa.String(36), nullable=False),
        sa.Column("config_revision", sa.String(36), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("error_code", sa.Integer()),
        sa.Column("context_truncated", sa.Boolean(), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False),
        sa.Column("completion_tokens", sa.Integer(), nullable=False),
        sa.Column("created_at", TIME, nullable=False),
        sa.Column("lease_until", TIME, nullable=False),
        sa.Column("finished_at", TIME),
        sa.UniqueConstraint("active_user_id", name="uq_ai_run_active_user"),
        **OPTIONS,
    )
    op.create_index("ix_ai_runs_owner_created", "ai_runs", ["user_id", "created_at"])
    op.create_table(
        "ai_messages",
        *identity(),
        sa.Column(
            "conversation_id",
            sa.String(36),
            sa.ForeignKey("ai_conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "run_id", sa.String(36), sa.ForeignKey("ai_runs.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("role", sa.String(12), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        *protected(),
        sa.Column("created_at", TIME, nullable=False),
        sa.UniqueConstraint("conversation_id", "sequence", name="uq_ai_message_sequence"),
        sa.UniqueConstraint("run_id", "role", name="uq_ai_message_run_role"),
        **OPTIONS,
    )


def downgrade():
    connection = op.get_bind()
    for table in ("ai_model_configs", "ai_conversations", "ai_messages", "ai_runs"):
        if connection.scalar(sa.text(f"SELECT 1 FROM {table} LIMIT 1")):
            raise RuntimeError("Back up and remove AI data before downgrading")
    for table in ("ai_messages", "ai_runs", "ai_conversations", "ai_model_configs"):
        op.drop_table(table)
