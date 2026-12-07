from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.ai.providers.catalog import PROVIDERS
from app.ai.schemas.chat import (
    ConversationCreate,
    ConversationEdit,
    ModelCreate,
    ModelEdit,
    Send,
    TestConnection,
)
from app.ai.services import chat
from app.api.deps import CurrentUser, DBSession
from app.core.content_crypto import get_content_crypto
from app.core.exceptions import AppError
from app.models.user import User
from app.schemas.common import ApiResponse

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/status", response_model=ApiResponse[dict])
def status(user: CurrentUser):
    ready = False
    if chat.allowed(user):
        try:
            get_content_crypto()
            ready = True
        except AppError:
            pass
    return ApiResponse(
        data={
            "enabled": chat.allowed(user),
            "encryption_ready": ready,
            "providers": list(PROVIDERS),
        }
    )


def ai_user(user: CurrentUser) -> User:
    chat.require_access(user)
    return user


AIUser = Annotated[User, Depends(ai_user)]


@router.get("/models", response_model=ApiResponse[list[dict]])
def models(user: AIUser, db: DBSession):
    return ApiResponse(data=chat.list_models(db, user))


@router.post("/models", status_code=201, response_model=ApiResponse[dict])
def create_model(payload: ModelCreate, user: AIUser, db: DBSession):
    return ApiResponse(data=chat.save_model(db, user, payload))


@router.put("/models/{model_id}", response_model=ApiResponse[dict])
def edit_model(model_id: UUID, payload: ModelEdit, user: AIUser, db: DBSession):
    return ApiResponse(data=chat.save_model(db, user, payload, model_id))


@router.delete("/models/{model_id}", response_model=ApiResponse[None])
def delete_model(model_id: UUID, revision: UUID, user: AIUser, db: DBSession):
    chat.delete_model(db, user, model_id, revision)
    return ApiResponse()


@router.post("/models/{model_id}/test", response_model=ApiResponse[dict])
def test(model_id: UUID, payload: TestConnection, user: AIUser, db: DBSession):
    return ApiResponse(data=chat.test_connection(db, user, model_id, payload))


@router.get("/conversations", response_model=ApiResponse[dict])
def conversations(user: AIUser, db: DBSession, page: Annotated[int, Query(ge=1)] = 1):
    return ApiResponse(data=chat.list_conversations(db, user, page))


@router.post("/conversations", status_code=201, response_model=ApiResponse[dict])
def create_conversation(payload: ConversationCreate, user: AIUser, db: DBSession):
    return ApiResponse(data=chat.save_conversation(db, user, payload))


@router.get("/conversations/{conversation_id}", response_model=ApiResponse[dict])
def detail(
    conversation_id: UUID,
    user: AIUser,
    db: DBSession,
    before: Annotated[int | None, Query(ge=1)] = None,
):
    return ApiResponse(data=chat.detail(db, user, conversation_id, before))


@router.put("/conversations/{conversation_id}", response_model=ApiResponse[dict])
def edit_conversation(
    conversation_id: UUID, payload: ConversationEdit, user: AIUser, db: DBSession
):
    return ApiResponse(data=chat.save_conversation(db, user, payload, conversation_id))


@router.delete("/conversations/{conversation_id}", response_model=ApiResponse[None])
def delete_conversation(conversation_id: UUID, revision: UUID, user: AIUser, db: DBSession):
    chat.delete_conversation(db, user, conversation_id, revision)
    return ApiResponse()


@router.post("/conversations/{conversation_id}/messages", response_model=ApiResponse[dict])
def send(conversation_id: UUID, payload: Send, user: AIUser, db: DBSession):
    return ApiResponse(data=chat.send(db, user, conversation_id, payload))


@router.get("/requests/{request_id}", response_model=ApiResponse[dict])
def request_status(request_id: UUID, user: AIUser, db: DBSession):
    return ApiResponse(data=chat.request_status(db, user, request_id))
