import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_csrf
from app.core.database import get_db
from app.models.source import Tag
from app.models.user import User, UserSession
from app.repositories.source_repository import get_user_tag, get_user_tag_by_name, list_user_tags
from app.schemas.source import TagCreate, TagOut, TagUpdate

router = APIRouter(prefix="/tags", tags=["tags"])


@router.get("", response_model=list[TagOut])
def list_tags(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TagOut]:
    tags = list_user_tags(db, current_user.id)
    return [TagOut(id=t.id, name=t.name) for t in tags]


@router.post("", response_model=TagOut, status_code=status.HTTP_201_CREATED)
def create_tag(
    payload: TagCreate,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TagOut:
    existing = get_user_tag_by_name(db, session.user_id, payload.name)
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Tag already exists")

    tag = Tag(user_id=session.user_id, name=payload.name)
    db.add(tag)
    db.commit()
    db.refresh(tag)
    return TagOut(id=tag.id, name=tag.name)


@router.patch("/{tag_id}", response_model=TagOut)
def update_tag(
    tag_id: uuid.UUID,
    payload: TagUpdate,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TagOut:
    tag = get_user_tag(db, session.user_id, tag_id)
    if tag is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tag not found")

    duplicate = get_user_tag_by_name(db, session.user_id, payload.name)
    if duplicate is not None and duplicate.id != tag.id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Tag name already exists")

    tag.name = payload.name
    db.add(tag)
    db.commit()
    db.refresh(tag)
    return TagOut(id=tag.id, name=tag.name)


@router.delete("/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tag(
    tag_id: uuid.UUID,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> Response:
    tag = get_user_tag(db, session.user_id, tag_id)
    if tag is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tag not found")

    db.delete(tag)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
