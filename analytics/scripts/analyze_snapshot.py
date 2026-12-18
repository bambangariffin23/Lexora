"""Analyze an exported Lexora JSON snapshot and generate a factual Markdown summary report.

Usage:
    python analytics/scripts/analyze_snapshot.py data/exports/lexora_export.json
"""

from collections import Counter
import json
from pathlib import Path
import sys


def analyze_snapshot(snapshot_path: Path, report_dir: Path) -> Path:
    data = json.loads(snapshot_path.read_text(encoding="utf-8"))
    vocabs = data.get("vocabularies", [])
    srs_progress = data.get("srs_progress", [])
    review_logs = data.get("review_logs", [])
    drill_attempts = data.get("drill_attempts", [])
    error_logs = data.get("error_logs", [])

    rating_counts = Counter(log["rating"] for log in review_logs)
    total_reviews = len(review_logs)
    passed_reviews = sum(1 for log in review_logs if log.get("quality", 0) >= 3)
    pass_rate = round((passed_reviews / total_reviews) * 100, 1) if total_reviews else None

    avg_ef = (
        round(sum(s["easiness_factor"] for s in srs_progress) / len(srs_progress), 2)
        if srs_progress
        else None
    )

    graded_attempts = [a for a in drill_attempts if a.get("is_correct") is not None]
    correct_attempts = sum(1 for a in graded_attempts if a["is_correct"] is True)
    grammar_acc = round((correct_attempts / len(graded_attempts)) * 100, 1) if graded_attempts else None
    error_categories = Counter(e["category"] for e in error_logs)

    report_lines = [
        "# Lexora Factual Analytics Snapshot Report",
        "",
        f"- Exported at (UTC): `{data.get('exported_at_utc', '-')}`",
        f"- User timezone: `{data.get('user', {}).get('timezone', 'UTC')}`",
        "",
        "## 1. Vocabulary & SRS Domain",
        f"- Total vocabularies: **{len(vocabs)}**",
        f"- Learned vocabularies (with SRS progress): **{len(srs_progress)}**",
        f"- Total SRS reviews: **{total_reviews}**",
        f"- Factual review pass rate (`quality >= 3`): **{pass_rate if pass_rate is not None else 'N/A'}%**",
        f"- Average Easiness Factor: **{avg_ef if avg_ef is not None else 'N/A'}**",
        f"- Rating distribution: `{dict(rating_counts)}`",
        "",
        "## 2. Grammar & Error Notebook Domain (Separate)",
        f"- Total grammar attempts: **{len(drill_attempts)}** (graded: {len(graded_attempts)})",
        f"- Grammar accuracy: **{grammar_acc if grammar_acc is not None else 'N/A'}%**",
        f"- Total Error Notebook records: **{len(error_logs)}**",
        f"- Errors by category: `{dict(error_categories)}`",
        "",
        "## 3. Metric Limitations",
        "- Review pass rate (`quality >= 3`) reflects factual review session outcomes, not a validated long-term forgetting curve.",
        "- Final mathematical definitions for `leech` thresholds and retention estimation are deferred to Tahap 8 approval.",
    ]

    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / "snapshot_summary.md"
    report_path.write_text("\n".join(report_lines), encoding="utf-8")
    return report_path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python analytics/scripts/analyze_snapshot.py <path-to-lexora_export.json>")
        sys.exit(1)
    src = Path(sys.argv[1])
    out = analyze_snapshot(src, Path(__file__).resolve().parents[1] / "reports")
    print(f"Report written to {out}")
