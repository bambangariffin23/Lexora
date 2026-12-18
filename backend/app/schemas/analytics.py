from datetime import date
import uuid

from pydantic import BaseModel, Field


class RatingCountOut(BaseModel):
    rating: str
    count: int


class BucketCountOut(BaseModel):
    label: str
    count: int


class DailyActivityOut(BaseModel):
    activity_date: date
    reviews_count: int
    passed_count: int
    failed_count: int


class GoalAchievementDayOut(BaseModel):
    activity_date: date
    target_new_words: int
    learned_new_words: int


class EfSummaryOut(BaseModel):
    average_ef: float | None
    min_ef: float | None
    max_ef: float | None
    average_delta_per_review: float | None


class AgainVocabularyStatOut(BaseModel):
    vocabulary_id: uuid.UUID
    word: str
    part_of_speech: str | None
    again_count: int
    total_reviews: int
    easiness_factor: float
    interval_days: int


class DailyGrammarActivityOut(BaseModel):
    activity_date: date
    attempts_count: int
    correct_count: int
    incorrect_count: int


class DrillMistakeStatOut(BaseModel):
    drill_id: uuid.UUID
    drill_title: str
    incorrect_count: int
    total_attempts: int


class CategoryCountOut(BaseModel):
    category_name: str
    count: int


class ErrorPeriodComparisonOut(BaseModel):
    current_7d_count: int
    previous_7d_count: int
    has_sufficient_comparison_data: bool
    note: str


class MetricDefinitionSummaryOut(BaseModel):
    name: str
    source: str
    formula: str
    limitation: str
    status: str


class AnalyticsSummaryOut(BaseModel):
    timezone: str
    # Vocabulary & SRS domain (strictly separated from grammar)
    total_vocabularies: int
    active_vocabularies: int
    archived_vocabularies: int
    learned_vocabularies: int
    unlearned_vocabularies: int
    total_reviews: int
    review_passed_count: int
    review_failed_count: int
    review_pass_rate_percent: float | None
    average_easiness_factor: float | None
    ef_summary: EfSummaryOut
    interval_distribution: list[BucketCountOut]
    rating_distribution: list[RatingCountOut]
    daily_review_activity: list[DailyActivityOut]
    goal_vs_achievement_14d: list[GoalAchievementDayOut]
    again_heavy_vocabularies: list[AgainVocabularyStatOut]
    # Grammar & Error domain (separate)
    grammar_total_attempts: int
    grammar_graded_attempts: int
    grammar_correct_attempts: int
    grammar_incorrect_attempts: int
    grammar_pending_self_grade: int
    grammar_accuracy_percent: float | None
    daily_grammar_activity: list[DailyGrammarActivityOut]
    grammar_mistakes_by_drill: list[DrillMistakeStatOut]
    error_total_count: int
    top_error_category: str | None
    errors_by_category: list[CategoryCountOut]
    error_period_comparison: ErrorPeriodComparisonOut
    metric_definitions: list[MetricDefinitionSummaryOut] = Field(default_factory=list)
    metric_notes: list[str] = Field(default_factory=list)
