from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.idea import Idea


def list_owned(db: Session, user_id: str, q: str | None, page: int, page_size: int):
    conditions = [Idea.user_id == user_id]
    if q:
        conditions.append(Idea.content.icontains(q, autoescape=True))
    total = db.scalar(select(func.count()).select_from(Idea).where(*conditions)) or 0
    items = db.scalars(
        select(Idea)
        .where(*conditions)
        .order_by(Idea.pinned.desc(), Idea.created_at.desc(), Idea.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return items, total


def find_owned(db: Session, user_id: str, idea_id: str, *, lock: bool = False):
    query = select(Idea).where(Idea.id == idea_id, Idea.user_id == user_id)
    return db.scalar(query.with_for_update() if lock else query)
