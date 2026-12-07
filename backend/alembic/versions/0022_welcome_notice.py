"""Account-scoped acknowledgement of onboarding and release notices."""

import sqlalchemy as sa

from alembic import op

revision = "0022_welcome_notice"
down_revision = "0021_ai_chat"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("notice_seen_version", sa.String(32), nullable=True))
    # Existing accounts can open the introduction manually; only new accounts auto-welcome.
    # Keep this historical version fixed even when future notices change.
    op.execute(sa.text("UPDATE users SET notice_seen_version='2026-12-07.1'"))


def downgrade():
    op.drop_column("users", "notice_seen_version")
