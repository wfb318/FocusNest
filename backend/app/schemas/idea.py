from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator


class IdeaCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1, max_length=10000)

    @field_validator("content")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Idea cannot be blank")
        return value


class IdeaEdit(IdeaCreate):
    expected_revision: str = Field(min_length=36, max_length=36)


class IdeaPin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pinned: bool = Field(strict=True)
    expected_revision: str = Field(min_length=36, max_length=36)


class IdeaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    content: str
    pinned: bool
    revision: str
    created_at: datetime
    updated_at: datetime

    @field_serializer("created_at", "updated_at")
    def serialize_time(self, value: datetime) -> str:
        return value.replace(tzinfo=timezone.utc).isoformat()


class IdeaPage(BaseModel):
    items: list[IdeaRead]
    total: int
    page: int
    page_size: int
