from datetime import date, datetime
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.source import VocabularySource, VocabularyTag
from app.models.srs import ReviewLog, SrsProgress
from app.models.user import DailyGoal
from app.models.vocabulary import Vocabulary, VocabularyMeaning


def get_daily_goal_override(db: Session, user_id: uuid.UUID, goal_date: date) -> DailyGoal | None:
    stmt = select(DailyGoal).where(DailyGoal.user_id == user_id, DailyGoal.goal_date == goal_date)
    return db.execute(stmt).scalar_one_or_none()


def get_review_by_idempotency_key(
    db: Session, user_id: uuid.UUID, idempotency_key: str
) -> ReviewLog | None:
    stmt = (
        select(ReviewLog)
        .options(joinedload(ReviewLog.srs_progress))
        .where(ReviewLog.user_id == user_id, ReviewLog.idempotency_key == idempotency_key)
    )
    return db.execute(stmt).scalar_one_or_none()


def get_srs_progress_for_update(
    db: Session, user_id: uuid.UUID, vocabulary_id: uuid.UUID
) -> SrsProgress | None:
    stmt = (
        select(SrsProgress)
        .where(SrsProgress.user_id == user_id, SrsProgress.vocabulary_id == vocabulary_id)
        .with_for_update()
    )
    return db.execute(stmt).scalar_one_or_none()


def get_due_srs_cards(
    db: Session, user_id: uuid.UUID, now_utc: datetime
) -> list[tuple[SrsProgress, Vocabulary]]:
    stmt = (
        select(SrsProgress, Vocabulary)
        .join(Vocabulary, Vocabulary.id == SrsProgress.vocabulary_id)
        .options(
            joinedload(Vocabulary.meaning_links).joinedload(VocabularyMeaning.meaning),
            joinedload(Vocabulary.forms),
            joinedload(Vocabulary.collocations),
            joinedload(Vocabulary.examples),
            joinedload(Vocabulary.source_links).joinedload(VocabularySource.source),
            joinedload(Vocabulary.tag_links).joinedload(VocabularyTag.tag),
            joinedload(Vocabulary.tense_links),
        )
        .where(
            SrsProgress.user_id == user_id,
            Vocabulary.user_id == user_id,
            Vocabulary.status == "active",
            SrsProgress.next_review_at <= now_utc,
        )
        .order_by(SrsProgress.next_review_at.asc())
    )
    rows = db.execute(stmt).unique().all()
    return [(row[0], row[1]) for row in rows]


def get_unlearned_active_vocabularies(
    db: Session, user_id: uuid.UUID, limit: int
) -> list[Vocabulary]:
    if limit <= 0:
        return []
    learned_subq = select(SrsProgress.vocabulary_id).where(SrsProgress.user_id == user_id)
    stmt = (
        select(Vocabulary)
        .options(
            joinedload(Vocabulary.meaning_links).joinedload(VocabularyMeaning.meaning),
            joinedload(Vocabulary.forms),
            joinedload(Vocabulary.collocations),
            joinedload(Vocabulary.examples),
            joinedload(Vocabulary.source_links).joinedload(VocabularySource.source),
            joinedload(Vocabulary.tag_links).joinedload(VocabularyTag.tag),
            joinedload(Vocabulary.tense_links),
        )
        .where(
            Vocabulary.user_id == user_id,
            Vocabulary.status == "active",
            ~Vocabulary.id.in_(learned_subq),
        )
        .order_by(Vocabulary.created_at.asc())
        .limit(limit)
    )
    return list(db.execute(stmt).unique().scalars().all())


def list_user_review_logs(
    db: Session, user_id: uuid.UUID, *, vocabulary_id: uuid.UUID | None = None, limit: int = 50
) -> list[tuple[ReviewLog, Vocabulary]]:
    stmt = (
        select(ReviewLog, Vocabulary)
        .join(SrsProgress, SrsProgress.id == ReviewLog.srs_progress_id)
        .join(Vocabulary, Vocabulary.id == SrsProgress.vocabulary_id)
        .where(ReviewLog.user_id == user_id)
    )
    if vocabulary_id is not None:
        stmt = stmt.where(SrsProgress.vocabulary_id == vocabulary_id)
    stmt = stmt.order_by(ReviewLog.reviewed_at.desc()).limit(limit)
    rows = db.execute(stmt).all()
    return [(row[0], row[1]) for row in rows]
