from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.models.source import Source, Tag
from app.models.srs import SrsProgress
from app.models.user import DailyGoal, User
from app.models.vocabulary import Vocabulary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


class DashboardSummaryOut(BaseModel):
    active_vocabularies: int
    archived_vocabularies: int
    sources_count: int
    tags_count: int
    due_reviews_count: int
    daily_new_word_goal: int
    learned_today_count: int
    timezone: str


@router.get("/summary", response_model=DashboardSummaryOut)
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardSummaryOut:
    tz_name = current_user.settings.timezone if current_user.settings else "UTC"
    default_goal = current_user.settings.default_daily_new_word_goal if current_user.settings else 10
    tz = ZoneInfo(tz_name)

    now_utc = datetime.now(timezone.utc)
    local_today = now_utc.astimezone(tz).date()
    day_start_utc = datetime.combine(local_today, time.min, tzinfo=tz).astimezone(timezone.utc)
    day_end_utc = datetime.combine(local_today + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc)

    active_count = db.execute(
        select(func.count(Vocabulary.id)).where(Vocabulary.user_id == current_user.id, Vocabulary.status == "active")
    ).scalar_one()
    archived_count = db.execute(
        select(func.count(Vocabulary.id)).where(Vocabulary.user_id == current_user.id, Vocabulary.status == "archived")
    ).scalar_one()
    sources_count = db.execute(
        select(func.count(Source.id)).where(Source.user_id == current_user.id)
    ).scalar_one()
    tags_count = db.execute(
        select(func.count(Tag.id)).where(Tag.user_id == current_user.id)
    ).scalar_one()

    due_reviews_count = db.execute(
        select(func.count(SrsProgress.id))
        .join(Vocabulary, Vocabulary.id == SrsProgress.vocabulary_id)
        .where(
            SrsProgress.user_id == current_user.id,
            Vocabulary.status == "active",
            SrsProgress.next_review_at <= now_utc,
        )
    ).scalar_one()

    override_goal = db.execute(
        select(DailyGoal.new_word_goal).where(
            DailyGoal.user_id == current_user.id,
            DailyGoal.goal_date == local_today,
        )
    ).scalar_one_or_none()
    daily_goal = override_goal if override_goal is not None else default_goal

    learned_today_count = db.execute(
        select(func.count(SrsProgress.id)).where(
            SrsProgress.user_id == current_user.id,
            SrsProgress.created_at >= day_start_utc,
            SrsProgress.created_at < day_end_utc,
        )
    ).scalar_one()

    return DashboardSummaryOut(
        active_vocabularies=active_count,
        archived_vocabularies=archived_count,
        sources_count=sources_count,
        tags_count=tags_count,
        due_reviews_count=due_reviews_count,
        daily_new_word_goal=daily_goal,
        learned_today_count=learned_today_count,
        timezone=tz_name,
    )
