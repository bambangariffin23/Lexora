from datetime import datetime
import uuid

from pydantic import BaseModel, Field, field_validator


class ErrorCategoryOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None


class ErrorLogCreate(BaseModel):
    error_category_id: uuid.UUID
    drill_attempt_id: uuid.UUID | None = None
    incorrect_answer: str = Field(min_length=1)
    corrected_answer: str | None = None
    notes: str | None = None

    @field_validator("incorrect_answer")
    @classmethod
    def clean_incorrect(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("incorrect_answer cannot be empty")
        return cleaned

    @field_validator("corrected_answer", "notes")
    @classmethod
    def clean_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None


class ErrorLogUpdate(BaseModel):
    error_category_id: uuid.UUID | None = None
    incorrect_answer: str | None = Field(default=None, min_length=1)
    corrected_answer: str | None = None
    notes: str | None = None

    @field_validator("incorrect_answer")
    @classmethod
    def clean_incorrect(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("incorrect_answer cannot be empty")
        return cleaned

    @field_validator("corrected_answer", "notes")
    @classmethod
    def clean_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None


class ErrorLogOut(BaseModel):
    id: uuid.UUID
    error_category_id: uuid.UUID
    error_category_name: str
    drill_attempt_id: uuid.UUID | None
    drill_title: str | None = None
    drill_prompt: str | None = None
    incorrect_answer: str
    corrected_answer: str | None
    notes: str | None
    created_at: datetime


class CategoryErrorCountOut(BaseModel):
    error_category_id: uuid.UUID
    name: str
    description: str | None
    count: int


class FrequentMistakeOut(BaseModel):
    incorrect_answer: str
    error_category_name: str
    occurrences: int


class ErrorSummaryOut(BaseModel):
    total_errors: int
    by_category: list[CategoryErrorCountOut]
    recent_errors: list[ErrorLogOut]
    frequent_mistakes: list[FrequentMistakeOut]
