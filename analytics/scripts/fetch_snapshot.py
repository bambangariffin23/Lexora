"""Read-only snapshot exporter for a single Lexora user (excludes all auth/session secrets).

Usage:
    python analytics/scripts/fetch_snapshot.py --user-email user@example.com
"""

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.api.vocabularies import _serialize_vocabularies  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.models.srs import SrsProgress  # noqa: E402
from app.models.user import DailyGoal, User  # noqa: E402
from app.repositories.error_repository import list_user_error_logs  # noqa: E402
from app.repositories.grammar_repository import list_user_attempts  # noqa: E402
from app.repositories.srs_repository import list_user_review_logs  # noqa: E402
from app.repositories.vocabulary_repository import list_user_vocabularies  # noqa: E402


def export_user_snapshot(*, user_email: str | None = None, user_id: str | None = None, out_dir: Path) -> tuple[Path, Path]:
    if not user_email and not user_id:
        raise ValueError("Provide either user_email or user_id")

    with SessionLocal() as db:
        if user_email:
            user = db.execute(select(User).where(User.email == user_email.strip().lower())).scalar_one_or_none()
        else:
            user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()

        if user is None:
            raise ValueError("Target user not found")

        vocabs = _serialize_vocabularies(db, list_user_vocabularies(db, user.id))
        srs_rows = db.execute(select(SrsProgress).where(SrsProgress.user_id == user.id)).scalars().all()
        review_rows = list_user_review_logs(db, user.id, limit=10000)
        attempt_rows = list_user_attempts(db, user.id, limit=10000)
        error_rows = list_user_error_logs(db, user.id, limit=10000)
        daily_goals = db.execute(select(DailyGoal).where(DailyGoal.user_id == user.id)).scalars().all()

        # Intentionally exclude password_hash, session_token_hash, csrf_token, and email
        payload = {
            "exported_at_utc": datetime.now(timezone.utc).isoformat(),
            "user": {
                "id": str(user.id),
                "timezone": user.settings.timezone if user.settings else "UTC",
                "default_daily_new_word_goal": user.settings.default_daily_new_word_goal if user.settings else 10,
            },
            "daily_goals": [
                {"goal_date": g.goal_date.isoformat(), "new_word_goal": g.new_word_goal} for g in daily_goals
            ],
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

        out_dir.mkdir(parents=True, exist_ok=True)
        json_path = out_dir / f"lexora_snapshot_{user.id}.json"
        csv_path = out_dir / f"lexora_vocabularies_{user.id}.csv"
        json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["id", "word", "part_of_speech", "is_stative", "status", "created_at"])
            for v in vocabs:
                writer.writerow(
                    [str(v.id), v.word, v.part_of_speech or "", v.is_stative, v.status, v.created_at.isoformat()]
                )

        return json_path, csv_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Export single-user Lexora snapshot (read-only).")
    parser.add_argument("--user-email", help="Target user email")
    parser.add_argument("--user-id", help="Target user UUID")
    args = parser.parse_args()
    j_path, c_path = export_user_snapshot(
        user_email=args.user_email,
        user_id=args.user_id,
        out_dir=ROOT_DIR / "data" / "exports",
    )
    print(f"Exported JSON: {j_path}")
    print(f"Exported CSV:  {c_path}")
