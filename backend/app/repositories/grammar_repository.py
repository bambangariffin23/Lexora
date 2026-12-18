import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.grammar import Drill, DrillAttempt, DrillItem
from app.models.vocabulary import Example, TensePattern, Vocabulary, VocabularyTensePattern


def list_tense_patterns_with_user_counts(
    db: Session, user_id: uuid.UUID
) -> list[tuple[TensePattern, int, int]]:
    tenses = list(db.execute(select(TensePattern).order_by(TensePattern.name)).scalars().all())
    if not tenses:
        return []

    vocab_counts_rows = db.execute(
        select(VocabularyTensePattern.tense_pattern_id, func.count(VocabularyTensePattern.vocabulary_id))
        .join(Vocabulary, Vocabulary.id == VocabularyTensePattern.vocabulary_id)
        .where(Vocabulary.user_id == user_id)
        .group_by(VocabularyTensePattern.tense_pattern_id)
    ).all()
    vocab_counts = {row[0]: int(row[1]) for row in vocab_counts_rows}

    example_counts_rows = db.execute(
        select(Example.tense_pattern_id, func.count(Example.id))
        .join(Vocabulary, Vocabulary.id == Example.vocabulary_id)
        .where(Vocabulary.user_id == user_id, Example.tense_pattern_id.is_not(None))
        .group_by(Example.tense_pattern_id)
    ).all()
    example_counts = {row[0]: int(row[1]) for row in example_counts_rows}

    return [(tp, vocab_counts.get(tp.id, 0), example_counts.get(tp.id, 0)) for tp in tenses]


def get_tense_pattern_user_context(
    db: Session, user_id: uuid.UUID, tense_pattern_id: uuid.UUID
) -> tuple[TensePattern, list[Vocabulary], list[tuple[Example, Vocabulary]]] | None:
    tp = db.execute(select(TensePattern).where(TensePattern.id == tense_pattern_id)).scalar_one_or_none()
    if tp is None:
        return None

    vocabs = list(
        db.execute(
            select(Vocabulary)
            .join(VocabularyTensePattern, VocabularyTensePattern.vocabulary_id == Vocabulary.id)
            .where(
                Vocabulary.user_id == user_id,
                VocabularyTensePattern.tense_pattern_id == tense_pattern_id,
            )
            .order_by(func.lower(Vocabulary.word))
        )
        .scalars()
        .all()
    )

    ex_rows = db.execute(
        select(Example, Vocabulary)
        .join(Vocabulary, Vocabulary.id == Example.vocabulary_id)
        .where(
            Vocabulary.user_id == user_id,
            Example.tense_pattern_id == tense_pattern_id,
        )
        .order_by(func.lower(Vocabulary.word))
    ).all()
    examples = [(row[0], row[1]) for row in ex_rows]

    return tp, vocabs, examples


def list_accessible_drills(db: Session, user_id: uuid.UUID) -> list[Drill]:
    stmt = (
        select(Drill)
        .options(joinedload(Drill.items))
        .where(or_(Drill.user_id.is_(None), Drill.user_id == user_id))
        .order_by(Drill.user_id.is_not(None), Drill.created_at.asc())
    )
    return list(db.execute(stmt).unique().scalars().all())


def get_drill_by_id(db: Session, drill_id: uuid.UUID) -> Drill | None:
    stmt = select(Drill).options(joinedload(Drill.items)).where(Drill.id == drill_id)
    return db.execute(stmt).unique().scalar_one_or_none()


def get_accessible_drill_item(
    db: Session, user_id: uuid.UUID, item_id: uuid.UUID
) -> tuple[DrillItem, Drill] | None:
    stmt = (
        select(DrillItem, Drill)
        .join(Drill, Drill.id == DrillItem.drill_id)
        .where(
            DrillItem.id == item_id,
            or_(Drill.user_id.is_(None), Drill.user_id == user_id),
        )
    )
    row = db.execute(stmt).first()
    if row is None:
        return None
    return row[0], row[1]


def get_user_attempt_with_item(
    db: Session, user_id: uuid.UUID, attempt_id: uuid.UUID
) -> tuple[DrillAttempt, DrillItem, Drill] | None:
    stmt = (
        select(DrillAttempt, DrillItem, Drill)
        .join(DrillItem, DrillItem.id == DrillAttempt.drill_item_id)
        .join(Drill, Drill.id == DrillItem.drill_id)
        .where(DrillAttempt.id == attempt_id, DrillAttempt.user_id == user_id)
    )
    row = db.execute(stmt).first()
    if row is None:
        return None
    return row[0], row[1], row[2]


def list_user_attempts(
    db: Session, user_id: uuid.UUID, *, drill_id: uuid.UUID | None = None, limit: int = 50
) -> list[tuple[DrillAttempt, DrillItem, Drill]]:
    stmt = (
        select(DrillAttempt, DrillItem, Drill)
        .join(DrillItem, DrillItem.id == DrillAttempt.drill_item_id)
        .join(Drill, Drill.id == DrillItem.drill_id)
        .where(DrillAttempt.user_id == user_id)
    )
    if drill_id is not None:
        stmt = stmt.where(Drill.id == drill_id)
    stmt = stmt.order_by(DrillAttempt.attempted_at.desc()).limit(limit)
    rows = db.execute(stmt).all()
    return [(row[0], row[1], row[2]) for row in rows]
