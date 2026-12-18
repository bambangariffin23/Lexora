from datetime import datetime, timezone
import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.models.user import User, UserSession, UserSetting


def get_user_by_email(db: Session, email: str) -> User | None:
    stmt = select(User).options(joinedload(User.settings)).where(User.email == email.strip().lower())
    return db.execute(stmt).scalar_one_or_none()


def get_user_by_id(db: Session, user_id: uuid.UUID) -> User | None:
    stmt = select(User).options(joinedload(User.settings)).where(User.id == user_id)
    return db.execute(stmt).scalar_one_or_none()


def create_user_with_settings(
    db: Session,
    *,
    email: str,
    password_hash: str,
    user_timezone: str = "UTC",
    default_daily_new_word_goal: int = 10,
) -> User:
    user = User(email=email.strip().lower(), password_hash=password_hash, is_active=True)
    db.add(user)
    db.flush()

    settings = UserSetting(
        user_id=user.id,
        timezone=user_timezone,
        default_daily_new_word_goal=default_daily_new_word_goal,
    )
    db.add(settings)
    db.flush()
    db.refresh(user)
    return user


def create_user_session(
    db: Session,
    *,
    user_id: uuid.UUID,
    session_token_hash: str,
    csrf_token: str,
    expires_at: datetime,
) -> UserSession:
    session = UserSession(
        user_id=user_id,
        session_token_hash=session_token_hash,
        csrf_token=csrf_token,
        expires_at=expires_at,
        last_seen_at=datetime.now(timezone.utc),
    )
    db.add(session)
    db.flush()
    return session


def get_active_session_by_token_hash(db: Session, session_token_hash: str) -> UserSession | None:
    now = datetime.now(timezone.utc)
    stmt = (
        select(UserSession)
        .options(joinedload(UserSession.user).joinedload(User.settings))
        .where(
            UserSession.session_token_hash == session_token_hash,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
    )
    session = db.execute(stmt).scalar_one_or_none()
    if session is None or not session.user.is_active:
        return None
    return session


def revoke_session(db: Session, session: UserSession) -> None:
    session.revoked_at = datetime.now(timezone.utc)
    db.add(session)


def revoke_all_user_sessions(db: Session, user_id: uuid.UUID) -> None:
    now = datetime.now(timezone.utc)
    stmt = (
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.execute(stmt)
