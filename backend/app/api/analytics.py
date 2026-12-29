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
from app.models.grammar import Drill, DrillAttempt, DrillItem, ErrorLog
from app.models.srs import ReviewLog, SrsProgress
from app.models.user import DailyGoal, User
from app.models.vocabulary import Vocabulary
from app.repositories.error_repository import get_user_error_counts_by_category, list_user_error_logs
from app.repositories.grammar_repository import list_user_attempts
from app.repositories.srs_repository import list_user_review_logs
from app.repositories.vocabulary_repository import list_user_vocabularies
from app.services.import_export_service import sanitize_csv_cell
from app.schemas.analytics import (
    AgainVocabularyStatOut,
    AnalyticsSummaryOut,
    BucketCountOut,
    CategoryCountOut,
    DailyActivityOut,
    DailyGrammarActivityOut,
    DrillMistakeStatOut,
    EfSummaryOut,
    ErrorPeriodComparisonOut,
    GoalAchievementDayOut,
    MetricDefinitionSummaryOut,
    RatingCountOut,
)

router = APIRouter(prefix="/analytics", tags=["analytics & export"])

METRIC_DEFINITIONS: list[MetricDefinitionSummaryOut] = [
    MetricDefinitionSummaryOut(
        name="Tingkat Keberhasilan Ulasan (Factual Pass Rate)",
        source="review_logs(quality)",
        formula="(COUNT(quality >= 3) / COUNT(*)) * 100",
        limitation="Mengukur hasil sesi ulasan aktual, bukan kurva retensi jangka panjang (menunggu keputusan Tahap 8).",
        status="Deskriptif",
    ),
    MetricDefinitionSummaryOut(
        name="Distribusi Interval SRS",
        source="srs_progress(interval_days)",
        formula="Pengelompokan faktual kartu aktif ke bucket 1 hari, 2-6 hari, 7-21 hari, >21 hari",
        limitation="Tidak menentukan definisi penguasaan permanen tanpa persetujuan formula penguasaan.",
        status="Deskriptif (Menunggu Keputusan Lanjutan)",
    ),
    MetricDefinitionSummaryOut(
        name="Perubahan Easiness Factor (EF)",
        source="review_logs(ef_before, ef_after), srs_progress(easiness_factor)",
        formula="AVG(ef_after - ef_before) serta AVG/MIN/MAX EF aktif",
        limitation="EF dibatasi minimum 1.30 sesuai SM-2; merefleksikan kemudahan relatif ulasan.",
        status="Final (Deskriptif)",
    ),
    MetricDefinitionSummaryOut(
        name="Kandidat Kata Sulit (Leech Candidates)",
        source="review_logs(quality), srs_progress, vocabularies",
        formula="COUNT(quality == 0) per kosakata (> 0), diurutkan menurun",
        limitation="Tidak menggunakan threshold leech sembarang; ambang leech resmi menunggu keputusan Tahap 8.",
        status="Deskriptif (Menunggu Keputusan Tahap 8)",
    ),
    MetricDefinitionSummaryOut(
        name="Akurasi & Kesalahan Latihan Grammar",
        source="drill_attempts(is_correct), drills(title), error_logs",
        formula="(COUNT(is_correct = true) / COUNT(is_correct IS NOT NULL)) * 100",
        limitation="Domain Grammar dipisahkan penuh dari SRS kosakata dan tidak memengaruhi EF/interval.",
        status="Final",
    ),
]


@router.get("/summary", response_model=AnalyticsSummaryOut)
def get_analytics_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalyticsSummaryOut:
    """Return factual learning analytics with SRS and Grammar metrics strictly separated."""
    tz_name = current_user.settings.timezone if current_user.settings else "UTC"
    default_goal = current_user.settings.default_daily_new_word_goal if current_user.settings else 10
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

    # 2. EF summary & interval distribution across active SRS progress
    active_srs_rows = db.execute(
        select(SrsProgress.easiness_factor, SrsProgress.interval_days)
        .join(Vocabulary, Vocabulary.id == SrsProgress.vocabulary_id)
        .where(SrsProgress.user_id == current_user.id, Vocabulary.status == "active")
    ).all()

    if active_srs_rows:
        efs = [float(r[0]) for r in active_srs_rows]
        avg_ef = round(sum(efs) / len(efs), 2)
        min_ef = round(min(efs), 2)
        max_ef = round(max(efs), 2)
    else:
        avg_ef = min_ef = max_ef = None

    avg_ef_delta_raw = db.execute(
        select(func.avg(ReviewLog.ef_after - ReviewLog.ef_before)).where(ReviewLog.user_id == current_user.id)
    ).scalar_one()
    avg_ef_delta = round(float(avg_ef_delta_raw), 4) if avg_ef_delta_raw is not None else None

    buckets = {"1 hari": 0, "2-6 hari": 0, "7-21 hari": 0, ">21 hari": 0}
    for _, interval_days in active_srs_rows:
        if interval_days <= 1:
            buckets["1 hari"] += 1
        elif interval_days <= 6:
            buckets["2-6 hari"] += 1
        elif interval_days <= 21:
            buckets["7-21 hari"] += 1
        else:
            buckets[">21 hari"] += 1
    interval_distribution = [BucketCountOut(label=k, count=v) for k, v in buckets.items()]

    # 3. Review rating distribution & factual pass/fail counts
    rating_rows = db.execute(
        select(ReviewLog.rating, func.count(ReviewLog.id))
        .where(ReviewLog.user_id == current_user.id)
        .group_by(ReviewLog.rating)
    ).all()
    rating_counts_map = {row[0]: int(row[1]) for row in rating_rows}
    ordered_ratings = ["Again", "Hard", "Good", "Easy"]
    rating_distribution = [RatingCountOut(rating=r, count=rating_counts_map.get(r, 0)) for r in ordered_ratings]
    total_reviews = sum(rating_counts_map.values())
    passed_reviews = sum(rating_counts_map.get(r, 0) for r in ("Hard", "Good", "Easy"))
    failed_reviews = rating_counts_map.get("Again", 0)
    pass_rate = round((passed_reviews / total_reviews) * 100, 1) if total_reviews > 0 else None

    # 4. Daily review activity & Goal vs Achievement (last 14 local days)
    start_local_date = local_today - timedelta(days=13)
    start_utc = datetime.combine(start_local_date, datetime.min.time(), tzinfo=tz).astimezone(timezone.utc)
    recent_logs = db.execute(
        select(ReviewLog.reviewed_at, ReviewLog.quality).where(
            ReviewLog.user_id == current_user.id,
            ReviewLog.reviewed_at >= start_utc,
        )
    ).all()

    activity_map: dict = {start_local_date + timedelta(days=offset): [0, 0, 0] for offset in range(14)}
    for reviewed_at, quality in recent_logs:
        local_day = reviewed_at.astimezone(tz).date()
        if local_day in activity_map:
            activity_map[local_day][0] += 1
            if quality >= 3:
                activity_map[local_day][1] += 1
            else:
                activity_map[local_day][2] += 1

    daily_activity = [
        DailyActivityOut(
            activity_date=day,
            reviews_count=counts[0],
            passed_count=counts[1],
            failed_count=counts[2],
        )
        for day, counts in sorted(activity_map.items())
    ]

    new_srs_14d = db.execute(
        select(SrsProgress.created_at).where(
            SrsProgress.user_id == current_user.id,
            SrsProgress.created_at >= start_utc,
        )
    ).scalars().all()
    learned_by_day: dict = {start_local_date + timedelta(days=offset): 0 for offset in range(14)}
    for created_at in new_srs_14d:
        ld = created_at.astimezone(tz).date()
        if ld in learned_by_day:
            learned_by_day[ld] += 1

    goal_overrides = db.execute(
        select(DailyGoal.goal_date, DailyGoal.new_word_goal).where(
            DailyGoal.user_id == current_user.id,
            DailyGoal.goal_date >= start_local_date,
            DailyGoal.goal_date <= local_today,
        )
    ).all()
    goal_map = {row[0]: int(row[1]) for row in goal_overrides}
    goal_vs_achievement = [
        GoalAchievementDayOut(
            activity_date=day,
            target_new_words=goal_map.get(day, default_goal),
            learned_new_words=learned_by_day[day],
        )
        for day in sorted(learned_by_day.keys())
    ]

    # 5. Leech candidates (factual Again count, no arbitrary threshold)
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

    # 6. Grammar domain metrics (strictly separated)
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
    grammar_pending = db.execute(
        select(func.count(DrillAttempt.id)).where(
            DrillAttempt.user_id == current_user.id,
            DrillAttempt.is_correct.is_(None),
        )
    ).scalar_one()
    grammar_graded = grammar_correct + grammar_incorrect
    grammar_acc = round((grammar_correct / grammar_graded) * 100, 1) if grammar_graded > 0 else None

    recent_attempts = db.execute(
        select(DrillAttempt.attempted_at, DrillAttempt.is_correct).where(
            DrillAttempt.user_id == current_user.id,
            DrillAttempt.attempted_at >= start_utc,
        )
    ).all()
    grammar_day_map: dict = {start_local_date + timedelta(days=offset): [0, 0, 0] for offset in range(14)}
    for attempted_at, is_correct in recent_attempts:
        ld = attempted_at.astimezone(tz).date()
        if ld in grammar_day_map:
            grammar_day_map[ld][0] += 1
            if is_correct is True:
                grammar_day_map[ld][1] += 1
            elif is_correct is False:
                grammar_day_map[ld][2] += 1
    daily_grammar_activity = [
        DailyGrammarActivityOut(
            activity_date=day,
            attempts_count=vals[0],
            correct_count=vals[1],
            incorrect_count=vals[2],
        )
        for day, vals in sorted(grammar_day_map.items())
    ]

    drill_mistake_rows = db.execute(
        select(
            Drill.id,
            Drill.title,
            func.count(DrillAttempt.id).filter(DrillAttempt.is_correct.is_(False)).label("incorrect_count"),
            func.count(DrillAttempt.id).label("total_attempts"),
        )
        .join(DrillItem, DrillItem.drill_id == Drill.id)
        .join(DrillAttempt, DrillAttempt.drill_item_id == DrillItem.id)
        .where(DrillAttempt.user_id == current_user.id)
        .group_by(Drill.id, Drill.title)
        .having(func.count(DrillAttempt.id).filter(DrillAttempt.is_correct.is_(False)) > 0)
        .order_by(desc("incorrect_count"), Drill.title)
        .limit(10)
    ).all()
    grammar_mistakes_by_drill = [
        DrillMistakeStatOut(
            drill_id=r[0],
            drill_title=r[1],
            incorrect_count=int(r[2]),
            total_attempts=int(r[3]),
        )
        for r in drill_mistake_rows
    ]

    # 7. Error Notebook domain + period comparison
    error_total = db.execute(
        select(func.count(ErrorLog.id)).where(ErrorLog.user_id == current_user.id)
    ).scalar_one()
    cat_pairs = get_user_error_counts_by_category(db, current_user.id)
    errors_by_cat = [CategoryCountOut(category_name=cat.name, count=cnt) for cat, cnt in cat_pairs]
    top_error_cat = cat_pairs[0][0].name if cat_pairs and cat_pairs[0][1] > 0 else None

    cur_7d_start = datetime.combine(local_today - timedelta(days=6), datetime.min.time(), tzinfo=tz).astimezone(
        timezone.utc
    )
    prev_7d_start = datetime.combine(local_today - timedelta(days=13), datetime.min.time(), tzinfo=tz).astimezone(
        timezone.utc
    )
    cur_7d_count = db.execute(
        select(func.count(ErrorLog.id)).where(
            ErrorLog.user_id == current_user.id,
            ErrorLog.created_at >= cur_7d_start,
        )
    ).scalar_one()
    prev_7d_count = db.execute(
        select(func.count(ErrorLog.id)).where(
            ErrorLog.user_id == current_user.id,
            ErrorLog.created_at >= prev_7d_start,
            ErrorLog.created_at < cur_7d_start,
        )
    ).scalar_one()

    has_sufficient_comparison = prev_7d_count > 0 and (cur_7d_count + prev_7d_count) >= 2
    comparison_note = (
        f"7 hari terakhir: {cur_7d_count} catatan vs 7 hari sebelumnya: {prev_7d_count} catatan."
        if has_sufficient_comparison
        else "Data pembanding pada periode 7 hari sebelumnya belum mencukupi untuk menarik kesimpulan tren."
    )

    return AnalyticsSummaryOut(
        timezone=tz_name,
        total_vocabularies=int(total_vocab),
        active_vocabularies=int(active_vocab),
        archived_vocabularies=int(archived_vocab),
        learned_vocabularies=int(learned_vocab),
        unlearned_vocabularies=int(unlearned_vocab),
        total_reviews=total_reviews,
        review_passed_count=passed_reviews,
        review_failed_count=failed_reviews,
        review_pass_rate_percent=pass_rate,
        average_easiness_factor=avg_ef,
        ef_summary=EfSummaryOut(
            average_ef=avg_ef,
            min_ef=min_ef,
            max_ef=max_ef,
            average_delta_per_review=avg_ef_delta,
        ),
        interval_distribution=interval_distribution,
        rating_distribution=rating_distribution,
        daily_review_activity=daily_activity,
        goal_vs_achievement_14d=goal_vs_achievement,
        again_heavy_vocabularies=again_heavy,
        grammar_total_attempts=int(grammar_total),
        grammar_graded_attempts=int(grammar_graded),
        grammar_correct_attempts=int(grammar_correct),
        grammar_incorrect_attempts=int(grammar_incorrect),
        grammar_pending_self_grade=int(grammar_pending),
        grammar_accuracy_percent=grammar_acc,
        daily_grammar_activity=daily_grammar_activity,
        grammar_mistakes_by_drill=grammar_mistakes_by_drill,
        error_total_count=int(error_total),
        top_error_category=top_error_cat,
        errors_by_category=errors_by_cat,
        error_period_comparison=ErrorPeriodComparisonOut(
            current_7d_count=int(cur_7d_count),
            previous_7d_count=int(prev_7d_count),
            has_sufficient_comparison_data=has_sufficient_comparison,
            note=comparison_note,
        ),
        metric_definitions=METRIC_DEFINITIONS,
        metric_notes=[
            "Tingkat keberhasilan ulasan SRS (quality >= 3) adalah metrik faktual sesi ulasan, bukan kurva retensi jangka panjang.",
            "Distribusi interval dan daftar kandidat kata sulit (Again terbanyak) bersifat deskriptif; formula penguasaan dan ambang leech resmi menunggu keputusan Tahap 8.",
            "Statistik Grammar dan Error Notebook dipisahkan sepenuhnya dari metrik SRS kosakata.",
        ],
    )


@router.get("/export.json")
def export_user_snapshot_json(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Export complete user learning snapshot in JSON format without sensitive auth fields."""
    vocabs = _serialize_vocabularies(db, list_user_vocabularies(db, current_user.id))
    srs_rows = db.execute(select(SrsProgress).where(SrsProgress.user_id == current_user.id)).scalars().all()
    review_rows = list_user_review_logs(db, current_user.id, limit=5000)
    attempt_rows = list_user_attempts(db, current_user.id, limit=5000)
    error_rows = list_user_error_logs(db, current_user.id, limit=5000)

    payload = {
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "user": {
            "id": str(current_user.id),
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
    """Export user's vocabularies in documented CSV format (without level column or auth secrets)."""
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
                sanitize_csv_cell(v.word),
                sanitize_csv_cell(v.part_of_speech or ""),
                sanitize_csv_cell(first_meaning.meaning_en if first_meaning else ""),
                sanitize_csv_cell(first_meaning.meaning_id if first_meaning else ""),
                sanitize_csv_cell(";".join(forms_map.get("V1", []))),
                sanitize_csv_cell(";".join(forms_map.get("V2", []))),
                sanitize_csv_cell(";".join(forms_map.get("V3", []))),
                sanitize_csv_cell(";".join(forms_map.get("V-ING", forms_map.get("V_ING", [])))),
                "true" if v.is_stative else "false",
                sanitize_csv_cell(first_colloc.phrase if first_colloc else ""),
                sanitize_csv_cell(first_colloc.meaning if first_colloc else ""),
                sanitize_csv_cell(first_ex.example_en if first_ex else ""),
                sanitize_csv_cell(first_ex.example_id if first_ex else ""),
                sanitize_csv_cell(
                    (first_ex.tense_pattern_name if first_ex and first_ex.tense_pattern_name else None)
                    or (first_tense.name if first_tense else "")
                ),
                sanitize_csv_cell(
                    (first_ex.source_title if first_ex and first_ex.source_title else None)
                    or (first_src.title if first_src else "")
                ),
                sanitize_csv_cell(first_src.source_type if first_src else ""),
                "",
                sanitize_csv_cell(v.status),
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="lexora_vocabularies.csv"'},
    )
