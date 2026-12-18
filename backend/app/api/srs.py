from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_csrf
from app.api.vocabularies import _serialize_vocabularies
from app.core.database import get_db
from app.models.srs import SrsProgress
from app.models.user import User, UserSession
from app.models.vocabulary import Vocabulary
from app.repositories.srs_repository import (
    get_due_srs_cards,
    get_unlearned_active_vocabularies,
    list_user_review_logs,
)
from app.schemas.srs import (
    ReviewLogOut,
    SrsProgressOut,
    SrsQueueItemOut,
    SrsQueueOut,
    SrsReviewRequest,
    SrsReviewResponse,
)
from app.services.srs_service import (
    count_learned_today,
    get_effective_daily_goal,
    get_local_day_bounds_utc,
    submit_review_transaction,
)

router = APIRouter(prefix="/srs", tags=["srs"])


def _to_progress_out(progress: SrsProgress) -> SrsProgressOut:
    return SrsProgressOut(
        id=progress.id,
        vocabulary_id=progress.vocabulary_id,
        repetition=progress.repetition,
        easiness_factor=progress.easiness_factor,
        interval_days=progress.interval_days,
        next_review_at=progress.next_review_at,
        last_reviewed_at=progress.last_reviewed_at,
    )


@router.get("/queue", response_model=SrsQueueOut)
def get_srs_queue(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SrsQueueOut:
    """Return due review cards first, followed by new active words up to remaining daily quota."""
    tz_name = current_user.settings.timezone if current_user.settings else "UTC"
    now_utc = datetime.now(timezone.utc)
    local_today, day_start_utc, day_end_utc = get_local_day_bounds_utc(tz_name, now_utc)

    daily_goal = get_effective_daily_goal(db, current_user, local_today)
    learned_today = count_learned_today(db, current_user, day_start_utc, day_end_utc)
    remaining_new_quota = max(0, daily_goal - learned_today)

    due_pairs = get_due_srs_cards(db, current_user.id, now_utc)
    new_vocabs = get_unlearned_active_vocabularies(db, current_user.id, remaining_new_quota)

    all_vocabs = [v for _, v in due_pairs] + new_vocabs
    serialized_map = {v.id: v for v in _serialize_vocabularies(db, all_vocabs)}

    items: list[SrsQueueItemOut] = []
    for progress, vocab in due_pairs:
        items.append(
            SrsQueueItemOut(
                card_type="due",
                vocabulary=serialized_map[vocab.id],
                srs_progress=_to_progress_out(progress),
            )
        )
    for vocab in new_vocabs:
        items.append(
            SrsQueueItemOut(
                card_type="new",
                vocabulary=serialized_map[vocab.id],
                srs_progress=None,
            )
        )

    return SrsQueueOut(
        due_count=len(due_pairs),
        new_available_count=len(new_vocabs),
        daily_goal=daily_goal,
        learned_today_count=learned_today,
        remaining_new_quota=remaining_new_quota,
        items=items,
    )


@router.post("/reviews", response_model=SrsReviewResponse)
def submit_review(
    payload: SrsReviewRequest,
    session: UserSession = Depends(require_csrf),
    header_idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
) -> SrsReviewResponse:
    """Submit a flashcard rating, update SM-2 progress, and append one review log atomically."""
    idem_key = (payload.idempotency_key or header_idempotency_key or "").strip()
    if not idem_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="idempotency_key or Idempotency-Key header is required",
        )

    progress, log, is_replay = submit_review_transaction(
        db,
        user=session.user,
        vocabulary_id=payload.vocabulary_id,
        rating=payload.rating,
        idempotency_key=idem_key,
        response_time_ms=payload.response_time_ms,
    )
    vocab = db.execute(select(Vocabulary).where(Vocabulary.id == progress.vocabulary_id)).scalar_one()

    return SrsReviewResponse(
        idempotent_replay=is_replay,
        srs_progress=_to_progress_out(progress),
        review_log=ReviewLogOut(
            id=log.id,
            srs_progress_id=log.srs_progress_id,
            vocabulary_id=progress.vocabulary_id,
            word=vocab.word,
            rating=log.rating,
            quality=log.quality,
            response_time_ms=log.response_time_ms,
            reviewed_at=log.reviewed_at,
            repetition_before=log.repetition_before,
            repetition_after=log.repetition_after,
            interval_before=log.interval_before,
            interval_after=log.interval_after,
            ef_before=log.ef_before,
            ef_after=log.ef_after,
            next_review_at_before=log.next_review_at_before,
            next_review_at_after=log.next_review_at_after,
        ),
    )


@router.get("/history", response_model=list[ReviewLogOut])
def get_review_history(
    vocabulary_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReviewLogOut]:
    """List append-only review history for the authenticated user."""
    rows = list_user_review_logs(db, current_user.id, vocabulary_id=vocabulary_id, limit=limit)
    return [
        ReviewLogOut(
            id=log.id,
            srs_progress_id=log.srs_progress_id,
            vocabulary_id=vocab.id,
            word=vocab.word,
            rating=log.rating,
            quality=log.quality,
            response_time_ms=log.response_time_ms,
            reviewed_at=log.reviewed_at,
            repetition_before=log.repetition_before,
            repetition_after=log.repetition_after,
            interval_before=log.interval_before,
            interval_after=log.interval_after,
            ef_before=log.ef_before,
            ef_after=log.ef_after,
            next_review_at_before=log.next_review_at_before,
            next_review_at_after=log.next_review_at_after,
        )
        for log, vocab in rows
    ]
