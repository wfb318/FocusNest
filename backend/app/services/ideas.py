from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.idea import Idea
from app.models.user import User, utcnow
from app.repositories import ideas as repository
from app.repositories.focus import lock_user
from app.schemas.idea import IdeaCreate, IdeaEdit, IdeaPage, IdeaPin, IdeaRead


def list_ideas(db: Session, user: User, *, q, page, page_size) -> IdeaPage:
    items, total = repository.list_owned(db, user.id, q, page, page_size)
    return IdeaPage(
        items=[IdeaRead.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_idea(db: Session, user: User, idea_id: str) -> IdeaRead:
    row = repository.find_owned(db, user.id, idea_id)
    if row is None:
        raise AppError(404, 40441, "Idea not found")
    return IdeaRead.model_validate(row)


def persist(db: Session, row: Idea) -> IdeaRead:
    db.flush()
    result = IdeaRead.model_validate(row)
    db.commit()
    return result


def create(db: Session, user: User, payload: IdeaCreate) -> IdeaRead:
    now = utcnow()
    row = Idea(user_id=user.id, content=payload.content, created_at=now, updated_at=now)
    db.add(row)
    return persist(db, row)


def owned_revision(db: Session, user: User, idea_id: str, revision: str) -> Idea:
    lock_user(db, user.id)
    row = repository.find_owned(db, user.id, idea_id, lock=True)
    if row is None:
        raise AppError(404, 40441, "Idea not found")
    if row.revision != revision:
        raise AppError(409, 40941, "Idea changed; reload before changing it")
    return row


def edit(db: Session, user: User, idea_id: str, payload: IdeaEdit | IdeaPin) -> IdeaRead:
    row = owned_revision(db, user, idea_id, payload.expected_revision)
    if isinstance(payload, IdeaPin):
        if row.pinned == payload.pinned:
            return persist(db, row)
        row.pinned = payload.pinned
    else:
        if row.content == payload.content:
            return persist(db, row)
        row.content = payload.content
    row.updated_at = utcnow()
    row.revision = str(uuid4())
    return persist(db, row)


def remove(db: Session, user: User, idea_id: str, revision: str) -> None:
    row = owned_revision(db, user, idea_id, revision)
    db.delete(row)
    db.commit()
