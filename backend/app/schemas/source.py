from datetime import datetime
import uuid

from pydantic import BaseModel, Field, field_validator


class TagCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Tag name cannot be empty")
        return cleaned


class TagUpdate(TagCreate):
    pass


class TagOut(BaseModel):
    id: uuid.UUID
    name: str


class SourceLinkedVocabularyOut(BaseModel):
    id: uuid.UUID
    word: str
    part_of_speech: str | None
    status: str


class SourceCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    source_type: str = Field(min_length=1, max_length=50)
    url: str | None = None
    description: str | None = None
    notes: str | None = None
    tag_ids: list[uuid.UUID] = Field(default_factory=list)
    vocabulary_ids: list[uuid.UUID] = Field(default_factory=list)

    @field_validator("title", "source_type")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty")
        return cleaned

    @field_validator("url", "description", "notes")
    @classmethod
    def normalize_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None


class SourceUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    source_type: str | None = Field(default=None, min_length=1, max_length=50)
    url: str | None = None
    description: str | None = None
    notes: str | None = None
    tag_ids: list[uuid.UUID] | None = None
    vocabulary_ids: list[uuid.UUID] | None = None

    @field_validator("title", "source_type")
    @classmethod
    def strip_if_provided(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty")
        return cleaned

    @field_validator("url", "description", "notes")
    @classmethod
    def normalize_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None


class SourceOut(BaseModel):
    id: uuid.UUID
    title: str
    source_type: str
    url: str | None
    description: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    tags: list[TagOut] = Field(default_factory=list)
    vocabularies: list[SourceLinkedVocabularyOut] = Field(default_factory=list)
    vocabulary_count: int = 0
