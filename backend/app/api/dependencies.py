from datetime import datetime, timezone

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import hash_session_token, verify_csrf_token
from app.models.user import User, UserSession
from app.repositories.user_repository import get_active_session_by_token_hash


def get_current_session(request: Request, db: Session = Depends(get_db)) -> UserSession:
    """Resolve and validate the current server-side session from cookie."""
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    token_hash = hash_session_token(raw_token)
    session = get_active_session_by_token_hash(db, token_hash)
    if session is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session")

    session.last_seen_at = datetime.now(timezone.utc)
    db.commit()
    return session


def get_current_user(session: UserSession = Depends(get_current_session)) -> User:
    """Return the authenticated active user."""
    return session.user


def require_csrf(
    session: UserSession = Depends(get_current_session),
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> UserSession:
    """Validate CSRF token header against the server-side session."""
    if not verify_csrf_token(session.csrf_token, x_csrf_token):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid CSRF token")
    return session
