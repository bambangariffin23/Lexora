import uuid

from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.models.grammar import Drill, DrillAttempt, DrillItem, ErrorCategory, ErrorLog


def list_error_categories(db: Session) -> list[ErrorCategory]:
    return list(db.execute(select(ErrorCategory).order_by(ErrorCategory.name)).scalars().all())


def get_error_category_by_id(db: Session, category_id: uuid.UUID) -> ErrorCategory | None:
    return db.execute(select(ErrorCategory).where(ErrorCategory.id == category_id)).scalar_one_or_none()


def get_user_drill_attempt(db: Session, user_id: uuid.UUID, attempt_id: uuid.UUID) -> DrillAttempt | None:
    return db.execute(
        select(DrillAttempt).where(DrillAttempt.id == attempt_id, DrillAttempt.user_id == user_id)
    ).scalar_one_or_none()


def get_error_log_by_attempt(
    db: Session, user_id: uuid.UUID, drill_attempt_id: uuid.UUID
) -> ErrorLog | None:
    return db.execute(
        select(ErrorLog).where(
            ErrorLog.user_id == user_id,
            ErrorLog.drill_attempt_id == drill_attempt_id,
        )
    ).scalar_one_or_none()


def _error_query_with_joins(user_id: uuid.UUID):
    return (
        select(ErrorLog, ErrorCategory, DrillAttempt, DrillItem, Drill)
        .join(ErrorCategory, ErrorCategory.id == ErrorLog.error_category_id)
        .outerjoin(DrillAttempt, DrillAttempt.id == ErrorLog.drill_attempt_id)
        .outerjoin(DrillItem, DrillItem.id == DrillAttempt.drill_item_id)
        .outerjoin(Drill, Drill.id == DrillItem.drill_id)
        .where(ErrorLog.user_id == user_id)
    )


def list_user_error_logs(
    db: Session,
    user_id: uuid.UUID,
    *,
    error_category_id: uuid.UUID | None = None,
    q: str | None = None,
    limit: int | None = None,
) -> list[tuple[ErrorLog, ErrorCategory, DrillAttempt | None, DrillItem | None, Drill | None]]:
    stmt = _error_query_with_joins(user_id)
    if error_category_id is not None:
        stmt = stmt.where(ErrorLog.error_category_id == error_category_id)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                ErrorLog.incorrect_answer.ilike(pattern),
                ErrorLog.corrected_answer.ilike(pattern),
                ErrorLog.notes.ilike(pattern),
            )
        )
    stmt = stmt.order_by(ErrorLog.created_at.desc())
    if limit is not None:
        stmt = stmt.limit(limit)
    rows = db.execute(stmt).all()
    return [(r[0], r[1], r[2], r[3], r[4]) for r in rows]


def get_user_error_log_detail(
    db: Session, user_id: uuid.UUID, error_id: uuid.UUID
) -> tuple[ErrorLog, ErrorCategory, DrillAttempt | None, DrillItem | None, Drill | None] | None:
    stmt = _error_query_with_joins(user_id).where(ErrorLog.id == error_id)
    row = db.execute(stmt).first()
    if row is None:
        return None
    return row[0], row[1], row[2], row[3], row[4]


def get_user_error_counts_by_category(
    db: Session, user_id: uuid.UUID
) -> list[tuple[ErrorCategory, int]]:
    counts_rows = db.execute(
        select(ErrorLog.error_category_id, func.count(ErrorLog.id))
        .where(ErrorLog.user_id == user_id)
        .group_by(ErrorLog.error_category_id)
    ).all()
    count_map = {row[0]: int(row[1]) for row in counts_rows}

    categories = list_error_categories(db)
    paired = [(cat, count_map.get(cat.id, 0)) for cat in categories]
    paired.sort(key=lambda pair: (-pair[1], pair[0].name.lower()))
    return paired


def get_user_frequent_mistakes(
    db: Session, user_id: uuid.UUID, *, limit: int = 5
) -> list[tuple[str, str, int]]:
    """Return factual top recurring mistakes ordered by exact recorded count."""
    norm_incorrect = func.lower(func.btrim(ErrorLog.incorrect_answer))
    rows = db.execute(
        select(
            func.min(ErrorLog.incorrect_answer),
            ErrorCategory.name,
            func.count(ErrorLog.id).label("occurrences"),
        )
        .join(ErrorCategory, ErrorCategory.id == ErrorLog.error_category_id)
        .where(ErrorLog.user_id == user_id)
        .group_by(norm_incorrect, ErrorCategory.name)
        .order_by(desc("occurrences"), func.min(ErrorLog.incorrect_answer))
        .limit(limit)
    ).all()
    return [(r[0], r[1], int(r[2])) for r in rows]
