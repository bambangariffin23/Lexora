import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_csrf
from app.core.database import get_db
from app.models.source import Source, SourceTag, VocabularySource
from app.models.user import User, UserSession
from app.repositories.source_repository import (
    get_user_source,
    get_user_tags_by_ids,
    get_user_vocabularies_by_ids,
    list_user_sources,
)
from app.schemas.source import SourceCreate, SourceLinkedVocabularyOut, SourceOut, SourceUpdate, TagOut

router = APIRouter(prefix="/sources", tags=["sources"])


def _serialize_source(source: Source) -> SourceOut:
    tags = sorted(
        [TagOut(id=st.tag.id, name=st.tag.name) for st in source.source_tags],
        key=lambda t: t.name.lower(),
    )
    vocabs = sorted(
        [
            SourceLinkedVocabularyOut(
                id=vl.vocabulary.id,
                word=vl.vocabulary.word,
                part_of_speech=vl.vocabulary.part_of_speech,
                status=vl.vocabulary.status,
            )
            for vl in source.vocabulary_links
        ],
        key=lambda v: v.word.lower(),
    )
    return SourceOut(
        id=source.id,
        title=source.title,
        source_type=source.source_type,
        url=source.url,
        description=source.description,
        notes=source.notes,
        created_at=source.created_at,
        updated_at=source.updated_at,
        tags=tags,
        vocabularies=vocabs,
        vocabulary_count=len(vocabs),
    )


def _validate_unique_tag_ids(db: Session, user_id: uuid.UUID, tag_ids: list[uuid.UUID]) -> list[uuid.UUID]:
    unique_ids = list(dict.fromkeys(tag_ids))
    if not unique_ids:
        return []
    found = get_user_tags_by_ids(db, user_id, unique_ids)
    if len(found) != len(unique_ids):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or unauthorized tag_id")
    return unique_ids


def _validate_unique_vocabulary_ids(
    db: Session, user_id: uuid.UUID, vocabulary_ids: list[uuid.UUID]
) -> list[uuid.UUID]:
    unique_ids = list(dict.fromkeys(vocabulary_ids))
    if not unique_ids:
        return []
    found = get_user_vocabularies_by_ids(db, user_id, unique_ids)
    if len(found) != len(unique_ids):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or unauthorized vocabulary_id")
    return unique_ids


@router.get("", response_model=list[SourceOut])
def list_sources(
    q: str | None = Query(default=None),
    source_type: str | None = Query(default=None),
    tag_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SourceOut]:
    sources = list_user_sources(db, current_user.id, q=q, source_type=source_type, tag_id=tag_id)
    return [_serialize_source(s) for s in sources]


@router.post("", response_model=SourceOut, status_code=status.HTTP_201_CREATED)
def create_source(
    payload: SourceCreate,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> SourceOut:
    tag_ids = _validate_unique_tag_ids(db, session.user_id, payload.tag_ids)
    vocab_ids = _validate_unique_vocabulary_ids(db, session.user_id, payload.vocabulary_ids)

    source = Source(
        user_id=session.user_id,
        title=payload.title,
        source_type=payload.source_type,
        url=payload.url,
        description=payload.description,
        notes=payload.notes,
    )
    db.add(source)
    db.flush()

    for tid in tag_ids:
        db.add(SourceTag(source_id=source.id, tag_id=tid))
    for vid in vocab_ids:
        db.add(VocabularySource(vocabulary_id=vid, source_id=source.id))

    db.commit()
    created = get_user_source(db, session.user_id, source.id)
    assert created is not None
    return _serialize_source(created)


@router.get("/{source_id}", response_model=SourceOut)
def get_source(
    source_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SourceOut:
    source = get_user_source(db, current_user.id, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    return _serialize_source(source)


@router.patch("/{source_id}", response_model=SourceOut)
def update_source(
    source_id: uuid.UUID,
    payload: SourceUpdate,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> SourceOut:
    source = get_user_source(db, session.user_id, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")

    if "title" in payload.model_fields_set and payload.title is not None:
        source.title = payload.title
    if "source_type" in payload.model_fields_set and payload.source_type is not None:
        source.source_type = payload.source_type
    if "url" in payload.model_fields_set:
        source.url = payload.url
    if "description" in payload.model_fields_set:
        source.description = payload.description
    if "notes" in payload.model_fields_set:
        source.notes = payload.notes

    if payload.tag_ids is not None:
        tag_ids = _validate_unique_tag_ids(db, session.user_id, payload.tag_ids)
        source.source_tags.clear()
        db.flush()
        for tid in tag_ids:
            source.source_tags.append(SourceTag(source_id=source.id, tag_id=tid))

    if payload.vocabulary_ids is not None:
        vocab_ids = _validate_unique_vocabulary_ids(db, session.user_id, payload.vocabulary_ids)
        source.vocabulary_links.clear()
        db.flush()
        for vid in vocab_ids:
            source.vocabulary_links.append(VocabularySource(vocabulary_id=vid, source_id=source.id))

    db.add(source)
    db.commit()
    updated = get_user_source(db, session.user_id, source.id)
    assert updated is not None
    return _serialize_source(updated)


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(
    source_id: uuid.UUID,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> Response:
    source = get_user_source(db, session.user_id, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")

    db.delete(source)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
