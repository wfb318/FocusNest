from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DBSession
from app.schemas.common import ApiResponse
from app.schemas.idea import IdeaCreate, IdeaEdit, IdeaPage, IdeaPin, IdeaRead
from app.services import ideas

router = APIRouter(prefix="/ideas", tags=["ideas"])


@router.get("", response_model=ApiResponse[IdeaPage])
def list_ideas(
    user: CurrentUser,
    db: DBSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return ApiResponse(data=ideas.list_ideas(db, user, q=q, page=page, page_size=page_size))


@router.post("", status_code=201, response_model=ApiResponse[IdeaRead])
def create(payload: IdeaCreate, user: CurrentUser, db: DBSession):
    return ApiResponse(data=ideas.create(db, user, payload))


@router.get("/{idea_id}", response_model=ApiResponse[IdeaRead])
def detail(idea_id: str, user: CurrentUser, db: DBSession):
    return ApiResponse(data=ideas.get_idea(db, user, idea_id))


@router.put("/{idea_id}", response_model=ApiResponse[IdeaRead])
def edit(idea_id: str, payload: IdeaEdit, user: CurrentUser, db: DBSession):
    return ApiResponse(data=ideas.edit(db, user, idea_id, payload))


@router.patch("/{idea_id}/pin", response_model=ApiResponse[IdeaRead])
def pin(idea_id: str, payload: IdeaPin, user: CurrentUser, db: DBSession):
    return ApiResponse(data=ideas.edit(db, user, idea_id, payload))


@router.delete("/{idea_id}", response_model=ApiResponse[None])
def remove(
    idea_id: str,
    revision: Annotated[str, Query(min_length=36, max_length=36)],
    user: CurrentUser,
    db: DBSession,
):
    ideas.remove(db, user, idea_id, revision)
    return ApiResponse(message="Idea deleted")
