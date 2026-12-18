from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.source import TagOut


class MeaningCreate(BaseModel):
    meaning_en: str | None = None
    meaning_id: str | None = None

    @field_validator("meaning_en", "meaning_id")
    @classmethod
    def clean_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None

    @model_validator(mode="after")
    def require_at_least_one(self) -> "MeaningCreate":
        if not self.meaning_en and not self.meaning_id:
            raise ValueError("At least meaning_en or meaning_id must be provided")
        return self


class MeaningUpdate(MeaningCreate):
    pass


class MeaningOut(BaseModel):
    id: uuid.UUID
    meaning_en: str | None
    meaning_id: str | None
    is_system: bool
    user_id: uuid.UUID | None
    created_at: datetime


class VocabularyFormIn(BaseModel):
    form_type: str = Field(min_length=1, max_length=20)
    form_value: str = Field(min_length=1, max_length=255)

    @field_validator("form_type", "form_value")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Form field cannot be empty")
        return cleaned


class VocabularyFormOut(BaseModel):
    id: uuid.UUID
    form_type: str
    form_value: str


class CollocationIn(BaseModel):
    phrase: str = Field(min_length=1, max_length=255)
    meaning: str | None = None
    notes: str | None = None

    @field_validator("phrase")
    @classmethod
    def strip_phrase(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Collocation phrase cannot be empty")
        return cleaned

    @field_validator("meaning", "notes")
    @classmethod
    def clean_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None


class CollocationOut(BaseModel):
    id: uuid.UUID
    phrase: str
    meaning: str | None
    notes: str | None


class ExampleIn(BaseModel):
    example_en: str = Field(min_length=1)
    example_id: str | None = None
    notes: str | None = None
    source_id: uuid.UUID | None = None
    tense_pattern_id: uuid.UUID | None = None

    @field_validator("example_en")
    @classmethod
    def strip_en(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("example_en cannot be empty")
        return cleaned

    @field_validator("example_id", "notes")
    @classmethod
    def clean_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None


class ExampleOut(BaseModel):
    id: uuid.UUID
    example_en: str
    example_id: str | None
    notes: str | None
    source_id: uuid.UUID | None
    source_title: str | None = None
    tense_pattern_id: uuid.UUID | None
    tense_pattern_name: str | None = None


class LinkedSourceSummary(BaseModel):
    id: uuid.UUID
    title: str
    source_type: str


class LinkedTenseSummary(BaseModel):
    id: uuid.UUID
    name: str
    pattern: str | None


class VocabularyCreate(BaseModel):
    word: str = Field(min_length=1, max_length=255)
    part_of_speech: str | None = Field(default=None, max_length=50)
    is_stative: bool = False
    status: Literal["active", "archived"] = "active"
    meaning_ids: list[uuid.UUID] = Field(default_factory=list)
    new_meanings: list[MeaningCreate] = Field(default_factory=list)
    forms: list[VocabularyFormIn] = Field(default_factory=list)
    collocations: list[CollocationIn] = Field(default_factory=list)
    examples: list[ExampleIn] = Field(default_factory=list)
    source_ids: list[uuid.UUID] = Field(default_factory=list)
    tag_ids: list[uuid.UUID] = Field(default_factory=list)
    tense_pattern_ids: list[uuid.UUID] = Field(default_factory=list)

    @field_validator("word")
    @classmethod
    def clean_word(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Word cannot be empty")
        return cleaned

    @field_validator("part_of_speech")
    @classmethod
    def clean_pos(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        return cleaned if cleaned else None


class VocabularyUpdate(BaseModel):
    word: str | None = Field(default=None, min_length=1, max_length=255)
    part_of_speech: str | None = Field(default=None, max_length=50)
    is_stative: bool | None = None
    status: Literal["active", "archived"] | None = None
    meaning_ids: list[uuid.UUID] | None = None
    new_meanings: list[MeaningCreate] | None = None
    forms: list[VocabularyFormIn] | None = None
    collocations: list[CollocationIn] | None = None
    examples: list[ExampleIn] | None = None
    source_ids: list[uuid.UUID] | None = None
    tag_ids: list[uuid.UUID] | None = None
    tense_pattern_ids: list[uuid.UUID] | None = None

    @field_validator("word")
    @classmethod
    def clean_word(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Word cannot be empty")
        return cleaned

    @field_validator("part_of_speech")
    @classmethod
    def clean_pos(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        return cleaned if cleaned else None


class VocabularyOut(BaseModel):
    id: uuid.UUID
    word: str
    part_of_speech: str | None
    is_stative: bool
    status: str
    created_at: datetime
    updated_at: datetime
    meanings: list[MeaningOut] = Field(default_factory=list)
    forms: list[VocabularyFormOut] = Field(default_factory=list)
    collocations: list[CollocationOut] = Field(default_factory=list)
    examples: list[ExampleOut] = Field(default_factory=list)
    sources: list[LinkedSourceSummary] = Field(default_factory=list)
    tags: list[TagOut] = Field(default_factory=list)
    tense_patterns: list[LinkedTenseSummary] = Field(default_factory=list)
