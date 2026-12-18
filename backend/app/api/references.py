from fastapi import APIRouter, Depends
from pydantic import BaseModel
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.models.grammar import ErrorCategory
from app.models.user import User
from app.models.vocabulary import TensePattern
from app.services.system_seeder import PARTS_OF_SPEECH

router = APIRouter(prefix="/references", tags=["references"])


class TensePatternOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    pattern: str | None


class ErrorCategoryOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None


@router.get("/parts-of-speech", response_model=list[str])
def list_parts_of_speech(_: User = Depends(get_current_user)) -> list[str]:
    """Return standard English parts of speech suggestions."""
    return PARTS_OF_SPEECH


@router.get("/tense-patterns", response_model=list[TensePatternOut])
def list_tense_patterns(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TensePatternOut]:
    """Return read-only system tense patterns."""
    rows = db.execute(select(TensePattern).order_by(TensePattern.name)).scalars().all()
    return [
        TensePatternOut(id=row.id, name=row.name, description=row.description, pattern=row.pattern)
        for row in rows
    ]


@router.get("/error-categories", response_model=list[ErrorCategoryOut])
def list_error_categories(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ErrorCategoryOut]:
    """Return read-only system error categories."""
    rows = db.execute(select(ErrorCategory).order_by(ErrorCategory.name)).scalars().all()
    return [ErrorCategoryOut(id=row.id, name=row.name, description=row.description) for row in rows]
