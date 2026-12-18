from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.srs import ReviewLog, SrsProgress
from app.services.srs_engine import Sm2State, calculate_sm2, round_half_up_interval


def _register_user(
    client: TestClient, email: str, *, tz: str = "Asia/Jakarta", goal: int = 10
) -> tuple[dict, str]:
    client.cookies.clear()
    res = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "timezone": tz,
            "default_daily_new_word_goal": goal,
        },
    )
    assert res.status_code == 201
    return dict(res.cookies), res.json()["csrf_token"]


def test_sm2_pure_engine_all_ratings_and_rounding() -> None:
    reviewed_at = datetime(2026, 12, 18, 15, 0, tzinfo=timezone.utc)  # 22:00 Asia/Jakarta (Dec 18)

    # 1. First review: Again -> repetition=0, interval=1, EF=1.7, next_review = Dec 19 00:00 WIB (Dec 18 17:00 UTC)
    r_again = calculate_sm2(
        rating="Again",
        current_state=None,
        reviewed_at=reviewed_at,
        user_timezone="Asia/Jakarta",
    )
    assert r_again.quality == 0
    assert r_again.ef_before == 2.5
    assert r_again.ef_after == 1.7
    assert r_again.repetition_after == 0
    assert r_again.interval_after == 1
    assert r_again.next_review_at == datetime(2026, 12, 18, 17, 0, tzinfo=timezone.utc)

    # 2. First review: Hard -> quality=3, repetition=1, interval=1, EF=2.36
    r_hard = calculate_sm2(
        rating="Hard",
        current_state=None,
        reviewed_at=reviewed_at,
        user_timezone="Asia/Jakarta",
    )
    assert r_hard.quality == 3
    assert r_hard.repetition_after == 1
    assert r_hard.interval_after == 1
    assert r_hard.ef_after == 2.36

    # 3. Second success: Good -> repetition=2, interval=6, EF=2.5
    r_good_2 = calculate_sm2(
        rating="Good",
        current_state=Sm2State(repetition=1, easiness_factor=2.5, interval_days=1),
        reviewed_at=reviewed_at,
        user_timezone="UTC",
    )
    assert r_good_2.repetition_after == 2
    assert r_good_2.interval_after == 6
    assert r_good_2.ef_after == 2.5
    assert r_good_2.next_review_at == datetime(2026, 12, 24, 0, 0, tzinfo=timezone.utc)

    # 4. Third success: Easy -> repetition=3, EF=2.6, interval = round_half_up(6 * 2.6 = 15.6) = 16
    r_easy_3 = calculate_sm2(
        rating="Easy",
        current_state=Sm2State(repetition=2, easiness_factor=2.5, interval_days=6),
        reviewed_at=reviewed_at,
        user_timezone="UTC",
    )
    assert r_easy_3.repetition_after == 3
    assert r_easy_3.ef_after == 2.6
    assert r_easy_3.interval_after == 16

    # 5. EF minimum clamp >= 1.30
    r_clamp = calculate_sm2(
        rating="Again",
        current_state=Sm2State(repetition=3, easiness_factor=1.35, interval_days=10),
        reviewed_at=reviewed_at,
        user_timezone="UTC",
    )
    assert r_clamp.ef_after == 1.30
    assert r_clamp.repetition_after == 0
    assert r_clamp.interval_after == 1

    # 6. Round half up verification (.5 rounds up)
    assert round_half_up_interval(Decimal("2.5")) == 3
    assert round_half_up_interval(Decimal("2.49")) == 2
    assert round_half_up_interval(Decimal("0.4")) == 1


def test_srs_queue_idempotent_reviews_flexible_goal_and_archive(client: TestClient, db_session: Session) -> None:
    _, csrf = _register_user(client, "srsuser@example.com", tz="Asia/Jakarta", goal=1)

    # Add 3 words: none should create srs_progress yet
    v1 = client.post("/vocabularies", headers={"X-CSRF-Token": csrf}, json={"word": "alpha"}).json()
    v2 = client.post("/vocabularies", headers={"X-CSRF-Token": csrf}, json={"word": "beta"}).json()
    v3 = client.post("/vocabularies", headers={"X-CSRF-Token": csrf}, json={"word": "gamma"}).json()
    assert db_session.execute(select(func.count(SrsProgress.id))).scalar_one() == 0

    # Daily goal = 1 -> queue has 0 due + 1 new
    q1 = client.get("/srs/queue").json()
    assert q1["due_count"] == 0
    assert q1["new_available_count"] == 1
    assert q1["learned_today_count"] == 0
    assert q1["items"][0]["vocabulary"]["id"] == v1["id"]

    # First review with 'Again' creates srs_progress AND counts as 1 new word learned today
    rev1 = client.post(
        "/srs/reviews",
        headers={"X-CSRF-Token": csrf},
        json={
            "vocabulary_id": v1["id"],
            "rating": "Again",
            "response_time_ms": 1450,
            "idempotency_key": "idem-v1-first",
        },
    )
    assert rev1.status_code == 200
    rev1_data = rev1.json()
    assert rev1_data["idempotent_replay"] is False
    assert rev1_data["srs_progress"]["repetition"] == 0
    assert rev1_data["srs_progress"]["interval_days"] == 1
    assert rev1_data["srs_progress"]["easiness_factor"] == 1.7
    assert rev1_data["review_log"]["repetition_before"] == 0
    assert rev1_data["review_log"]["repetition_after"] == 0

    # Idempotency check: re-sending exact same idempotency_key returns replay and creates NO duplicate log
    rev1_dup = client.post(
        "/srs/reviews",
        headers={"X-CSRF-Token": csrf},
        json={
            "vocabulary_id": v1["id"],
            "rating": "Again",
            "response_time_ms": 1450,
            "idempotency_key": "idem-v1-first",
        },
    )
    assert rev1_dup.status_code == 200
    assert rev1_dup.json()["idempotent_replay"] is True
    assert rev1_dup.json()["review_log"]["id"] == rev1_data["review_log"]["id"]
    assert db_session.execute(select(func.count(ReviewLog.id))).scalar_one() == 1

    # Quota of 1 is now reached -> queue is empty even though v2 and v3 exist
    q2 = client.get("/srs/queue").json()
    assert q2["learned_today_count"] == 1
    assert q2["remaining_new_quota"] == 0
    assert q2["new_available_count"] == 0

    # Simulate v1 becoming overdue in the past AND reduce today's daily goal to 0
    prog_v1 = db_session.execute(select(SrsProgress).where(SrsProgress.vocabulary_id == v1["id"])).scalar_one()
    prog_v1.next_review_at = datetime.now(timezone.utc) - timedelta(hours=2)
    db_session.add(prog_v1)
    db_session.commit()

    goal_zero = client.put("/goals/today", headers={"X-CSRF-Token": csrf}, json={"new_word_goal": 0})
    assert goal_zero.status_code == 200
    assert goal_zero.json()["new_word_goal"] == 0

    # Lowering target to 0 MUST NOT remove due review v1!
    q3 = client.get("/srs/queue").json()
    assert q3["due_count"] == 1
    assert q3["items"][0]["card_type"] == "due"
    assert q3["items"][0]["vocabulary"]["id"] == v1["id"]

    # Increase goal to 2 -> allows 1 more new word (v2), while due review v1 comes FIRST
    client.put("/goals/today", headers={"X-CSRF-Token": csrf}, json={"new_word_goal": 2})
    q4 = client.get("/srs/queue").json()
    assert [item["card_type"] for item in q4["items"]] == ["due", "new"]
    assert q4["items"][0]["vocabulary"]["id"] == v1["id"]
    assert q4["items"][1]["vocabulary"]["id"] == v2["id"]

    # Archive v1: excluded from queue and cannot be reviewed, but review_logs remain intact
    assert client.post(f"/vocabularies/{v1['id']}/archive", headers={"X-CSRF-Token": csrf}).status_code == 200
    q5 = client.get("/srs/queue").json()
    assert all(item["vocabulary"]["id"] != v1["id"] for item in q5["items"])
    assert (
        client.post(
            "/srs/reviews",
            headers={"X-CSRF-Token": csrf},
            json={"vocabulary_id": v1["id"], "rating": "Good", "idempotency_key": "idem-archived"},
        ).status_code
        == 400
    )
    assert len(client.get("/srs/history").json()) == 1

    # Archive v3 -> excluded from new queue too
    client.post(f"/vocabularies/{v3['id']}/archive", headers={"X-CSRF-Token": csrf})
    q6 = client.get("/srs/queue").json()
    assert [item["vocabulary"]["id"] for item in q6["items"]] == [v2["id"]]


def test_srs_multi_user_isolation(client: TestClient) -> None:
    _, csrf_a = _register_user(client, "srsa@example.com")
    vocab_a = client.post("/vocabularies", headers={"X-CSRF-Token": csrf_a}, json={"word": "secret"}).json()
    client.post(
        "/srs/reviews",
        headers={"X-CSRF-Token": csrf_a},
        json={"vocabulary_id": vocab_a["id"], "rating": "Good", "idempotency_key": "a-1"},
    )

    _, csrf_b = _register_user(client, "srsb@example.com")
    assert client.get("/srs/queue").json()["items"] == []
    assert client.get("/srs/history").json() == []
    assert (
        client.post(
            "/srs/reviews",
            headers={"X-CSRF-Token": csrf_b},
            json={"vocabulary_id": vocab_a["id"], "rating": "Good", "idempotency_key": "b-1"},
        ).status_code
        == 404
    )
