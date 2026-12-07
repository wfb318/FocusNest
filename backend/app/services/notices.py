"""Only retain an account's acknowledgement of the currently published notice."""

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.user import User

NOTICE_VERSION = "2026-12-07.1"


def acknowledge(db: Session, user: User, version: str) -> User:
    if version != NOTICE_VERSION:
        raise AppError(409, 40960, "Notice changed; reload before acknowledging")
    user.notice_seen_version = NOTICE_VERSION
    db.commit()
    db.refresh(user)
    return user
