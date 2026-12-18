from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_csrf
from app.core.database import get_db
from app.models.user import DailyGoal, User, UserSession, UserSetting
from app.repositories.srs_repository import get_daily_goal_override
from app.schemas.srs import DailyGoalOut, DailyGoalUpsert, UserSettingsOut, UserSettingsUpdate
from app.services.srs_service import count_learned_today, get_effective_daily_goal, get_local_day_bounds_utc

router = APIRouter(tags=["settings & goals"])


@router.get("/settings", response_model=UserSettingsOut)
def get_settings_endpoint(current_user: User = Depends(get_current_user)) -> UserSettingsOut:
    user_settings = current_user.settings
    return UserSettingsOut(
        timezone=user_settings.timezone if user_settings else "UTC",
        default_daily_new_word_goal=user_settings.default_daily_new_word_goal if user_settings else 10,
    )


@router.patch("/settings", response_model=UserSettingsOut)
def update_settings_endpoint(
    payload: UserSettingsUpdate,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> UserSettingsOut:
    user = session.user
    user_settings = user.settings
    if user_settings is None:
        user_settings = UserSetting(user_id=user.id)
        db.add(user_settings)
        db.flush()

    if payload.timezone is not None:
        user_settings.timezone = payload.timezone
    if payload.default_daily_new_word_goal is not None:
        user_settings.default_daily_new_word_goal = payload.default_daily_new_word_goal

    db.add(user_settings)
    db.commit()
    db.refresh(user_settings)
    return UserSettingsOut(
        timezone=user_settings.timezone,
        default_daily_new_word_goal=user_settings.default_daily_new_word_goal,
    )


@router.get("/goals/today", response_model=DailyGoalOut)
def get_today_goal(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DailyGoalOut:
    tz_name = current_user.settings.timezone if current_user.settings else "UTC"
    local_today, day_start_utc, day_end_utc = get_local_day_bounds_utc(tz_name)
    override = get_daily_goal_override(db, current_user.id, local_today)
    goal_val = get_effective_daily_goal(db, current_user, local_today)
    learned_today = count_learned_today(db, current_user, day_start_utc, day_end_utc)
    return DailyGoalOut(
        goal_date=local_today,
        new_word_goal=goal_val,
        is_override=override is not None,
        learned_today_count=learned_today,
        remaining_new_quota=max(0, goal_val - learned_today),
    )


@router.put("/goals/today", response_model=DailyGoalOut)
def set_today_goal(
    payload: DailyGoalUpsert,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> DailyGoalOut:
    user = session.user
    tz_name = user.settings.timezone if user.settings else "UTC"
    local_today, day_start_utc, day_end_utc = get_local_day_bounds_utc(tz_name)
    return _upsert_goal_for_date(db, user, local_today, payload.new_word_goal, day_start_utc, day_end_utc)


@router.put("/goals/daily/{goal_date}", response_model=DailyGoalOut)
def set_daily_goal_by_date(
    goal_date: date,
    payload: DailyGoalUpsert,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> DailyGoalOut:
    user = session.user
    tz_name = user.settings.timezone if user.settings else "UTC"
    _, day_start_utc, day_end_utc = get_local_day_bounds_utc(tz_name)
    return _upsert_goal_for_date(db, user, goal_date, payload.new_word_goal, day_start_utc, day_end_utc)


def _upsert_goal_for_date(
    db: Session,
    user: User,
    goal_date: date,
    new_word_goal: int,
    day_start_utc: object,
    day_end_utc: object,
) -> DailyGoalOut:
    if new_word_goal < 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Goal must be >= 0")

    override = get_daily_goal_override(db, user.id, goal_date)
    if override is None:
        override = DailyGoal(user_id=user.id, goal_date=goal_date, new_word_goal=new_word_goal)
    else:
        override.new_word_goal = new_word_goal
    db.add(override)
    db.commit()

    learned_today = count_learned_today(db, user, day_start_utc, day_end_utc)  # type: ignore[arg-type]
    return DailyGoalOut(
        goal_date=goal_date,
        new_word_goal=new_word_goal,
        is_override=True,
        learned_today_count=learned_today,
        remaining_new_quota=max(0, new_word_goal - learned_today),
    )
