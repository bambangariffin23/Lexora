import csv
import io
from pathlib import Path
import json

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services.system_seeder import seed_system_references


def _register_user(client: TestClient, email: str) -> tuple[dict, str]:
    client.cookies.clear()
    res = client.post(
        "/auth/register",
        json={"email": email, "password": "Password123!", "timezone": "Asia/Jakarta"},
    )
    assert res.status_code == 201
    return dict(res.cookies), res.json()["csrf_token"]


def test_analytics_summary_export_and_multi_user_isolation(client: TestClient, db_session: Session) -> None:
    seed_system_references(db_session)
    _, csrf_a = _register_user(client, "analyticsa@example.com")

    # Add 2 vocabularies, review 1 with Again then Good, leave 1 unlearned
    v1 = client.post(
        "/vocabularies",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "word": "go",
            "part_of_speech": "verb",
            "new_meanings": [{"meaning_id": "pergi", "meaning_en": "to move"}],
            "forms": [{"form_type": "V2", "form_value": "went"}],
        },
    ).json()
    client.post(
        "/vocabularies",
        headers={"X-CSRF-Token": csrf_a},
        json={"word": "know", "part_of_speech": "verb", "is_stative": True},
    )

    client.post(
        "/srs/reviews",
        headers={"X-CSRF-Token": csrf_a},
        json={"vocabulary_id": v1["id"], "rating": "Again", "idempotency_key": "ana-1"},
    )
    client.post(
        "/srs/reviews",
        headers={"X-CSRF-Token": csrf_a},
        json={"vocabulary_id": v1["id"], "rating": "Good", "idempotency_key": "ana-2"},
    )

    # Do 1 wrong grammar attempt and confirm 1 error log
    drills = client.get("/drills").json()
    item_id = client.get(f"/drills/{drills[0]['id']}").json()["items"][0]["id"]
    att = client.post(
        f"/drills/items/{item_id}/attempt",
        headers={"X-CSRF-Token": csrf_a},
        json={"submitted_answer": "is knowing"},
    ).json()
    cats = client.get("/errors/categories").json()
    client.post(
        "/errors",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "error_category_id": cats[0]["id"],
            "drill_attempt_id": att["id"],
            "incorrect_answer": "is knowing",
            "corrected_answer": "knows",
        },
    )

    # 1. Verify /analytics/summary factual metrics
    summary = client.get("/analytics/summary").json()
    assert summary["total_vocabularies"] == 2
    assert summary["active_vocabularies"] == 2
    assert summary["learned_vocabularies"] == 1
    assert summary["unlearned_vocabularies"] == 1
    assert summary["total_reviews"] == 2
    assert summary["review_pass_rate_percent"] == 50.0  # 1 Again (0) + 1 Good (4)
    assert len(summary["daily_review_activity"]) == 14
    assert summary["again_heavy_vocabularies"][0]["word"] == "go"
    assert summary["again_heavy_vocabularies"][0]["again_count"] == 1
    assert summary["grammar_total_attempts"] == 1
    assert summary["grammar_accuracy_percent"] == 0.0
    assert summary["error_total_count"] == 1

    # 2. Verify JSON export
    exp_json = client.get("/analytics/export.json")
    assert exp_json.status_code == 200
    snap = exp_json.json()
    assert len(snap["vocabularies"]) == 2
    assert len(snap["review_logs"]) == 2
    assert len(snap["drill_attempts"]) == 1
    assert len(snap["error_logs"]) == 1

    # 3. Verify CSV export (no 'level' column)
    exp_csv = client.get("/analytics/export.csv")
    assert exp_csv.status_code == 200
    rows = list(csv.reader(io.StringIO(exp_csv.text)))
    assert "level" not in rows[0]
    assert "word" in rows[0]
    assert len(rows) == 3  # header + 2 vocabularies

    # 4. Verify analytics/scripts/analyze_snapshot.py works on exported JSON
    import sys
    import tempfile

    repo_root = str(Path(__file__).resolve().parents[2])
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    from analytics.scripts.analyze_snapshot import analyze_snapshot  # type: ignore[import-not-found]

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        snap_file = tmp / "lexora_export.json"
        snap_file.write_text(json.dumps(snap), encoding="utf-8")
        report_file = analyze_snapshot(snap_file, tmp / "reports")
        report_text = report_file.read_text(encoding="utf-8")
        assert "Factual review pass rate" in report_text
        assert "50.0%" in report_text

    # 5. Multi-user isolation: User B gets empty analytics & exports
    _register_user(client, "analyticsb@example.com")
    summary_b = client.get("/analytics/summary").json()
    assert summary_b["total_vocabularies"] == 0
    assert summary_b["total_reviews"] == 0
    assert summary_b["error_total_count"] == 0
    assert client.get("/analytics/export.json").json()["vocabularies"] == []
    assert client.get("/js/analytics.js").status_code == 200
