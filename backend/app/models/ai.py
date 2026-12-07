from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import MEDIUMTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.idea import PRECISE_TIME
from app.models.user import utcnow

OPTIONS = {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"}
BODY = Text().with_variant(MEDIUMTEXT(), "mysql")


class AIModelConfig(Base):
    __tablename__ = "ai_model_configs"
    __table_args__ = (Index("ix_ai_models_owner", "user_id", "created_at"), OPTIONS)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    revision: Mapped[str] = mapped_column(String(36), default=lambda: str(uuid4()))
    encrypted_payload: Mapped[str] = mapped_column(BODY)
    created_at: Mapped[datetime] = mapped_column(PRECISE_TIME, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(PRECISE_TIME, default=utcnow)


class AIConversation(Base):
    __tablename__ = "ai_conversations"
    __table_args__ = (Index("ix_ai_conversations_owner", "user_id", "updated_at", "id"), OPTIONS)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    config_id: Mapped[str | None] = mapped_column(
        ForeignKey("ai_model_configs.id", ondelete="SET NULL")
    )
    revision: Mapped[str] = mapped_column(String(36), default=lambda: str(uuid4()))
    encrypted_payload: Mapped[str] = mapped_column(BODY)
    next_sequence: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(PRECISE_TIME, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(PRECISE_TIME, default=utcnow)


class AIRun(Base):
    """Persisted idempotency, per-account lease, rate limit and usage; no prompt text."""

    __tablename__ = "ai_runs"
    __table_args__ = (
        UniqueConstraint("active_user_id", name="uq_ai_run_active_user"),
        Index("ix_ai_runs_owner_created", "user_id", "created_at"),
        OPTIONS,
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    conversation_id: Mapped[str | None] = mapped_column(
        ForeignKey("ai_conversations.id", ondelete="SET NULL")
    )
    active_user_id: Mapped[str | None] = mapped_column(String(36))
    kind: Mapped[str] = mapped_column(String(12))
    config_id: Mapped[str] = mapped_column(String(36))
    config_revision: Mapped[str] = mapped_column(String(36))
    status: Mapped[str] = mapped_column(String(12))
    error_code: Mapped[int | None] = mapped_column(Integer)
    context_truncated: Mapped[bool] = mapped_column(Boolean, default=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(PRECISE_TIME, default=utcnow)
    lease_until: Mapped[datetime] = mapped_column(PRECISE_TIME)
    finished_at: Mapped[datetime | None] = mapped_column(PRECISE_TIME)


class AIMessage(Base):
    __tablename__ = "ai_messages"
    __table_args__ = (
        UniqueConstraint("conversation_id", "sequence", name="uq_ai_message_sequence"),
        UniqueConstraint("run_id", "role", name="uq_ai_message_run_role"),
        OPTIONS,
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("ai_conversations.id", ondelete="CASCADE")
    )
    run_id: Mapped[str] = mapped_column(ForeignKey("ai_runs.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(12))
    sequence: Mapped[int] = mapped_column(Integer)
    revision: Mapped[str] = mapped_column(String(36), default=lambda: str(uuid4()))
    encrypted_payload: Mapped[str] = mapped_column(BODY)
    created_at: Mapped[datetime] = mapped_column(PRECISE_TIME, default=utcnow)
