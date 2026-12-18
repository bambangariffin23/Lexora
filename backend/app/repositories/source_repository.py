import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.source import Source, SourceTag, Tag, VocabularySource
from app.models.vocabulary import Vocabulary


def list_user_tags(db: Session, user_id: uuid.UUID) -> list[Tag]:
    stmt = select(Tag).where(Tag.user_id == user_id).order_by(func.lower(Tag.name))
    return list(db.execute(stmt).scalars().all())


def get_user_tag(db: Session, user_id: uuid.UUID, tag_id: uuid.UUID) -> Tag | None:
    stmt = select(Tag).where(Tag.id == tag_id, Tag.user_id == user_id)
    return db.execute(stmt).scalar_one_or_none()


def get_user_tag_by_name(db: Session, user_id: uuid.UUID, name: str) -> Tag | None:
    stmt = select(Tag).where(Tag.user_id == user_id, func.lower(Tag.name) == name.strip().lower())
    return db.execute(stmt).scalar_one_or_none()


def get_user_tags_by_ids(db: Session, user_id: uuid.UUID, tag_ids: list[uuid.UUID]) -> list[Tag]:
    if not tag_ids:
        return []
    stmt = select(Tag).where(Tag.user_id == user_id, Tag.id.in_(tag_ids))
    return list(db.execute(stmt).scalars().all())


def get_user_sources_by_ids(db: Session, user_id: uuid.UUID, source_ids: list[uuid.UUID]) -> list[Source]:
    if not source_ids:
        return []
    stmt = select(Source).where(Source.user_id == user_id, Source.id.in_(source_ids))
    return list(db.execute(stmt).scalars().all())


def get_user_vocabularies_by_ids(
    db: Session, user_id: uuid.UUID, vocabulary_ids: list[uuid.UUID]
) -> list[Vocabulary]:
    if not vocabulary_ids:
        return []
    stmt = select(Vocabulary).where(Vocabulary.user_id == user_id, Vocabulary.id.in_(vocabulary_ids))
    return list(db.execute(stmt).scalars().all())


def list_user_sources(
    db: Session,
    user_id: uuid.UUID,
    *,
    q: str | None = None,
    source_type: str | None = None,
    tag_id: uuid.UUID | None = None,
) -> list[Source]:
    stmt = (
        select(Source)
        .options(
            joinedload(Source.source_tags).joinedload(SourceTag.tag),
            joinedload(Source.vocabulary_links).joinedload(VocabularySource.vocabulary),
        )
        .where(Source.user_id == user_id)
    )
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            Source.title.ilike(pattern) | Source.description.ilike(pattern) | Source.notes.ilike(pattern)
        )
    if source_type:
        stmt = stmt.where(func.lower(Source.source_type) == source_type.strip().lower())
    if tag_id:
        stmt = stmt.join(SourceTag, SourceTag.source_id == Source.id).where(SourceTag.tag_id == tag_id)

    stmt = stmt.order_by(Source.updated_at.desc())
    return list(db.execute(stmt).unique().scalars().all())


def get_user_source(db: Session, user_id: uuid.UUID, source_id: uuid.UUID) -> Source | None:
    stmt = (
        select(Source)
        .options(
            joinedload(Source.source_tags).joinedload(SourceTag.tag),
            joinedload(Source.vocabulary_links).joinedload(VocabularySource.vocabulary),
        )
        .where(Source.id == source_id, Source.user_id == user_id)
    )
    return db.execute(stmt).unique().scalar_one_or_none()
