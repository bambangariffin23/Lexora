from datetime import date, datetime
import uuid

from pydantic import BaseModel, Field


class RatingCountOut(BaseModel):
    rating: str
    count: int


class DailyActivityOut(BaseModel):
    activity_date: date
    reviews_count: int
    passed_count: int


class AgainVocabularyStatOut(BaseModel):
    vocabulary_id: uuid.UUID
    word: str
    part_of_speech: str | None
    again_count: int
    total_reviews: int
    easiness_factor: float
    interval_days: int


class CategoryCountOut(BaseModel):
    category_name: str
    count: int


class AnalyticsSummaryOut(BaseModel):
    timezone: str
    # Vocabulary & SRS domain (strictly separated from grammar)
    total_vocabularies: int
    active_vocabularies: int
    archived_vocabularies: int
    learned_vocabularies: int
    unlearned_vocabularies: int
    total_reviews: int
    review_pass_rate_percent: float | None
    average_easiness_factor: float | None
    rating_distribution: list[RatingCountOut]
    daily_review_activity: list[DailyActivityOut]
    again_heavy_vocabularies: list[AgainVocabularyStatOut]
    # Grammar & Error domain (separate)
    grammar_total_attempts: int
    grammar_accuracy_percent: float | None
    error_total_count: int
    errors_by_category: list[CategoryCountOut]
    metric_notes: list[str] = Field(default_factory=list)
