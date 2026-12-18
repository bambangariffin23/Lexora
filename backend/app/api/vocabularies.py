import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_csrf
from app.core.database import get_db
from app.models.source import Source, VocabularySource, VocabularyTag
from app.models.user import User, UserSession
from app.models.vocabulary import (
    Collocation,
    Example,
    Meaning,
    TensePattern,
    Vocabulary,
    VocabularyForm,
    VocabularyMeaning,
    VocabularyTensePattern,
)
from app.repositories.source_repository import get_user_sources_by_ids, get_user_tags_by_ids
from app.repositories.vocabulary_repository import (
    find_duplicate_vocabulary,
    get_accessible_meanings_by_ids,
    get_tense_patterns_by_ids,
    get_user_vocabulary,
    list_user_vocabularies,
)
from app.schemas.source import TagOut
from app.schemas.vocabulary import (
    CollocationOut,
    ExampleOut,
    LinkedSourceSummary,
    LinkedTenseSummary,
    MeaningOut,
    VocabularyCreate,
    VocabularyFormOut,
    VocabularyOut,
    VocabularyUpdate,
)

router = APIRouter(prefix="/vocabularies", tags=["vocabularies"])


def _serialize_vocabularies(db: Session, vocabs: list[Vocabulary]) -> list[VocabularyOut]:
    if not vocabs:
        return []

    tense_rows = db.execute(select(TensePattern)).scalars().all()
    tense_map = {t.id: t for t in tense_rows}

    example_source_ids = {
        ex.source_id for v in vocabs for ex in v.examples if ex.source_id is not None
    }
    source_title_map: dict[uuid.UUID, str] = {}
    if example_source_ids:
        src_rows = db.execute(select(Source).where(Source.id.in_(example_source_ids))).scalars().all()
        source_title_map = {s.id: s.title for s in src_rows}

    results: list[VocabularyOut] = []
    for vocab in vocabs:
        meanings = [
            MeaningOut(
                id=link.meaning.id,
                meaning_en=link.meaning.meaning_en,
                meaning_id=link.meaning.meaning_id,
                is_system=link.meaning.user_id is None,
                user_id=link.meaning.user_id,
                created_at=link.meaning.created_at,
            )
            for link in sorted(vocab.meaning_links, key=lambda l: l.display_order)
        ]
        forms = [
            VocabularyFormOut(id=f.id, form_type=f.form_type, form_value=f.form_value)
            for f in vocab.forms
        ]
        collocations = [
            CollocationOut(id=c.id, phrase=c.phrase, meaning=c.meaning, notes=c.notes)
            for c in vocab.collocations
        ]
        examples = [
            ExampleOut(
                id=ex.id,
                example_en=ex.example_en,
                example_id=ex.example_id,
                notes=ex.notes,
                source_id=ex.source_id,
                source_title=source_title_map.get(ex.source_id) if ex.source_id else None,
                tense_pattern_id=ex.tense_pattern_id,
                tense_pattern_name=(
                    tense_map[ex.tense_pattern_id].name
                    if ex.tense_pattern_id and ex.tense_pattern_id in tense_map
                    else None
                ),
            )
            for ex in vocab.examples
        ]
        sources = sorted(
            [
                LinkedSourceSummary(id=sl.source.id, title=sl.source.title, source_type=sl.source.source_type)
                for sl in vocab.source_links
            ],
            key=lambda s: s.title.lower(),
        )
        tags = sorted(
            [TagOut(id=tl.tag.id, name=tl.tag.name) for tl in vocab.tag_links],
            key=lambda t: t.name.lower(),
        )
        tenses = sorted(
            [
                LinkedTenseSummary(
                    id=tense_map[tl.tense_pattern_id].id,
                    name=tense_map[tl.tense_pattern_id].name,
                    pattern=tense_map[tl.tense_pattern_id].pattern,
                )
                for tl in vocab.tense_links
                if tl.tense_pattern_id in tense_map
            ],
            key=lambda tp: tp.name.lower(),
        )

        results.append(
            VocabularyOut(
                id=vocab.id,
                word=vocab.word,
                part_of_speech=vocab.part_of_speech,
                is_stative=vocab.is_stative,
                status=vocab.status,
                created_at=vocab.created_at,
                updated_at=vocab.updated_at,
                meanings=meanings,
                forms=forms,
                collocations=collocations,
                examples=examples,
                sources=sources,
                tags=tags,
                tense_patterns=tenses,
            )
        )
    return results


def _validate_references(
    db: Session,
    user_id: uuid.UUID,
    *,
    meaning_ids: list[uuid.UUID] | None = None,
    source_ids: list[uuid.UUID] | None = None,
    tag_ids: list[uuid.UUID] | None = None,
    tense_pattern_ids: list[uuid.UUID] | None = None,
    example_source_ids: list[uuid.UUID] | None = None,
    example_tense_ids: list[uuid.UUID] | None = None,
) -> tuple[list[uuid.UUID], list[uuid.UUID], list[uuid.UUID], list[uuid.UUID]]:
    u_meanings = list(dict.fromkeys(meaning_ids or []))
    if u_meanings and len(get_accessible_meanings_by_ids(db, user_id, u_meanings)) != len(u_meanings):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or unauthorized meaning_id")

    all_source_ids = list(dict.fromkeys((source_ids or []) + (example_source_ids or [])))
    if all_source_ids and len(get_user_sources_by_ids(db, user_id, all_source_ids)) != len(all_source_ids):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or unauthorized source_id")

    u_sources = list(dict.fromkeys(source_ids or []))

    u_tags = list(dict.fromkeys(tag_ids or []))
    if u_tags and len(get_user_tags_by_ids(db, user_id, u_tags)) != len(u_tags):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or unauthorized tag_id")

    all_tense_ids = list(dict.fromkeys((tense_pattern_ids or []) + (example_tense_ids or [])))
    if all_tense_ids and len(get_tense_patterns_by_ids(db, all_tense_ids)) != len(all_tense_ids):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid tense_pattern_id")

    u_tenses = list(dict.fromkeys(tense_pattern_ids or []))
    return u_meanings, u_sources, u_tags, u_tenses


@router.get("", response_model=list[VocabularyOut])
def list_vocabularies(
    q: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    part_of_speech: str | None = Query(default=None),
    is_stative: bool | None = Query(default=None),
    source_id: uuid.UUID | None = Query(default=None),
    tag_id: uuid.UUID | None = Query(default=None),
    tense_pattern_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[VocabularyOut]:
    rows = list_user_vocabularies(
        db,
        current_user.id,
        q=q,
        status=status_filter,
        part_of_speech=part_of_speech,
        is_stative=is_stative,
        source_id=source_id,
        tag_id=tag_id,
        tense_pattern_id=tense_pattern_id,
    )
    return _serialize_vocabularies(db, rows)


@router.post("", response_model=VocabularyOut, status_code=status.HTTP_201_CREATED)
def create_vocabulary(
    payload: VocabularyCreate,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> VocabularyOut:
    duplicate = find_duplicate_vocabulary(db, session.user_id, payload.word, payload.part_of_speech)
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Vocabulary with this word and part_of_speech already exists",
        )

    u_meanings, u_sources, u_tags, u_tenses = _validate_references(
        db,
        session.user_id,
        meaning_ids=payload.meaning_ids,
        source_ids=payload.source_ids,
        tag_ids=payload.tag_ids,
        tense_pattern_ids=payload.tense_pattern_ids,
        example_source_ids=[ex.source_id for ex in payload.examples if ex.source_id is not None],
        example_tense_ids=[ex.tense_pattern_id for ex in payload.examples if ex.tense_pattern_id is not None],
    )

    vocab = Vocabulary(
        user_id=session.user_id,
        word=payload.word,
        part_of_speech=payload.part_of_speech,
        is_stative=payload.is_stative,
        status=payload.status,
    )
    db.add(vocab)
    db.flush()

    created_meaning_ids: list[uuid.UUID] = []
    for nm in payload.new_meanings:
        meaning = Meaning(user_id=session.user_id, meaning_en=nm.meaning_en, meaning_id=nm.meaning_id)
        db.add(meaning)
        db.flush()
        created_meaning_ids.append(meaning.id)

    all_meaning_ids = list(dict.fromkeys(u_meanings + created_meaning_ids))
    for idx, mid in enumerate(all_meaning_ids):
        db.add(VocabularyMeaning(vocabulary_id=vocab.id, meaning_id=mid, display_order=idx))

    for form in payload.forms:
        db.add(VocabularyForm(vocabulary_id=vocab.id, form_type=form.form_type, form_value=form.form_value))

    for colloc in payload.collocations:
        db.add(Collocation(vocabulary_id=vocab.id, phrase=colloc.phrase, meaning=colloc.meaning, notes=colloc.notes))

    for ex in payload.examples:
        db.add(
            Example(
                vocabulary_id=vocab.id,
                source_id=ex.source_id,
                tense_pattern_id=ex.tense_pattern_id,
                example_en=ex.example_en,
                example_id=ex.example_id,
                notes=ex.notes,
            )
        )

    for sid in u_sources:
        db.add(VocabularySource(vocabulary_id=vocab.id, source_id=sid))

    for tid in u_tags:
        db.add(VocabularyTag(vocabulary_id=vocab.id, tag_id=tid))

    for tpid in u_tenses:
        db.add(VocabularyTensePattern(vocabulary_id=vocab.id, tense_pattern_id=tpid))

    db.commit()
    created = get_user_vocabulary(db, session.user_id, vocab.id)
    assert created is not None
    return _serialize_vocabularies(db, [created])[0]


@router.get("/{vocabulary_id}", response_model=VocabularyOut)
def get_vocabulary(
    vocabulary_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VocabularyOut:
    vocab = get_user_vocabulary(db, current_user.id, vocabulary_id)
    if vocab is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vocabulary not found")
    return _serialize_vocabularies(db, [vocab])[0]


@router.patch("/{vocabulary_id}", response_model=VocabularyOut)
def update_vocabulary(
    vocabulary_id: uuid.UUID,
    payload: VocabularyUpdate,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> VocabularyOut:
    vocab = get_user_vocabulary(db, session.user_id, vocabulary_id)
    if vocab is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vocabulary not found")

    next_word = payload.word if ("word" in payload.model_fields_set and payload.word is not None) else vocab.word
    next_pos = payload.part_of_speech if "part_of_speech" in payload.model_fields_set else vocab.part_of_speech

    if next_word != vocab.word or next_pos != vocab.part_of_speech:
        duplicate = find_duplicate_vocabulary(
            db, session.user_id, next_word, next_pos, exclude_vocabulary_id=vocab.id
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Vocabulary with this word and part_of_speech already exists",
            )

    u_meanings, u_sources, u_tags, u_tenses = _validate_references(
        db,
        session.user_id,
        meaning_ids=payload.meaning_ids,
        source_ids=payload.source_ids,
        tag_ids=payload.tag_ids,
        tense_pattern_ids=payload.tense_pattern_ids,
        example_source_ids=(
            [ex.source_id for ex in payload.examples if ex.source_id is not None]
            if payload.examples is not None
            else None
        ),
        example_tense_ids=(
            [ex.tense_pattern_id for ex in payload.examples if ex.tense_pattern_id is not None]
            if payload.examples is not None
            else None
        ),
    )

    vocab.word = next_word
    vocab.part_of_speech = next_pos
    if payload.is_stative is not None:
        vocab.is_stative = payload.is_stative
    if payload.status is not None:
        vocab.status = payload.status

    if payload.meaning_ids is not None or payload.new_meanings is not None:
        existing_ids = u_meanings if payload.meaning_ids is not None else [m.meaning_id for m in vocab.meaning_links]
        created_ids: list[uuid.UUID] = []
        for nm in payload.new_meanings or []:
            meaning = Meaning(user_id=session.user_id, meaning_en=nm.meaning_en, meaning_id=nm.meaning_id)
            db.add(meaning)
            db.flush()
            created_ids.append(meaning.id)

        all_ids = list(dict.fromkeys(existing_ids + created_ids))
        vocab.meaning_links.clear()
        db.flush()
        for idx, mid in enumerate(all_ids):
            vocab.meaning_links.append(VocabularyMeaning(vocabulary_id=vocab.id, meaning_id=mid, display_order=idx))

    if payload.forms is not None:
        vocab.forms.clear()
        db.flush()
        for form in payload.forms:
            vocab.forms.append(
                VocabularyForm(vocabulary_id=vocab.id, form_type=form.form_type, form_value=form.form_value)
            )

    if payload.collocations is not None:
        vocab.collocations.clear()
        db.flush()
        for colloc in payload.collocations:
            vocab.collocations.append(
                Collocation(vocabulary_id=vocab.id, phrase=colloc.phrase, meaning=colloc.meaning, notes=colloc.notes)
            )

    if payload.examples is not None:
        vocab.examples.clear()
        db.flush()
        for ex in payload.examples:
            vocab.examples.append(
                Example(
                    vocabulary_id=vocab.id,
                    source_id=ex.source_id,
                    tense_pattern_id=ex.tense_pattern_id,
                    example_en=ex.example_en,
                    example_id=ex.example_id,
                    notes=ex.notes,
                )
            )

    if payload.source_ids is not None:
        vocab.source_links.clear()
        db.flush()
        for sid in u_sources:
            vocab.source_links.append(VocabularySource(vocabulary_id=vocab.id, source_id=sid))

    if payload.tag_ids is not None:
        vocab.tag_links.clear()
        db.flush()
        for tid in u_tags:
            vocab.tag_links.append(VocabularyTag(vocabulary_id=vocab.id, tag_id=tid))

    if payload.tense_pattern_ids is not None:
        vocab.tense_links.clear()
        db.flush()
        for tpid in u_tenses:
            vocab.tense_links.append(VocabularyTensePattern(vocabulary_id=vocab.id, tense_pattern_id=tpid))

    db.add(vocab)
    db.commit()
    updated = get_user_vocabulary(db, session.user_id, vocab.id)
    assert updated is not None
    return _serialize_vocabularies(db, [updated])[0]


@router.post("/{vocabulary_id}/archive", response_model=VocabularyOut)
def archive_vocabulary(
    vocabulary_id: uuid.UUID,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> VocabularyOut:
    vocab = get_user_vocabulary(db, session.user_id, vocabulary_id)
    if vocab is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vocabulary not found")

    vocab.status = "archived"
    db.add(vocab)
    db.commit()
    updated = get_user_vocabulary(db, session.user_id, vocab.id)
    assert updated is not None
    return _serialize_vocabularies(db, [updated])[0]


@router.post("/{vocabulary_id}/unarchive", response_model=VocabularyOut)
def unarchive_vocabulary(
    vocabulary_id: uuid.UUID,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> VocabularyOut:
    vocab = get_user_vocabulary(db, session.user_id, vocabulary_id)
    if vocab is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vocabulary not found")

    vocab.status = "active"
    db.add(vocab)
    db.commit()
    updated = get_user_vocabulary(db, session.user_id, vocab.id)
    assert updated is not None
    return _serialize_vocabularies(db, [updated])[0]
