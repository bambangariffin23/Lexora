import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_csrf
from app.core.database import get_db
from app.models.user import User, UserSession
from app.models.vocabulary import Meaning
from app.repositories.vocabulary_repository import get_meaning_by_id, list_accessible_meanings
from app.schemas.vocabulary import MeaningCreate, MeaningOut, MeaningUpdate

router = APIRouter(prefix="/meanings", tags=["meanings"])


def _serialize_meaning(meaning: Meaning) -> MeaningOut:
    return MeaningOut(
        id=meaning.id,
        meaning_en=meaning.meaning_en,
        meaning_id=meaning.meaning_id,
        is_system=meaning.user_id is None,
        user_id=meaning.user_id,
        created_at=meaning.created_at,
    )


@router.get("", response_model=list[MeaningOut])
def list_meanings(
    q: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MeaningOut]:
    """List system meanings (user_id IS NULL) and current user's private meanings."""
    rows = list_accessible_meanings(db, current_user.id, q=q)
    return [_serialize_meaning(m) for m in rows]


@router.post("", response_model=MeaningOut, status_code=status.HTTP_201_CREATED)
def create_meaning(
    payload: MeaningCreate,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> MeaningOut:
    """Create a user-owned private meaning without modifying system meanings."""
    meaning = Meaning(
        user_id=session.user_id,
        meaning_en=payload.meaning_en,
        meaning_id=payload.meaning_id,
    )
    db.add(meaning)
    db.commit()
    db.refresh(meaning)
    return _serialize_meaning(meaning)


@router.patch("/{meaning_id}", response_model=MeaningOut)
def update_meaning(
    meaning_id: uuid.UUID,
    payload: MeaningUpdate,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> MeaningOut:
    meaning = get_meaning_by_id(db, meaning_id)
    if meaning is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meaning not found")
    if meaning.user_id is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="System meanings are read-only")
    if meaning.user_id != session.user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meaning not found")

    meaning.meaning_en = payload.meaning_en
    meaning.meaning_id = payload.meaning_id
    db.add(meaning)
    db.commit()
    db.refresh(meaning)
    return _serialize_meaning(meaning)


@router.delete("/{meaning_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_meaning(
    meaning_id: uuid.UUID,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> Response:
    meaning = get_meaning_by_id(db, meaning_id)
    if meaning is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meaning not found")
    if meaning.user_id is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="System meanings are read-only")
    if meaning.user_id != session.user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meaning not found")

    db.delete(meaning)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
