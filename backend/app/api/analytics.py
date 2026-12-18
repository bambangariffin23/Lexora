import csv
from datetime import datetime, timedelta, timezone
import io
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.api.vocabularies import _serialize_vocabularies
from app.core.database import get_db
from app.models.grammar import DrillAttempt, ErrorCategory, ErrorLog
from app.models.srs import ReviewLog, SrsProgress
from app.models.user import User
from app.models.vocabulary import Vocabulary
from app.repositories.error_repository import get_user_error_counts_by_category, list_user_error_logs
from app.repositories.grammar_repository import list_user_attempts
from app.repositories.srs_repository import list_user_review_logs
from app.repositories.vocabulary_repository import list_user_vocabularies
from app.schemas.analytics import (
    AgainVocabularyStatOut,
    AnalyticsSummaryOut,
    CategoryCountOut,
    DailyActivityOut,
    RatingCountOut,
)

router = APIRouter(prefix="/analytics", tags=["analytics & export"])


@router.get("/summary", response_model=AnalyticsSummaryOut)
def get_analytics_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalyticsSummaryOut:
    """Return factual learning analytics with SRS and Grammar metrics strictly separated."""
    tz_name = current_user.settings.timezone if current_user.settings else "UTC"
    tz = ZoneInfo(tz_name)
    now_utc = datetime.now(timezone.utc)
    local_today = now_utc.astimezone(tz).date()

    # 1. Vocabulary counts
    active_vocab = db.execute(
        select(func.count(Vocabulary.id)).where(Vocabulary.user_id == current_user.id, Vocabulary.status == "active")
    ).scalar_one()
    archived_vocab = db.execute(
        select(func.count(Vocabulary.id)).where(Vocabulary.user_id == current_user.id, Vocabulary.status == "archived")
    ).scalar_one()
    total_vocab = active_vocab + archived_vocab

    learned_vocab = db.execute(
        select(func.count(SrsProgress.id)).where(SrsProgress.user_id == current_user.id)
    ).scalar_one()
    unlearned_vocab = max(0, active_vocab - learned_vocab)

    avg_ef_raw = db.execute(
        select(func.avg(SrsProgress.easiness_factor))
        .join(Vocabulary, Vocabulary.id == SrsProgress.vocabulary_id)
        .where(SrsProgress.user_id == current_user.id, Vocabulary.status == "active")
    ).scalar_one()
    avg_ef = round(float(avg_ef_raw), 2) if avg_ef_raw is not None else None

    # 2. Review rating distribution & factual pass rate (quality >= 3)
    rating_rows = db.execute(
        select(ReviewLog.rating, func.count(ReviewLog.id))
        .where(ReviewLog.user_id == current_user.id)
        .group_by(ReviewLog.rating)
    ).all()
    rating_counts_map = {row[0]: int(row[1]) for row in rating_rows}
    ordered_ratings = ["Again", "Hard", "Good", "Easy"]
    rating_distribution = [
        RatingCountOut(rating=r, count=rating_counts_map.get(r, 0)) for r in ordered_ratings
    ]
    total_reviews = sum(rating_counts_map.values())
    passed_reviews = sum(rating_counts_map.get(r, 0) for r in ("Hard", "Good", "Easy"))
    pass_rate = round((passed_reviews / total_reviews) * 100, 1) if total_reviews > 0 else None

    # 3. Daily review activity (last 14 local days)
    start_local_date = local_today - timedelta(days=13)
    start_utc = datetime.combine(start_local_date, datetime.min.time(), tzinfo=tz).astimezone(timezone.utc)
    recent_logs = db.execute(
        select(ReviewLog.reviewed_at, ReviewLog.quality).where(
            ReviewLog.user_id == current_user.id,
            ReviewLog.reviewed_at >= start_utc,
        )
    ).all()

    activity_map: dict = {
        start_local_date + timedelta(days=offset): [0, 0] for offset in range(14)
    }
    for reviewed_at, quality in recent_logs:
        local_day = reviewed_at.astimezone(tz).date()
        if local_day in activity_map:
            activity_map[local_day][0] += 1
            if quality >= 3:
                activity_map[local_day][1] += 1

    daily_activity = [
        DailyActivityOut(
            activity_date=day,
            reviews_count=counts[0],
            passed_count=counts[1],
        )
        for day, counts in sorted(activity_map.items())
    ]

    # 4. Factual vocabularies with highest observed 'Again' counts (no arbitrary leech threshold)
    again_rows = db.execute(
        select(
            Vocabulary.id,
            Vocabulary.word,
            Vocabulary.part_of_speech,
            func.count(ReviewLog.id).filter(ReviewLog.quality == 0).label("again_count"),
            func.count(ReviewLog.id).label("total_reviews"),
            SrsProgress.easiness_factor,
            SrsProgress.interval_days,
        )
        .join(SrsProgress, SrsProgress.vocabulary_id == Vocabulary.id)
        .join(ReviewLog, ReviewLog.srs_progress_id == SrsProgress.id)
        .where(SrsProgress.user_id == current_user.id)
        .group_by(
            Vocabulary.id,
            Vocabulary.word,
            Vocabulary.part_of_speech,
            SrsProgress.easiness_factor,
            SrsProgress.interval_days,
        )
        .having(func.count(ReviewLog.id).filter(ReviewLog.quality == 0) > 0)
        .order_by(desc("again_count"), SrsProgress.easiness_factor.asc())
        .limit(10)
    ).all()

    again_heavy = [
        AgainVocabularyStatOut(
            vocabulary_id=r[0],
            word=r[1],
            part_of_speech=r[2],
            again_count=int(r[3]),
            total_reviews=int(r[4]),
            easiness_factor=round(float(r[5]), 2),
            interval_days=int(r[6]),
        )
        for r in again_rows
    ]

    # 5. Grammar & Error Notebook factual counts (strictly separate domain)
    grammar_total = db.execute(
        select(func.count(DrillAttempt.id)).where(DrillAttempt.user_id == current_user.id)
    ).scalar_one()
    grammar_correct = db.execute(
        select(func.count(DrillAttempt.id)).where(
            DrillAttempt.user_id == current_user.id,
            DrillAttempt.is_correct.is_(True),
        )
    ).scalar_one()
    grammar_incorrect = db.execute(
        select(func.count(DrillAttempt.id)).where(
            DrillAttempt.user_id == current_user.id,
            DrillAttempt.is_correct.is_(False),
        )
    ).scalar_one()
    grammar_graded = grammar_correct + grammar_incorrect
    grammar_acc = round((grammar_correct / grammar_graded) * 100, 1) if grammar_graded > 0 else None

    error_total = db.execute(
        select(func.count(ErrorLog.id)).where(ErrorLog.user_id == current_user.id)
    ).scalar_one()
    errors_by_cat = [
        CategoryCountOut(category_name=cat.name, count=cnt)
        for cat, cnt in get_user_error_counts_by_category(db, current_user.id)
    ]

    return AnalyticsSummaryOut(
        timezone=tz_name,
        total_vocabularies=int(total_vocab),
        active_vocabularies=int(active_vocab),
        archived_vocabularies=int(archived_vocab),
        learned_vocabularies=int(learned_vocab),
        unlearned_vocabularies=int(unlearned_vocab),
        total_reviews=total_reviews,
        review_pass_rate_percent=pass_rate,
        average_easiness_factor=avg_ef,
        rating_distribution=rating_distribution,
        daily_review_activity=daily_activity,
        again_heavy_vocabularies=again_heavy,
        grammar_total_attempts=int(grammar_total),
        grammar_accuracy_percent=grammar_acc,
        error_total_count=int(error_total),
        errors_by_category=errors_by_cat,
        metric_notes=[
            "Tingkat keberhasilan ulasan SRS (quality >= 3) adalah metrik faktual sesi ulasan, bukan kurva retensi jangka panjang.",
            "Daftar kata dengan rating Again terbanyak diurutkan secara faktual tanpa ambang batas leech resmi (ditunda sesuai keputusan Tahap 0).",
            "Statistik Grammar dan Error Notebook dipisahkan sepenuhnya dari metrik SRS kosakata.",
        ],
    )


@router.get("/export.json")
def export_user_snapshot_json(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Export complete user learning snapshot in JSON format for external/Data Science analysis."""
    vocabs = _serialize_vocabularies(db, list_user_vocabularies(db, current_user.id))
    srs_rows = db.execute(select(SrsProgress).where(SrsProgress.user_id == current_user.id)).scalars().all()
    review_rows = list_user_review_logs(db, current_user.id, limit=5000)
    attempt_rows = list_user_attempts(db, current_user.id, limit=5000)
    error_rows = list_user_error_logs(db, current_user.id, limit=5000)

    payload = {
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "user": {
            "id": str(current_user.id),
            "email": current_user.email,
            "timezone": current_user.settings.timezone if current_user.settings else "UTC",
            "default_daily_new_word_goal": (
                current_user.settings.default_daily_new_word_goal if current_user.settings else 10
            ),
        },
        "vocabularies": [v.model_dump(mode="json") for v in vocabs],
        "srs_progress": [
            {
                "id": str(s.id),
                "vocabulary_id": str(s.vocabulary_id),
                "repetition": s.repetition,
                "easiness_factor": s.easiness_factor,
                "interval_days": s.interval_days,
                "next_review_at": s.next_review_at.isoformat(),
                "last_reviewed_at": s.last_reviewed_at.isoformat() if s.last_reviewed_at else None,
                "created_at": s.created_at.isoformat(),
            }
            for s in srs_rows
        ],
        "review_logs": [
            {
                "id": str(log.id),
                "srs_progress_id": str(log.srs_progress_id),
                "vocabulary_id": str(vocab.id),
                "word": vocab.word,
                "rating": log.rating,
                "quality": log.quality,
                "response_time_ms": log.response_time_ms,
                "reviewed_at": log.reviewed_at.isoformat(),
                "repetition_before": log.repetition_before,
                "repetition_after": log.repetition_after,
                "interval_before": log.interval_before,
                "interval_after": log.interval_after,
                "ef_before": log.ef_before,
                "ef_after": log.ef_after,
                "next_review_at_after": log.next_review_at_after.isoformat(),
            }
            for log, vocab in review_rows
        ],
        "drill_attempts": [
            {
                "id": str(att.id),
                "drill_title": drill.title,
                "question_type": item.question_type,
                "prompt": item.prompt,
                "submitted_answer": att.submitted_answer,
                "is_correct": att.is_correct,
                "attempted_at": att.attempted_at.isoformat(),
            }
            for att, item, drill in attempt_rows
        ],
        "error_logs": [
            {
                "id": str(err.id),
                "category": cat.name,
                "drill_attempt_id": str(err.drill_attempt_id) if err.drill_attempt_id else None,
                "incorrect_answer": err.incorrect_answer,
                "corrected_answer": err.corrected_answer,
                "notes": err.notes,
                "created_at": err.created_at.isoformat(),
            }
            for err, cat, _, _, _ in error_rows
        ],
    }

    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": 'attachment; filename="lexora_export.json"'},
    )


@router.get("/export.csv")
def export_vocabularies_csv(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export user's vocabularies in documented CSV format (without level column)."""
    vocabs = _serialize_vocabularies(db, list_user_vocabularies(db, current_user.id))
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "word",
            "part_of_speech",
            "meaning_en",
            "meaning_id",
            "v1",
            "v2",
            "v3",
            "v_ing",
            "is_stative",
            "collocation",
            "collocation_meaning",
            "example_en",
            "example_id",
            "tense_label",
            "source_title",
            "source_type",
            "source_url",
            "status",
        ]
    )

    for v in vocabs:
        forms_map: dict[str, list[str]] = {}
        for f in v.forms:
            forms_map.setdefault(f.form_type.upper(), []).append(f.form_value)
        first_meaning = v.meanings[0] if v.meanings else None
        first_colloc = v.collocations[0] if v.collocations else None
        first_ex = v.examples[0] if v.examples else None
        first_src = v.sources[0] if v.sources else None
        first_tense = v.tense_patterns[0] if v.tense_patterns else None

        writer.writerow(
            [
                v.word,
                v.part_of_speech or "",
                first_meaning.meaning_en or "" if first_meaning else "",
                first_meaning.meaning_id or "" if first_meaning else "",
                ";".join(forms_map.get("V1", [])),
                ";".join(forms_map.get("V2", [])),
                ";".join(forms_map.get("V3", [])),
                ";".join(forms_map.get("V-ING", forms_map.get("V_ING", []))),
                "true" if v.is_stative else "false",
                first_colloc.phrase if first_colloc else "",
                first_colloc.meaning or "" if first_colloc else "",
                first_ex.example_en if first_ex else "",
                first_ex.example_id or "" if first_ex else "",
                (first_ex.tense_pattern_name if first_ex and first_ex.tense_pattern_name else None)
                or (first_tense.name if first_tense else ""),
                (first_ex.source_title if first_ex and first_ex.source_title else None)
                or (first_src.title if first_src else ""),
                first_src.source_type if first_src else "",
                "",
                v.status,
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="lexora_vocabularies.csv"'},
    )
