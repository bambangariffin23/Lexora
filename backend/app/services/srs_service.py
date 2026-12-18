from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.srs import ReviewLog, SrsProgress
from app.models.user import DailyGoal, User
from app.models.vocabulary import Vocabulary
from app.repositories.srs_repository import (
    get_daily_goal_override,
    get_review_by_idempotency_key,
    get_srs_progress_for_update,
)
from app.services.srs_engine import RatingType, Sm2State, calculate_sm2


def get_local_day_bounds_utc(user_timezone: str, now_utc: datetime | None = None) -> tuple[date, datetime, datetime]:
    """Return (local_date, day_start_utc, day_end_utc) for the given IANA timezone."""
    ref_utc = now_utc or datetime.now(timezone.utc)
    if ref_utc.tzinfo is None:
        ref_utc = ref_utc.replace(tzinfo=timezone.utc)
    tz = ZoneInfo(user_timezone)
    local_date = ref_utc.astimezone(tz).date()
    day_start_utc = datetime.combine(local_date, time.min, tzinfo=tz).astimezone(timezone.utc)
    day_end_utc = datetime.combine(local_date + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc)
    return local_date, day_start_utc, day_end_utc


def get_effective_daily_goal(db: Session, user: User, local_date: date) -> int:
    override = get_daily_goal_override(db, user.id, local_date)
    if override is not None:
        return override.new_word_goal
    return user.settings.default_daily_new_word_goal if user.settings else 10


def count_learned_today(db: Session, user: User, day_start_utc: datetime, day_end_utc: datetime) -> int:
    return db.execute(
        select(func.count(SrsProgress.id)).where(
            SrsProgress.user_id == user.id,
            SrsProgress.created_at >= day_start_utc,
            SrsProgress.created_at < day_end_utc,
        )
    ).scalar_one()


def submit_review_transaction(
    db: Session,
    *,
    user: User,
    vocabulary_id,
    rating: RatingType,
    idempotency_key: str,
    response_time_ms: int | None = None,
    reviewed_at: datetime | None = None,
) -> tuple[SrsProgress, ReviewLog, bool]:
    """Execute SM-2 review update and append-only review log in a single atomic transaction."""
    vocab = db.execute(
        select(Vocabulary).where(Vocabulary.id == vocabulary_id, Vocabulary.user_id == user.id)
    ).scalar_one_or_none()
    if vocab is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vocabulary not found")
    if vocab.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Archived vocabulary cannot be reviewed",
        )

    existing_log = get_review_by_idempotency_key(db, user.id, idempotency_key)
    if existing_log is not None:
        return existing_log.srs_progress, existing_log, True

    user_tz = user.settings.timezone if user.settings else "UTC"
    now_utc = reviewed_at or datetime.now(timezone.utc)

    progress = get_srs_progress_for_update(db, user.id, vocab.id)
    current_state = (
        Sm2State(
            repetition=progress.repetition,
            easiness_factor=progress.easiness_factor,
            interval_days=progress.interval_days,
        )
        if progress is not None
        else None
    )

    sm2 = calculate_sm2(
        rating=rating,
        current_state=current_state,
        reviewed_at=now_utc,
        user_timezone=user_tz,
    )

    if progress is None:
        progress = SrsProgress(
            user_id=user.id,
            vocabulary_id=vocab.id,
            repetition=sm2.repetition_after,
            easiness_factor=sm2.ef_after,
            interval_days=sm2.interval_after,
            next_review_at=sm2.next_review_at,
            last_reviewed_at=now_utc,
            created_at=now_utc,
        )
        db.add(progress)
        db.flush()
        next_review_before = None
    else:
        next_review_before = progress.next_review_at
        progress.repetition = sm2.repetition_after
        progress.easiness_factor = sm2.ef_after
        progress.interval_days = sm2.interval_after
        progress.next_review_at = sm2.next_review_at
        progress.last_reviewed_at = now_utc
        db.add(progress)

    log = ReviewLog(
        user_id=user.id,
        srs_progress_id=progress.id,
        idempotency_key=idempotency_key,
        rating=sm2.rating,
        quality=sm2.quality,
        response_time_ms=response_time_ms,
        reviewed_at=now_utc,
        repetition_before=sm2.repetition_before,
        repetition_after=sm2.repetition_after,
        interval_before=sm2.interval_before,
        interval_after=sm2.interval_after,
        ef_before=sm2.ef_before,
        ef_after=sm2.ef_after,
        next_review_at_before=next_review_before,
        next_review_at_after=sm2.next_review_at,
    )
    db.add(log)
    db.commit()
    db.refresh(progress)
    db.refresh(log)
    return progress, log, False
