from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.models.grammar import Drill, DrillAttempt, DrillItem, ErrorCategory, ErrorLog
from app.models.source import Source, Tag
from app.models.srs import ReviewLog, SrsProgress
from app.models.user import DailyGoal, User
from app.models.vocabulary import Vocabulary
from app.repositories.error_repository import get_user_error_counts_by_category

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


class DashboardActivityOut(BaseModel):
    activity_type: str
    title: str
    detail: str
    occurred_at: datetime


class DashboardSummaryOut(BaseModel):
    total_vocabularies: int
    active_vocabularies: int
    archived_vocabularies: int
    learned_vocabularies: int
    new_available_vocabularies: int
    sources_count: int
    tags_count: int
    due_reviews_count: int
    reviews_completed_today: int
    daily_new_word_goal: int
    learned_today_count: int
    timezone: str
    grammar_total_attempts: int
    grammar_correct_attempts: int
    grammar_accuracy_percent: float | None
    error_total_count: int
    top_error_category: str | None
    recent_activities: list[DashboardActivityOut] = Field(default_factory=list)


@router.get("/summary", response_model=DashboardSummaryOut)
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardSummaryOut:
    tz_name = current_user.settings.timezone if current_user.settings else "UTC"
    default_goal = current_user.settings.default_daily_new_word_goal if current_user.settings else 10
    tz = ZoneInfo(tz_name)

    now_utc = datetime.now(timezone.utc)
    local_today = now_utc.astimezone(tz).date()
    day_start_utc = datetime.combine(local_today, time.min, tzinfo=tz).astimezone(timezone.utc)
    day_end_utc = datetime.combine(local_today + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc)

    active_count = db.execute(
        select(func.count(Vocabulary.id)).where(Vocabulary.user_id == current_user.id, Vocabulary.status == "active")
    ).scalar_one()
    archived_count = db.execute(
        select(func.count(Vocabulary.id)).where(Vocabulary.user_id == current_user.id, Vocabulary.status == "archived")
    ).scalar_one()
    total_vocab = active_count + archived_count

    learned_vocabularies = db.execute(
        select(func.count(SrsProgress.id)).where(SrsProgress.user_id == current_user.id)
    ).scalar_one()

    learned_subq = select(SrsProgress.vocabulary_id).where(SrsProgress.user_id == current_user.id)
    new_available_vocabularies = db.execute(
        select(func.count(Vocabulary.id)).where(
            Vocabulary.user_id == current_user.id,
            Vocabulary.status == "active",
            ~Vocabulary.id.in_(learned_subq),
        )
    ).scalar_one()

    sources_count = db.execute(
        select(func.count(Source.id)).where(Source.user_id == current_user.id)
    ).scalar_one()
    tags_count = db.execute(
        select(func.count(Tag.id)).where(Tag.user_id == current_user.id)
    ).scalar_one()

    due_reviews_count = db.execute(
        select(func.count(SrsProgress.id))
        .join(Vocabulary, Vocabulary.id == SrsProgress.vocabulary_id)
        .where(
            SrsProgress.user_id == current_user.id,
            Vocabulary.status == "active",
            SrsProgress.next_review_at <= now_utc,
        )
    ).scalar_one()

    reviews_completed_today = db.execute(
        select(func.count(ReviewLog.id)).where(
            ReviewLog.user_id == current_user.id,
            ReviewLog.reviewed_at >= day_start_utc,
            ReviewLog.reviewed_at < day_end_utc,
        )
    ).scalar_one()

    override_goal = db.execute(
        select(DailyGoal.new_word_goal).where(
            DailyGoal.user_id == current_user.id,
            DailyGoal.goal_date == local_today,
        )
    ).scalar_one_or_none()
    daily_goal = override_goal if override_goal is not None else default_goal

    learned_today_count = db.execute(
        select(func.count(SrsProgress.id)).where(
            SrsProgress.user_id == current_user.id,
            SrsProgress.created_at >= day_start_utc,
            SrsProgress.created_at < day_end_utc,
        )
    ).scalar_one()

    # Separate Grammar & Error Notebook summary
    grammar_total = db.execute(
        select(func.count(DrillAttempt.id)).where(DrillAttempt.user_id == current_user.id)
    ).scalar_one()
    grammar_correct = db.execute(
        select(func.count(DrillAttempt.id)).where(
            DrillAttempt.user_id == current_user.id,
            DrillAttempt.is_correct.is_(True),
        )
    ).scalar_one()
    grammar_incorrect = db.execute(
        select(func.count(DrillAttempt.id)).where(
            DrillAttempt.user_id == current_user.id,
            DrillAttempt.is_correct.is_(False),
        )
    ).scalar_one()
    grammar_graded = grammar_correct + grammar_incorrect
    grammar_acc = round((grammar_correct / grammar_graded) * 100, 1) if grammar_graded > 0 else None

    error_total = db.execute(
        select(func.count(ErrorLog.id)).where(ErrorLog.user_id == current_user.id)
    ).scalar_one()
    err_cats = get_user_error_counts_by_category(db, current_user.id)
    top_err_cat = err_cats[0][0].name if err_cats and err_cats[0][1] > 0 else None

    # Recent factual activity feed (user-scoped)
    activities: list[DashboardActivityOut] = []

    recent_reviews = db.execute(
        select(ReviewLog, Vocabulary)
        .join(SrsProgress, SrsProgress.id == ReviewLog.srs_progress_id)
        .join(Vocabulary, Vocabulary.id == SrsProgress.vocabulary_id)
        .where(ReviewLog.user_id == current_user.id)
        .order_by(ReviewLog.reviewed_at.desc())
        .limit(4)
    ).all()
    for log, vocab in recent_reviews:
        activities.append(
            DashboardActivityOut(
                activity_type="srs_review",
                title=f"Ulasan SRS: {vocab.word}",
                detail=f"Rating {log.rating} (interval {log.interval_after} hari)",
                occurred_at=log.reviewed_at,
            )
        )

    recent_drills = db.execute(
        select(DrillAttempt, DrillItem, Drill)
        .join(DrillItem, DrillItem.id == DrillAttempt.drill_item_id)
        .join(Drill, Drill.id == DrillItem.drill_id)
        .where(DrillAttempt.user_id == current_user.id)
        .order_by(DrillAttempt.attempted_at.desc())
        .limit(4)
    ).all()
    for att, _, drill in recent_drills:
        status_label = (
            "Benar" if att.is_correct is True else "Salah" if att.is_correct is False else "Menunggu self-grade"
        )
        activities.append(
            DashboardActivityOut(
                activity_type="grammar_drill",
                title=f"Latihan: {drill.title}",
                detail=f"Jawaban '{att.submitted_answer}' ({status_label})",
                occurred_at=att.attempted_at,
            )
        )

    recent_errors = db.execute(
        select(ErrorLog, ErrorCategory)
        .join(ErrorCategory, ErrorCategory.id == ErrorLog.error_category_id)
        .where(ErrorLog.user_id == current_user.id)
        .order_by(ErrorLog.created_at.desc())
        .limit(3)
    ).all()
    for err, cat in recent_errors:
        activities.append(
            DashboardActivityOut(
                activity_type="error_log",
                title=f"Error Notebook: {cat.name}",
                detail=f"'{err.incorrect_answer}' -> '{err.corrected_answer or '-'}'",
                occurred_at=err.created_at,
            )
        )

    recent_vocabs = db.execute(
        select(Vocabulary)
        .where(Vocabulary.user_id == current_user.id)
        .order_by(Vocabulary.created_at.desc())
        .limit(3)
    ).scalars().all()
    for v in recent_vocabs:
        activities.append(
            DashboardActivityOut(
                activity_type="vocabulary",
                title=f"Kosakata baru: {v.word}",
                detail=f"Status: {v.status}",
                occurred_at=v.created_at,
            )
        )

    activities.sort(key=lambda a: a.occurred_at, reverse=True)

    return DashboardSummaryOut(
        total_vocabularies=int(total_vocab),
        active_vocabularies=int(active_count),
        archived_vocabularies=int(archived_count),
        learned_vocabularies=int(learned_vocabularies),
        new_available_vocabularies=int(new_available_vocabularies),
        sources_count=int(sources_count),
        tags_count=int(tags_count),
        due_reviews_count=int(due_reviews_count),
        reviews_completed_today=int(reviews_completed_today),
        daily_new_word_goal=int(daily_goal),
        learned_today_count=int(learned_today_count),
        timezone=tz_name,
        grammar_total_attempts=int(grammar_total),
        grammar_correct_attempts=int(grammar_correct),
        grammar_accuracy_percent=grammar_acc,
        error_total_count=int(error_total),
        top_error_category=top_err_cat,
        recent_activities=activities[:8],
    )
