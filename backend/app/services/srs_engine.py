from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal
from zoneinfo import ZoneInfo

RatingType = Literal["Again", "Hard", "Good", "Easy"]

RATING_QUALITY_MAP: dict[str, int] = {
    "Again": 0,
    "Hard": 3,
    "Good": 4,
    "Easy": 5,
}

INITIAL_EASINESS_FACTOR: float = 2.5
MIN_EASINESS_FACTOR: float = 1.30


@dataclass(frozen=True)
class Sm2State:
    repetition: int
    easiness_factor: float
    interval_days: int


@dataclass(frozen=True)
class Sm2Result:
    rating: RatingType
    quality: int
    repetition_before: int
    repetition_after: int
    interval_before: int
    interval_after: int
    ef_before: float
    ef_after: float
    next_review_at: datetime


def round_half_up_interval(value: Decimal) -> int:
    """Round a positive decimal interval to the nearest integer using round-half-up, minimum 1 day."""
    rounded = int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return max(1, rounded)


def compute_next_review_utc(reviewed_at: datetime, interval_days: int, user_timezone: str) -> datetime:
    """Compute start of local day (00:00) after interval_days in user_timezone, converted to UTC."""
    if reviewed_at.tzinfo is None:
        reviewed_utc = reviewed_at.replace(tzinfo=timezone.utc)
    else:
        reviewed_utc = reviewed_at.astimezone(timezone.utc)

    tz = ZoneInfo(user_timezone)
    local_review_date = reviewed_utc.astimezone(tz).date()
    target_local_date = local_review_date + timedelta(days=interval_days)
    target_local_start = datetime.combine(target_local_date, time.min, tzinfo=tz)
    return target_local_start.astimezone(timezone.utc)


def calculate_sm2(
    *,
    rating: RatingType,
    current_state: Sm2State | None,
    reviewed_at: datetime,
    user_timezone: str = "UTC",
) -> Sm2Result:
    """Pure SM-2 calculation aligned with Lexora PRD, DATABASE.md, and Tahap 0 decisions."""
    if rating not in RATING_QUALITY_MAP:
        raise ValueError(f"Unsupported rating: {rating}")

    quality = RATING_QUALITY_MAP[rating]
    if current_state is None:
        rep_before = 0
        ef_before = INITIAL_EASINESS_FACTOR
        interval_before = 0
    else:
        rep_before = current_state.repetition
        ef_before = current_state.easiness_factor
        interval_before = current_state.interval_days

    delta = 0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)
    ef_after = max(MIN_EASINESS_FACTOR, round(ef_before + delta, 4))

    if quality < 3:
        rep_after = 0
        interval_after = 1
    else:
        rep_after = rep_before + 1
        if rep_after == 1:
            interval_after = 1
        elif rep_after == 2:
            interval_after = 6
        else:
            raw_interval = Decimal(str(interval_before)) * Decimal(str(ef_after))
            interval_after = round_half_up_interval(raw_interval)

    next_review_at = compute_next_review_utc(reviewed_at, interval_after, user_timezone)

    return Sm2Result(
        rating=rating,
        quality=quality,
        repetition_before=rep_before,
        repetition_after=rep_after,
        interval_before=interval_before,
        interval_after=interval_after,
        ef_before=ef_before,
        ef_after=ef_after,
        next_review_at=next_review_at,
    )
