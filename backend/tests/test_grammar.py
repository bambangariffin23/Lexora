from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.grammar import DrillAttempt
from app.models.srs import ReviewLog, SrsProgress
from app.services.grammar_engine import evaluate_drill_answer, normalize_grammar_answer
from app.services.system_seeder import seed_system_references


def _register_user(client: TestClient, email: str) -> tuple[dict, str]:
    client.cookies.clear()
    res = client.post(
        "/auth/register",
        json={"email": email, "password": "Password123!", "timezone": "Asia/Jakarta"},
    )
    assert res.status_code == 201
    return dict(res.cookies), res.json()["csrf_token"]


def test_grammar_engine_normalization_multiple_answers_and_ambiguity() -> None:
    assert normalize_grammar_answer("   Do   NOT  ") == "do not"
    assert normalize_grammar_answer("She  went  home .") == "she went home."

    # Correct with normalization + multiple accepted answers
    res_ok = evaluate_drill_answer(
        question_type="cloze",
        submitted_answer="  LEARNT  ",
        accepted_answers=["learned", "learnt"],
        explanation="Kedua bentuk V2 diterima.",
        ambiguity_flag=False,
    )
    assert res_ok.is_correct is True
    assert "Kedua bentuk V2 diterima." in res_ok.feedback

    # Incorrect answer receives explanation and accepted answers
    res_bad = evaluate_drill_answer(
        question_type="slot_fill",
        submitted_answer="are knowing",
        accepted_answers=["knows"],
        explanation="Stative verb tidak menggunakan continuous.",
        ambiguity_flag=False,
    )
    assert res_bad.is_correct is False
    assert "knows" in res_bad.feedback
    assert "Stative verb" in res_bad.feedback

    # Ambiguous item still accepts valid interpretations and includes ambiguity notice
    res_ambig = evaluate_drill_answer(
        question_type="cloze",
        submitted_answer="  Have   Been Living ",
        accepted_answers=["have lived", "have been living"],
        explanation="Keduanya benar dengan 'since'.",
        ambiguity_flag=True,
    )
    assert res_ambig.is_correct is True
    assert "lebih dari satu interpretasi" in res_ambig.feedback


def test_grammar_materials_drills_attempts_and_srs_isolation(client: TestClient, db_session: Session) -> None:
    seed_system_references(db_session)
    cookies_a, csrf_a = _register_user(client, "grama@example.com")

    # 1. Grammar materials linked to user's vocabulary and examples
    materials = client.get("/grammar/materials").json()
    simple_past = next(m for m in materials if m["name"] == "Simple Past")
    assert "(+) S + V2" in simple_past["pattern"]
    assert len(simple_past["reference_examples"]["positive"]) >= 1

    vocab_res = client.post(
        "/vocabularies",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "word": "go",
            "part_of_speech": "verb",
            "tense_pattern_ids": [simple_past["id"]],
            "examples": [
                {
                    "example_en": "I went to the market yesterday.",
                    "example_id": "Saya pergi ke pasar kemarin.",
                    "tense_pattern_id": simple_past["id"],
                }
            ],
        },
    )
    assert vocab_res.status_code == 201
    vocab_id = vocab_res.json()["id"]

    # Create initial SRS state for vocab_id so we can verify grammar errors DO NOT touch SRS!
    srs_res = client.post(
        "/srs/reviews",
        headers={"X-CSRF-Token": csrf_a},
        json={"vocabulary_id": vocab_id, "rating": "Good", "idempotency_key": "srs-before-grammar"},
    )
    assert srs_res.status_code == 200
    srs_before = srs_res.json()["srs_progress"]

    # Material detail shows User A's linked vocabulary and example
    mat_detail = client.get(f"/grammar/materials/{simple_past['id']}").json()
    assert mat_detail["linked_vocabularies_count"] == 1
    assert mat_detail["linked_examples_count"] == 1
    assert mat_detail["vocabularies"][0]["word"] == "go"

    # 2. System drills are accessible and read-only (403 on modify/delete)
    drills = client.get("/drills").json()
    assert len(drills) == 3
    past_drill = next(d for d in drills if d["title"] == "Simple Past & Present Perfect")
    assert past_drill["is_system"] is True

    assert (
        client.delete(f"/drills/{past_drill['id']}", headers={"X-CSRF-Token": csrf_a}).status_code == 403
    )
    assert (
        client.post(
            f"/drills/{past_drill['id']}/items",
            headers={"X-CSRF-Token": csrf_a},
            json={"prompt": "x", "question_type": "cloze", "accepted_answers": ["y"]},
        ).status_code
        == 403
    )

    drill_detail = client.get(f"/drills/{past_drill['id']}").json()
    item_word_form = next(it for it in drill_detail["items"] if it["question_type"] == "word_form")
    item_variant = next(it for it in drill_detail["items"] if "last week" in it["prompt"])
    item_ambig = next(it for it in drill_detail["items"] if it["ambiguity_flag"])

    # 3. Submit wrong answer, normalized variant answer, and ambiguous answer
    att_wrong = client.post(
        f"/drills/items/{item_word_form['id']}/attempt",
        headers={"X-CSRF-Token": csrf_a},
        json={"submitted_answer": "wrote"},
    )
    assert att_wrong.status_code == 201
    assert att_wrong.json()["is_correct"] is False
    assert "written" in att_wrong.json()["accepted_answers"]
    assert att_wrong.json()["explanation"]

    att_variant = client.post(
        f"/drills/items/{item_variant['id']}/attempt",
        headers={"X-CSRF-Token": csrf_a},
        json={"submitted_answer": "  LEARNT  "},
    )
    assert att_variant.status_code == 201
    assert att_variant.json()["is_correct"] is True

    att_ambig = client.post(
        f"/drills/items/{item_ambig['id']}/attempt",
        headers={"X-CSRF-Token": csrf_a},
        json={"submitted_answer": "have lived"},
    )
    assert att_ambig.status_code == 201
    assert att_ambig.json()["is_correct"] is True
    assert att_ambig.json()["ambiguity_flag"] is True
    assert "lebih dari satu interpretasi" in att_ambig.json()["feedback"]

    # 4. Self-assess drill item: submit -> pending -> self-grade
    self_drill = next(d for d in drills if "Penilaian Mandiri" in d["title"])
    self_item = client.get(f"/drills/{self_drill['id']}").json()["items"][0]
    att_self = client.post(
        f"/drills/items/{self_item['id']}/attempt",
        headers={"X-CSRF-Token": csrf_a},
        json={"submitted_answer": "She has already finished the report."},
    )
    assert att_self.status_code == 201
    assert att_self.json()["is_correct"] is None

    graded_self = client.post(
        f"/drills/attempts/{att_self.json()['id']}/self-grade",
        headers={"X-CSRF-Token": csrf_a},
        json={"is_correct": True},
    )
    assert graded_self.status_code == 200
    assert graded_self.json()["is_correct"] is True

    # 5. Verify SRS progress & review_logs were NEVER mutated by grammar attempts
    srs_row = db_session.execute(select(SrsProgress).where(SrsProgress.vocabulary_id == vocab_id)).scalar_one()
    assert srs_row.repetition == srs_before["repetition"]
    assert srs_row.interval_days == srs_before["interval_days"]
    assert srs_row.easiness_factor == srs_before["easiness_factor"]
    assert db_session.execute(select(func.count(ReviewLog.id))).scalar_one() == 1
    assert db_session.execute(select(func.count(DrillAttempt.id))).scalar_one() == 4

    # 6. Verify grammar stats & history for User A
    stats_a = client.get("/drills/stats").json()
    assert stats_a["total_attempts"] == 4
    assert stats_a["correct_attempts"] == 3
    assert stats_a["incorrect_attempts"] == 1
    assert stats_a["pending_self_grade"] == 0
    assert stats_a["accuracy_percent"] == 75.0
    assert len(client.get("/drills/attempts/history").json()) == 4

    # 7. Create custom drill as User A and verify User B isolation
    custom_drill = client.post(
        "/drills",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "title": "Private Drill A",
            "items": [
                {
                    "prompt": "He ___ (be) here yesterday.",
                    "question_type": "cloze",
                    "accepted_answers": ["was"],
                }
            ],
        },
    )
    assert custom_drill.status_code == 201
    custom_drill_id = custom_drill.json()["id"]
    custom_item_id = custom_drill.json()["items"][0]["id"]

    # Switch to User B
    _, csrf_b = _register_user(client, "gramb@example.com")
    assert client.get("/drills/attempts/history").json() == []
    assert client.get("/drills/stats").json()["total_attempts"] == 0
    assert client.get(f"/grammar/materials/{simple_past['id']}").json()["linked_vocabularies_count"] == 0

    # User B cannot see, delete, or attempt User A's private drill
    assert all(d["id"] != custom_drill_id for d in client.get("/drills").json())
    assert client.get(f"/drills/{custom_drill_id}").status_code == 404
    assert client.delete(f"/drills/{custom_drill_id}", headers={"X-CSRF-Token": csrf_b}).status_code == 404
    assert (
        client.post(
            f"/drills/items/{custom_item_id}/attempt",
            headers={"X-CSRF-Token": csrf_b},
            json={"submitted_answer": "was"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/drills/attempts/{att_self.json()['id']}/self-grade",
            headers={"X-CSRF-Token": csrf_b},
            json={"is_correct": False},
        ).status_code
        == 404
    )

    # Restore User A and verify frontend grammar.js is served
    client.cookies.clear()
    client.cookies.update(cookies_a)
    assert client.get("/js/grammar.js").status_code == 200
