import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.source import SourceTag, VocabularySource, VocabularyTag
from app.models.vocabulary import (
    Collocation,
    Meaning,
    TensePattern,
    Vocabulary,
    VocabularyMeaning,
    VocabularyTensePattern,
)


def normalize_pos(part_of_speech: str | None) -> str:
    if part_of_speech is None:
        return ""
    return part_of_speech.strip().lower()


def list_accessible_meanings(
    db: Session, user_id: uuid.UUID, *, q: str | None = None
) -> list[Meaning]:
    stmt = select(Meaning).where(or_(Meaning.user_id.is_(None), Meaning.user_id == user_id))
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(Meaning.meaning_en.ilike(pattern), Meaning.meaning_id.ilike(pattern)))
    stmt = stmt.order_by(Meaning.user_id.is_not(None), Meaning.created_at.desc())
    return list(db.execute(stmt).scalars().all())


def get_meaning_by_id(db: Session, meaning_id: uuid.UUID) -> Meaning | None:
    return db.execute(select(Meaning).where(Meaning.id == meaning_id)).scalar_one_or_none()


def get_accessible_meanings_by_ids(
    db: Session, user_id: uuid.UUID, meaning_ids: list[uuid.UUID]
) -> list[Meaning]:
    if not meaning_ids:
        return []
    stmt = select(Meaning).where(
        Meaning.id.in_(meaning_ids),
        or_(Meaning.user_id.is_(None), Meaning.user_id == user_id),
    )
    return list(db.execute(stmt).scalars().all())


def get_tense_patterns_by_ids(db: Session, tense_ids: list[uuid.UUID]) -> list[TensePattern]:
    if not tense_ids:
        return []
    stmt = select(TensePattern).where(TensePattern.id.in_(tense_ids))
    return list(db.execute(stmt).scalars().all())


def find_duplicate_vocabulary(
    db: Session,
    user_id: uuid.UUID,
    word: str,
    part_of_speech: str | None,
    *,
    exclude_vocabulary_id: uuid.UUID | None = None,
) -> Vocabulary | None:
    norm_word = word.strip().lower()
    norm_pos = normalize_pos(part_of_speech)
    stmt = select(Vocabulary).where(
        Vocabulary.user_id == user_id,
        func.lower(func.btrim(Vocabulary.word)) == norm_word,
        func.coalesce(func.lower(func.btrim(Vocabulary.part_of_speech)), "") == norm_pos,
    )
    if exclude_vocabulary_id is not None:
        stmt = stmt.where(Vocabulary.id != exclude_vocabulary_id)
    return db.execute(stmt).scalar_one_or_none()


def _vocabulary_base_query(user_id: uuid.UUID):
    return (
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
        .where(Vocabulary.user_id == user_id)
    )


def list_user_vocabularies(
    db: Session,
    user_id: uuid.UUID,
    *,
    q: str | None = None,
    status: str | None = None,
    part_of_speech: str | None = None,
    is_stative: bool | None = None,
    source_id: uuid.UUID | None = None,
    tag_id: uuid.UUID | None = None,
    tense_pattern_id: uuid.UUID | None = None,
) -> list[Vocabulary]:
    stmt = _vocabulary_base_query(user_id)

    if status and status != "all":
        stmt = stmt.where(Vocabulary.status == status)
    if part_of_speech is not None:
        if part_of_speech == "":
            stmt = stmt.where(or_(Vocabulary.part_of_speech.is_(None), Vocabulary.part_of_speech == ""))
        else:
            stmt = stmt.where(func.lower(Vocabulary.part_of_speech) == part_of_speech.strip().lower())
    if is_stative is not None:
        stmt = stmt.where(Vocabulary.is_stative == is_stative)
    if source_id is not None:
        stmt = stmt.join(VocabularySource, VocabularySource.vocabulary_id == Vocabulary.id).where(
            VocabularySource.source_id == source_id
        )
    if tag_id is not None:
        stmt = stmt.join(VocabularyTag, VocabularyTag.vocabulary_id == Vocabulary.id).where(
            VocabularyTag.tag_id == tag_id
        )
    if tense_pattern_id is not None:
        stmt = stmt.join(
            VocabularyTensePattern, VocabularyTensePattern.vocabulary_id == Vocabulary.id
        ).where(VocabularyTensePattern.tense_pattern_id == tense_pattern_id)
    if q:
        pattern = f"%{q.strip()}%"
        meaning_subq = (
            select(VocabularyMeaning.vocabulary_id)
            .join(Meaning, Meaning.id == VocabularyMeaning.meaning_id)
            .where(or_(Meaning.meaning_en.ilike(pattern), Meaning.meaning_id.ilike(pattern)))
        )
        colloc_subq = select(Collocation.vocabulary_id).where(Collocation.phrase.ilike(pattern))
        stmt = stmt.where(
            or_(
                Vocabulary.word.ilike(pattern),
                Vocabulary.id.in_(meaning_subq),
                Vocabulary.id.in_(colloc_subq),
            )
        )

    stmt = stmt.order_by(Vocabulary.updated_at.desc())
    return list(db.execute(stmt).unique().scalars().all())


def get_user_vocabulary(db: Session, user_id: uuid.UUID, vocabulary_id: uuid.UUID) -> Vocabulary | None:
    stmt = _vocabulary_base_query(user_id).where(Vocabulary.id == vocabulary_id)
    return db.execute(stmt).unique().scalar_one_or_none()
