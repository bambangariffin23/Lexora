import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_csrf
from app.core.database import get_db
from app.models.grammar import Drill, DrillAttempt, DrillItem, ErrorCategory, ErrorLog
from app.models.user import User, UserSession
from app.repositories.error_repository import (
    get_error_category_by_id,
    get_user_error_counts_by_category,
    get_user_error_log_detail,
    get_user_frequent_mistakes,
    list_error_categories,
    list_user_error_logs,
)
from app.schemas.errors import (
    CategoryErrorCountOut,
    ErrorCategoryOut,
    ErrorLogCreate,
    ErrorLogOut,
    ErrorLogUpdate,
    ErrorSummaryOut,
    FrequentMistakeOut,
)
from app.services.error_engine import create_confirmed_error_log

router = APIRouter(prefix="/errors", tags=["error notebook"])


def _serialize_error(
    log: ErrorLog,
    category: ErrorCategory,
    attempt: DrillAttempt | None,
    item: DrillItem | None,
    drill: Drill | None,
) -> ErrorLogOut:
    return ErrorLogOut(
        id=log.id,
        error_category_id=log.error_category_id,
        error_category_name=category.name,
        drill_attempt_id=log.drill_attempt_id,
        drill_title=drill.title if drill else None,
        drill_prompt=item.prompt if item else None,
        incorrect_answer=log.incorrect_answer,
        corrected_answer=log.corrected_answer,
        notes=log.notes,
        created_at=log.created_at,
    )


@router.get("/categories", response_model=list[ErrorCategoryOut])
def get_categories(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ErrorCategoryOut]:
    rows = list_error_categories(db)
    return [ErrorCategoryOut(id=c.id, name=c.name, description=c.description) for c in rows]


@router.post("/categories", status_code=status.HTTP_403_FORBIDDEN)
def forbid_create_category(_: UserSession = Depends(require_csrf)) -> None:
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="System error categories are read-only",
    )


@router.patch("/categories/{category_id}", status_code=status.HTTP_403_FORBIDDEN)
def forbid_update_category(category_id: uuid.UUID, _: UserSession = Depends(require_csrf)) -> None:
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="System error categories are read-only",
    )


@router.delete("/categories/{category_id}", status_code=status.HTTP_403_FORBIDDEN)
def forbid_delete_category(category_id: uuid.UUID, _: UserSession = Depends(require_csrf)) -> None:
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="System error categories are read-only",
    )


@router.get("/summary", response_model=ErrorSummaryOut)
def get_error_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ErrorSummaryOut:
    total = db.execute(
        select(func.count(ErrorLog.id)).where(ErrorLog.user_id == current_user.id)
    ).scalar_one()

    by_category = [
        CategoryErrorCountOut(
            error_category_id=cat.id,
            name=cat.name,
            description=cat.description,
            count=cnt,
        )
        for cat, cnt in get_user_error_counts_by_category(db, current_user.id)
    ]

    recent_rows = list_user_error_logs(db, current_user.id, limit=5)
    recent_errors = [_serialize_error(*row) for row in recent_rows]

    frequent = [
        FrequentMistakeOut(
            incorrect_answer=ans,
            error_category_name=cat_name,
            occurrences=occ,
        )
        for ans, cat_name, occ in get_user_frequent_mistakes(db, current_user.id)
    ]

    return ErrorSummaryOut(
        total_errors=int(total),
        by_category=by_category,
        recent_errors=recent_errors,
        frequent_mistakes=frequent,
    )


@router.get("", response_model=list[ErrorLogOut])
def list_errors(
    error_category_id: uuid.UUID | None = Query(default=None),
    q: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ErrorLogOut]:
    rows = list_user_error_logs(db, current_user.id, error_category_id=error_category_id, q=q)
    return [_serialize_error(*row) for row in rows]


@router.post("", response_model=ErrorLogOut, status_code=status.HTTP_201_CREATED)
def create_error_log(
    payload: ErrorLogCreate,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ErrorLogOut:
    created = create_confirmed_error_log(
        db,
        user_id=session.user_id,
        error_category_id=payload.error_category_id,
        incorrect_answer=payload.incorrect_answer,
        corrected_answer=payload.corrected_answer,
        notes=payload.notes,
        drill_attempt_id=payload.drill_attempt_id,
    )
    detail = get_user_error_log_detail(db, session.user_id, created.id)
    assert detail is not None
    return _serialize_error(*detail)


@router.get("/{error_id}", response_model=ErrorLogOut)
def get_error_detail(
    error_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ErrorLogOut:
    detail = get_user_error_log_detail(db, current_user.id, error_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Error log not found")
    return _serialize_error(*detail)


@router.patch("/{error_id}", response_model=ErrorLogOut)
def update_error_log(
    error_id: uuid.UUID,
    payload: ErrorLogUpdate,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ErrorLogOut:
    detail = get_user_error_log_detail(db, session.user_id, error_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Error log not found")
    log = detail[0]

    if "error_category_id" in payload.model_fields_set and payload.error_category_id is not None:
        if get_error_category_by_id(db, payload.error_category_id) is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid error_category_id")
        log.error_category_id = payload.error_category_id

    if "incorrect_answer" in payload.model_fields_set and payload.incorrect_answer is not None:
        log.incorrect_answer = payload.incorrect_answer
    if "corrected_answer" in payload.model_fields_set:
        log.corrected_answer = payload.corrected_answer
    if "notes" in payload.model_fields_set:
        log.notes = payload.notes

    db.add(log)
    db.commit()

    updated = get_user_error_log_detail(db, session.user_id, error_id)
    assert updated is not None
    return _serialize_error(*updated)


@router.delete("/{error_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_error_log(
    error_id: uuid.UUID,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> Response:
    detail = get_user_error_log_detail(db, session.user_id, error_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Error log not found")

    db.delete(detail[0])
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
