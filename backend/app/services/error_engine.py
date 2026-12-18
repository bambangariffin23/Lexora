"""Error Notebook classification & logging service (strictly isolated from SRS)."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.grammar import ErrorLog
from app.repositories.error_repository import (
    get_error_category_by_id,
    get_error_log_by_attempt,
    get_user_drill_attempt,
)


def create_confirmed_error_log(
    db: Session,
    *,
    user_id: uuid.UUID,
    error_category_id: uuid.UUID,
    incorrect_answer: str,
    corrected_answer: str | None = None,
    notes: str | None = None,
    drill_attempt_id: uuid.UUID | None = None,
) -> ErrorLog:
    """Create an error_logs record only after explicit user confirmation."""
    category = get_error_category_by_id(db, error_category_id)
    if category is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid error_category_id")

    if drill_attempt_id is not None:
        attempt = get_user_drill_attempt(db, user_id, drill_attempt_id)
        if attempt is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drill attempt not found")

        existing = get_error_log_by_attempt(db, user_id, drill_attempt_id)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An error log for this drill attempt has already been recorded",
            )

    error_log = ErrorLog(
        user_id=user_id,
        drill_attempt_id=drill_attempt_id,
        error_category_id=error_category_id,
        incorrect_answer=incorrect_answer,
        corrected_answer=corrected_answer,
        notes=notes,
    )
    try:
        db.add(error_log)
        db.commit()
        db.refresh(error_log)
        return error_log
    except Exception:
        db.rollback()
        raise
