import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_csrf
from app.core.database import get_db
from app.models.grammar import Drill, DrillAttempt, DrillItem
from app.models.user import User, UserSession
from app.repositories.grammar_repository import (
    get_accessible_drill_item,
    get_drill_by_id,
    get_tense_pattern_user_context,
    get_user_attempt_with_item,
    list_accessible_drills,
    list_tense_patterns_with_user_counts,
    list_user_attempts,
)
from app.schemas.grammar import (
    DrillAttemptRequest,
    DrillAttemptResultOut,
    DrillCreate,
    DrillDetailOut,
    DrillItemCreate,
    DrillItemOut,
    DrillSummaryOut,
    GrammarMaterialDetailOut,
    GrammarMaterialLinkedExampleOut,
    GrammarMaterialLinkedVocabularyOut,
    GrammarMaterialOut,
    GrammarStatsOut,
    SelfGradeRequest,
)
from app.services.grammar_engine import evaluate_drill_answer
from app.services.system_seeder import TENSE_REFERENCE_DETAILS

router = APIRouter(tags=["grammar & drills"])


@router.get("/grammar/materials", response_model=list[GrammarMaterialOut])
def list_grammar_materials(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GrammarMaterialOut]:
    rows = list_tense_patterns_with_user_counts(db, current_user.id)
    return [
        GrammarMaterialOut(
            id=tp.id,
            name=tp.name,
            description=tp.description,
            pattern=tp.pattern,
            reference_examples=TENSE_REFERENCE_DETAILS.get(tp.name, {}),
            linked_vocabularies_count=vocab_count,
            linked_examples_count=example_count,
        )
        for tp, vocab_count, example_count in rows
    ]


@router.get("/grammar/materials/{tense_pattern_id}", response_model=GrammarMaterialDetailOut)
def get_grammar_material_detail(
    tense_pattern_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GrammarMaterialDetailOut:
    data = get_tense_pattern_user_context(db, current_user.id, tense_pattern_id)
    if data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grammar material not found")
    tp, vocabs, examples = data
    return GrammarMaterialDetailOut(
        id=tp.id,
        name=tp.name,
        description=tp.description,
        pattern=tp.pattern,
        reference_examples=TENSE_REFERENCE_DETAILS.get(tp.name, {}),
        linked_vocabularies_count=len(vocabs),
        linked_examples_count=len(examples),
        vocabularies=[
            GrammarMaterialLinkedVocabularyOut(
                id=v.id, word=v.word, part_of_speech=v.part_of_speech, status=v.status
            )
            for v in vocabs
        ],
        examples=[
            GrammarMaterialLinkedExampleOut(
                id=ex.id,
                vocabulary_id=v.id,
                word=v.word,
                example_en=ex.example_en,
                example_id=ex.example_id,
            )
            for ex, v in examples
        ],
    )


@router.get("/drills", response_model=list[DrillSummaryOut])
def list_drills(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DrillSummaryOut]:
    drills = list_accessible_drills(db, current_user.id)
    return [
        DrillSummaryOut(
            id=d.id,
            title=d.title,
            description=d.description,
            is_system=d.user_id is None,
            item_count=len(d.items),
            created_at=d.created_at,
        )
        for d in drills
    ]


@router.post("/drills", response_model=DrillDetailOut, status_code=status.HTTP_201_CREATED)
def create_drill(
    payload: DrillCreate,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> DrillDetailOut:
    drill = Drill(user_id=session.user_id, title=payload.title, description=payload.description)
    db.add(drill)
    db.flush()

    for item in payload.items:
        db.add(
            DrillItem(
                drill_id=drill.id,
                prompt=item.prompt,
                question_type=item.question_type,
                accepted_answers=item.accepted_answers,
                options=item.options,
                explanation=item.explanation,
                ambiguity_flag=item.ambiguity_flag,
            )
        )

    db.commit()
    created = get_drill_by_id(db, drill.id)
    assert created is not None
    return _serialize_drill_detail(created)


@router.get("/drills/attempts/history", response_model=list[DrillAttemptResultOut])
def get_attempt_history(
    drill_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DrillAttemptResultOut]:
    rows = list_user_attempts(db, current_user.id, drill_id=drill_id, limit=limit)
    return [_serialize_attempt(attempt, item, drill) for attempt, item, drill in rows]


@router.get("/drills/stats", response_model=GrammarStatsOut)
def get_grammar_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GrammarStatsOut:
    """Return grammar drill statistics completely separated from SRS vocabulary mastery."""
    total = db.execute(
        select(func.count(DrillAttempt.id)).where(DrillAttempt.user_id == current_user.id)
    ).scalar_one()
    correct = db.execute(
        select(func.count(DrillAttempt.id)).where(
            DrillAttempt.user_id == current_user.id,
            DrillAttempt.is_correct.is_(True),
        )
    ).scalar_one()
    incorrect = db.execute(
        select(func.count(DrillAttempt.id)).where(
            DrillAttempt.user_id == current_user.id,
            DrillAttempt.is_correct.is_(False),
        )
    ).scalar_one()
    pending = db.execute(
        select(func.count(DrillAttempt.id)).where(
            DrillAttempt.user_id == current_user.id,
            DrillAttempt.is_correct.is_(None),
        )
    ).scalar_one()

    graded = correct + incorrect
    accuracy = round((correct / graded) * 100, 1) if graded > 0 else None
    return GrammarStatsOut(
        total_attempts=total,
        graded_attempts=graded,
        correct_attempts=correct,
        incorrect_attempts=incorrect,
        pending_self_grade=pending,
        accuracy_percent=accuracy,
    )


@router.get("/drills/{drill_id}", response_model=DrillDetailOut)
def get_drill_detail(
    drill_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DrillDetailOut:
    drill = get_drill_by_id(db, drill_id)
    if drill is None or (drill.user_id is not None and drill.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drill not found")
    return _serialize_drill_detail(drill)


@router.post("/drills/{drill_id}/items", response_model=DrillItemOut, status_code=status.HTTP_201_CREATED)
def add_drill_item(
    drill_id: uuid.UUID,
    payload: DrillItemCreate,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> DrillItemOut:
    drill = get_drill_by_id(db, drill_id)
    if drill is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drill not found")
    if drill.user_id is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="System drills are read-only")
    if drill.user_id != session.user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drill not found")

    item = DrillItem(
        drill_id=drill.id,
        prompt=payload.prompt,
        question_type=payload.question_type,
        accepted_answers=payload.accepted_answers,
        options=payload.options,
        explanation=payload.explanation,
        ambiguity_flag=payload.ambiguity_flag,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return DrillItemOut(
        id=item.id,
        drill_id=item.drill_id,
        prompt=item.prompt,
        question_type=item.question_type,
        options=item.options,
        ambiguity_flag=item.ambiguity_flag,
    )


@router.delete("/drills/{drill_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_drill(
    drill_id: uuid.UUID,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> Response:
    drill = get_drill_by_id(db, drill_id)
    if drill is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drill not found")
    if drill.user_id is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="System drills are read-only")
    if drill.user_id != session.user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drill not found")

    db.delete(drill)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/drills/items/{item_id}/attempt", response_model=DrillAttemptResultOut, status_code=status.HTTP_201_CREATED)
def submit_drill_attempt(
    item_id: uuid.UUID,
    payload: DrillAttemptRequest,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> DrillAttemptResultOut:
    """Evaluate and record a grammar drill attempt without modifying SRS progress."""
    found = get_accessible_drill_item(db, session.user_id, item_id)
    if found is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drill item not found")
    item, drill = found

    evaluation = evaluate_drill_answer(
        question_type=item.question_type,
        submitted_answer=payload.submitted_answer,
        accepted_answers=item.accepted_answers,
        explanation=item.explanation,
        ambiguity_flag=item.ambiguity_flag,
        self_grade=payload.self_grade,
    )

    attempt = DrillAttempt(
        user_id=session.user_id,
        drill_item_id=item.id,
        submitted_answer=payload.submitted_answer,
        is_correct=evaluation.is_correct,
        feedback=evaluation.feedback,
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return _serialize_attempt(attempt, item, drill)


@router.post("/drills/attempts/{attempt_id}/self-grade", response_model=DrillAttemptResultOut)
def self_grade_attempt(
    attempt_id: uuid.UUID,
    payload: SelfGradeRequest,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> DrillAttemptResultOut:
    found = get_user_attempt_with_item(db, session.user_id, attempt_id)
    if found is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attempt not found")
    attempt, item, drill = found

    evaluation = evaluate_drill_answer(
        question_type="self_assess",
        submitted_answer=attempt.submitted_answer,
        accepted_answers=item.accepted_answers,
        explanation=item.explanation,
        ambiguity_flag=item.ambiguity_flag,
        self_grade=payload.is_correct,
    )
    attempt.is_correct = evaluation.is_correct
    attempt.feedback = evaluation.feedback
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return _serialize_attempt(attempt, item, drill)


def _serialize_drill_detail(drill: Drill) -> DrillDetailOut:
    return DrillDetailOut(
        id=drill.id,
        title=drill.title,
        description=drill.description,
        is_system=drill.user_id is None,
        item_count=len(drill.items),
        created_at=drill.created_at,
        items=[
            DrillItemOut(
                id=it.id,
                drill_id=it.drill_id,
                prompt=it.prompt,
                question_type=it.question_type,
                options=it.options,
                ambiguity_flag=it.ambiguity_flag,
            )
            for it in drill.items
        ],
    )


def _serialize_attempt(attempt: DrillAttempt, item: DrillItem, drill: Drill) -> DrillAttemptResultOut:
    return DrillAttemptResultOut(
        id=attempt.id,
        drill_item_id=item.id,
        drill_id=drill.id,
        drill_title=drill.title,
        prompt=item.prompt,
        question_type=item.question_type,
        submitted_answer=attempt.submitted_answer,
        is_correct=attempt.is_correct,
        feedback=attempt.feedback,
        explanation=item.explanation,
        accepted_answers=item.accepted_answers,
        ambiguity_flag=item.ambiguity_flag,
        attempted_at=attempt.attempted_at,
    )
