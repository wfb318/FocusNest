from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from app.ai.providers.catalog import validate_endpoint


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ModelBody(Input):
    name: str = Field(min_length=1, max_length=80)
    provider: Literal["deepseek", "qwen", "moonshot", "zhipu"] = "deepseek"
    base_url: str = "https://api.deepseek.com"
    model: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9_.-]+$")

    @field_validator("name")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Name is required")
        return value.strip()

    @model_validator(mode="after")
    def official_endpoint(self):
        self.base_url = validate_endpoint(self.provider, self.base_url)
        return self


class ModelCreate(ModelBody):
    api_key: SecretStr = Field(min_length=8, max_length=512)

    @field_validator("api_key")
    @classmethod
    def valid_key(cls, value):
        raw = value.get_secret_value()
        if any(ord(c) < 33 or ord(c) > 126 for c in raw):
            raise ValueError("Invalid key")
        return value


class ModelEdit(ModelBody):
    expected_revision: UUID
    api_key: SecretStr | None = Field(default=None, min_length=8, max_length=512)

    @field_validator("api_key")
    @classmethod
    def valid_key(cls, value):
        return ModelCreate.valid_key(value) if value is not None else None


class ConversationCreate(Input):
    title: str = Field(default="新聊天", min_length=1, max_length=100)
    config_id: UUID

    @field_validator("title")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Title is required")
        return value.strip()


class ConversationEdit(ConversationCreate):
    expected_revision: UUID
    confirm_context_transfer: bool = Field(default=False, strict=True)
    expected_config_revision: UUID | None = None


class Send(Input):
    content: str = Field(min_length=1, max_length=4000)
    expected_revision: UUID
    request_id: UUID

    @field_validator("content")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Message is required")
        return value


class TestConnection(Input):
    request_id: UUID
    expected_revision: UUID
