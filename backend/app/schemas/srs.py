from datetime import date, datetime
from typing import Literal
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator

from app.schemas.vocabulary import VocabularyOut


class UserSettingsOut(BaseModel):
    timezone: str
    default_daily_new_word_goal: int


class UserSettingsUpdate(BaseModel):
    timezone: str | None = Field(default=None, max_length=64)
    default_daily_new_word_goal: int | None = Field(default=None, ge=0, le=500)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        try:
            ZoneInfo(cleaned)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Invalid IANA timezone: {cleaned}") from exc
        return cleaned


class DailyGoalUpsert(BaseModel):
    new_word_goal: int = Field(ge=0, le=500)


class DailyGoalOut(BaseModel):
    goal_date: date
    new_word_goal: int
    is_override: bool
    learned_today_count: int
    remaining_new_quota: int


class SrsProgressOut(BaseModel):
    id: uuid.UUID
    vocabulary_id: uuid.UUID
    repetition: int
    easiness_factor: float
    interval_days: int
    next_review_at: datetime
    last_reviewed_at: datetime | None


class SrsQueueItemOut(BaseModel):
    card_type: Literal["due", "new"]
    vocabulary: VocabularyOut
    srs_progress: SrsProgressOut | None = None


class SrsQueueOut(BaseModel):
    due_count: int
    new_available_count: int
    daily_goal: int
    learned_today_count: int
    remaining_new_quota: int
    items: list[SrsQueueItemOut]


class SrsReviewRequest(BaseModel):
    vocabulary_id: uuid.UUID
    rating: Literal["Again", "Hard", "Good", "Easy"]
    response_time_ms: int | None = Field(default=None, ge=0)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)


class ReviewLogOut(BaseModel):
    id: uuid.UUID
    srs_progress_id: uuid.UUID
    vocabulary_id: uuid.UUID
    word: str
    rating: str
    quality: int
    response_time_ms: int | None
    reviewed_at: datetime
    repetition_before: int
    repetition_after: int
    interval_before: int
    interval_after: int
    ef_before: float
    ef_after: float
    next_review_at_before: datetime | None
    next_review_at_after: datetime


class SrsReviewResponse(BaseModel):
    idempotent_replay: bool
    srs_progress: SrsProgressOut
    review_log: ReviewLogOut
