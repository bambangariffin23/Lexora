from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, Field, field_validator

from app.services.grammar_engine import QuestionType


class GrammarMaterialLinkedVocabularyOut(BaseModel):
    id: uuid.UUID
    word: str
    part_of_speech: str | None
    status: str


class GrammarMaterialLinkedExampleOut(BaseModel):
    id: uuid.UUID
    vocabulary_id: uuid.UUID
    word: str
    example_en: str
    example_id: str | None


class GrammarMaterialOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    pattern: str | None
    reference_examples: dict[str, list[str]] = Field(default_factory=dict)
    linked_vocabularies_count: int = 0
    linked_examples_count: int = 0


class GrammarMaterialDetailOut(GrammarMaterialOut):
    vocabularies: list[GrammarMaterialLinkedVocabularyOut] = Field(default_factory=list)
    examples: list[GrammarMaterialLinkedExampleOut] = Field(default_factory=list)


class DrillItemCreate(BaseModel):
    prompt: str = Field(min_length=1)
    question_type: QuestionType
    accepted_answers: list[str] = Field(min_length=1)
    options: list[str] | None = None
    explanation: str | None = None
    ambiguity_flag: bool = False

    @field_validator("prompt")
    @classmethod
    def clean_prompt(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Prompt cannot be empty")
        return cleaned

    @field_validator("accepted_answers")
    @classmethod
    def clean_answers(cls, values: list[str]) -> list[str]:
        cleaned = [v.strip() for v in values if v and v.strip()]
        if not cleaned:
            raise ValueError("At least one non-empty accepted answer is required")
        return cleaned

    @field_validator("options")
    @classmethod
    def clean_options(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        cleaned = [v.strip() for v in values if v and v.strip()]
        return cleaned if cleaned else None


class DrillCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    items: list[DrillItemCreate] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Title cannot be empty")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_desc(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None


class DrillItemOut(BaseModel):
    id: uuid.UUID
    drill_id: uuid.UUID
    prompt: str
    question_type: str
    options: list[str] | None = None
    ambiguity_flag: bool


class DrillSummaryOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    is_system: bool
    item_count: int
    created_at: datetime


class DrillDetailOut(DrillSummaryOut):
    items: list[DrillItemOut] = Field(default_factory=list)


class DrillAttemptRequest(BaseModel):
    submitted_answer: str = Field(min_length=1)
    self_grade: bool | None = None

    @field_validator("submitted_answer")
    @classmethod
    def clean_answer(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Submitted answer cannot be empty")
        return cleaned


class SelfGradeRequest(BaseModel):
    is_correct: bool


class DrillAttemptResultOut(BaseModel):
    id: uuid.UUID
    drill_item_id: uuid.UUID
    drill_id: uuid.UUID
    drill_title: str
    prompt: str
    question_type: str
    submitted_answer: str
    is_correct: bool | None
    feedback: str | None
    explanation: str | None
    accepted_answers: list[str]
    ambiguity_flag: bool
    attempted_at: datetime


class GrammarStatsOut(BaseModel):
    total_attempts: int
    graded_attempts: int
    correct_attempts: int
    incorrect_attempts: int
    pending_self_grade: int
    accuracy_percent: float | None
