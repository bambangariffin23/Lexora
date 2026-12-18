from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    SlidingWindowRateLimiter,
    generate_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.api.dependencies import get_current_session, require_csrf
from app.models.user import User, UserSession
from app.repositories.user_repository import (
    create_user_session,
    create_user_with_settings,
    get_user_by_email,
    revoke_all_user_sessions,
    revoke_session,
)
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, UserPublic

router = APIRouter(prefix="/auth", tags=["auth"])

_settings = get_settings()
auth_rate_limiter = SlidingWindowRateLimiter(
    max_attempts=_settings.rate_limit_auth_max_attempts,
    window_seconds=_settings.rate_limit_auth_window_seconds,
)


def _client_key(request: Request, action: str) -> str:
    host = request.client.host if request.client else "unknown"
    return f"{action}:{host}"


def _to_user_public(user: User) -> UserPublic:
    user_settings = user.settings
    return UserPublic(
        id=user.id,
        email=user.email,
        is_active=user.is_active,
        timezone=user_settings.timezone if user_settings else "UTC",
        default_daily_new_word_goal=user_settings.default_daily_new_word_goal if user_settings else 10,
        created_at=user.created_at,
    )


def _set_session_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.session_cookie_name,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    """Open multi-user registration with rate limiting and session cookie creation."""
    if not auth_rate_limiter.allow(_client_key(request, "register")):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many registration attempts")

    existing = get_user_by_email(db, payload.email)
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    user = create_user_with_settings(
        db,
        email=payload.email,
        password_hash=hash_password(payload.password),
        user_timezone=payload.timezone,
        default_daily_new_word_goal=payload.default_daily_new_word_goal,
    )

    raw_token = generate_token()
    csrf_token = generate_token()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=get_settings().session_ttl_hours)
    create_user_session(
        db,
        user_id=user.id,
        session_token_hash=hash_session_token(raw_token),
        csrf_token=csrf_token,
        expires_at=expires_at,
    )
    db.commit()
    db.refresh(user)

    _set_session_cookie(response, raw_token)
    return AuthResponse(user=_to_user_public(user), csrf_token=csrf_token)


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    """Authenticate an active user with email and password and issue a server-side session."""
    if not auth_rate_limiter.allow(_client_key(request, "login")):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many login attempts")

    user = get_user_by_email(db, payload.email)
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    raw_token = generate_token()
    csrf_token = generate_token()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=get_settings().session_ttl_hours)
    create_user_session(
        db,
        user_id=user.id,
        session_token_hash=hash_session_token(raw_token),
        csrf_token=csrf_token,
        expires_at=expires_at,
    )
    db.commit()

    _set_session_cookie(response, raw_token)
    return AuthResponse(user=_to_user_public(user), csrf_token=csrf_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    """Revoke the active server-side session and clear the session cookie."""
    revoke_session(db, session)
    db.commit()
    _clear_session_cookie(response)


@router.get("/me", response_model=AuthResponse)
def get_me(session: UserSession = Depends(get_current_session)) -> AuthResponse:
    """Return the authenticated user's profile and active CSRF token."""
    return AuthResponse(user=_to_user_public(session.user), csrf_token=session.csrf_token)


@router.post("/deactivate", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_account(
    response: Response,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> None:
    """Soft-delete / deactivate the current account and revoke all active sessions."""
    user = session.user
    user.is_active = False
    user.deactivated_at = datetime.now(timezone.utc)
    db.add(user)
    revoke_all_user_sessions(db, user.id)
    db.commit()
    _clear_session_cookie(response)
