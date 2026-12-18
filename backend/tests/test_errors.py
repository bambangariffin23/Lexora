import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.grammar import ErrorLog
from app.models.srs import ReviewLog, SrsProgress
from app.services.system_seeder import seed_system_references


def _register_user(client: TestClient, email: str) -> tuple[dict, str]:
    client.cookies.clear()
    res = client.post(
        "/auth/register",
        json={"email": email, "password": "Password123!", "timezone": "Asia/Jakarta"},
    )
    assert res.status_code == 201
    return dict(res.cookies), res.json()["csrf_token"]


def test_error_notebook_confirmation_cancel_dedup_validation_and_srs_isolation(
    client: TestClient, db_session: Session
) -> None:
    seed_system_references(db_session)
    _, csrf = _register_user(client, "erruser@example.com")

    # Prepare a vocabulary + SRS progress to verify Error Notebook NEVER mutates SRS
    vocab = client.post("/vocabularies", headers={"X-CSRF-Token": csrf}, json={"word": "write"}).json()
    srs_res = client.post(
        "/srs/reviews",
        headers={"X-CSRF-Token": csrf},
        json={"vocabulary_id": vocab["id"], "rating": "Good", "idempotency_key": "err-srs-1"},
    ).json()
    srs_before = srs_res["srs_progress"]

    # 1. System error categories are read-only (403 on POST/PATCH/DELETE)
    cats = client.get("/errors/categories").json()
    assert len(cats) == 6
    verb_form_cat = next(c for c in cats if c["name"] == "Verb Form")
    aux_cat = next(c for c in cats if c["name"] == "Auxiliary")

    assert (
        client.post(
            "/errors/categories",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Custom"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/errors/categories/{verb_form_cat['id']}",
            headers={"X-CSRF-Token": csrf},
            json={"name": "Hacked"},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/errors/categories/{verb_form_cat['id']}",
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 403
    )

    # 2. Grammar Engine wrong attempt does NOT auto-log to error_logs without user confirmation
    drills = client.get("/drills").json()
    past_drill = next(d for d in drills if d["title"] == "Simple Past & Present Perfect")
    drill_detail = client.get(f"/drills/{past_drill['id']}").json()
    item_wf = next(it for it in drill_detail["items"] if it["question_type"] == "word_form")

    attempt_res = client.post(
        f"/drills/items/{item_wf['id']}/attempt",
        headers={"X-CSRF-Token": csrf},
        json={"submitted_answer": "wrote"},
    )
    assert attempt_res.status_code == 201
    attempt_data = attempt_res.json()
    assert attempt_data["is_correct"] is False
    assert db_session.execute(select(func.count(ErrorLog.id))).scalar_one() == 0

    # 3. Cancel / skip flow (no POST /errors called) keeps error_logs empty
    assert client.get("/errors").json() == []

    # 4. Validation errors and rollback consistency on invalid input/category
    assert (
        client.post(
            "/errors",
            headers={"X-CSRF-Token": csrf},
            json={"error_category_id": verb_form_cat["id"], "incorrect_answer": "   "},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/errors",
            headers={"X-CSRF-Token": csrf},
            json={"error_category_id": str(uuid.uuid4()), "incorrect_answer": "wrote"},
        ).status_code
        == 400
    )
    assert db_session.execute(select(func.count(ErrorLog.id))).scalar_one() == 0

    # 5. Explicit confirmation creates error_log linked to drill_attempt_id
    created = client.post(
        "/errors",
        headers={"X-CSRF-Token": csrf},
        json={
            "error_category_id": verb_form_cat["id"],
            "drill_attempt_id": attempt_data["id"],
            "incorrect_answer": "wrote",
            "corrected_answer": "written",
            "notes": "Present perfect uses V3 (written), not V2 (wrote).",
        },
    )
    assert created.status_code == 201
    err_data = created.json()
    assert err_data["error_category_name"] == "Verb Form"
    assert err_data["drill_attempt_id"] == attempt_data["id"]
    assert err_data["drill_prompt"] == item_wf["prompt"]

    # 6. Duplicate error log for the exact same drill_attempt_id is prevented (409 Conflict)
    dup_err = client.post(
        "/errors",
        headers={"X-CSRF-Token": csrf},
        json={
            "error_category_id": verb_form_cat["id"],
            "drill_attempt_id": attempt_data["id"],
            "incorrect_answer": "wrote",
        },
    )
    assert dup_err.status_code == 409
    assert db_session.execute(select(func.count(ErrorLog.id))).scalar_one() == 1

    # 7. Manual error logs + filter & search + factual summary
    client.post(
        "/errors",
        headers={"X-CSRF-Token": csrf},
        json={
            "error_category_id": aux_cat["id"],
            "incorrect_answer": "She don't know",
            "corrected_answer": "She doesn't know",
        },
    )
    client.post(
        "/errors",
        headers={"X-CSRF-Token": csrf},
        json={
            "error_category_id": aux_cat["id"],
            "incorrect_answer": "She don't know",
            "corrected_answer": "She doesn't know",
        },
    )

    by_cat = client.get("/errors", params={"error_category_id": aux_cat["id"]}).json()
    assert len(by_cat) == 2

    by_q = client.get("/errors", params={"q": "wrote"}).json()
    assert len(by_q) == 1 and by_q[0]["id"] == err_data["id"]

    summary = client.get("/errors/summary").json()
    assert summary["total_errors"] == 3
    assert summary["frequent_mistakes"][0]["incorrect_answer"] == "She don't know"
    assert summary["frequent_mistakes"][0]["occurrences"] == 2

    # 8. Edit & Detail view
    upd = client.patch(
        f"/errors/{err_data['id']}",
        headers={"X-CSRF-Token": csrf},
        json={"notes": "Updated note"},
    )
    assert upd.status_code == 200
    assert upd.json()["notes"] == "Updated note"

    # 9. Verify SRS progress and review_logs were NEVER mutated
    srs_row = db_session.execute(select(SrsProgress).where(SrsProgress.vocabulary_id == vocab["id"])).scalar_one()
    assert srs_row.repetition == srs_before["repetition"]
    assert srs_row.interval_days == srs_before["interval_days"]
    assert srs_row.easiness_factor == srs_before["easiness_factor"]
    assert db_session.execute(select(func.count(ReviewLog.id))).scalar_one() == 1


def test_error_notebook_multi_user_isolation(client: TestClient, db_session: Session) -> None:
    seed_system_references(db_session)
    _, csrf_a = _register_user(client, "erra@example.com")

    cats = client.get("/errors/categories").json()
    cat_id = cats[0]["id"]

    drills = client.get("/drills").json()
    item_id = client.get(f"/drills/{drills[0]['id']}").json()["items"][0]["id"]
    attempt_a = client.post(
        f"/drills/items/{item_id}/attempt",
        headers={"X-CSRF-Token": csrf_a},
        json={"submitted_answer": "wrong"},
    ).json()

    err_a = client.post(
        "/errors",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "error_category_id": cat_id,
            "drill_attempt_id": attempt_a["id"],
            "incorrect_answer": "wrong",
        },
    ).json()

    # Switch to User B
    _, csrf_b = _register_user(client, "errb@example.com")
    assert client.get("/errors").json() == []
    assert client.get("/errors/summary").json()["total_errors"] == 0
    assert client.get(f"/errors/{err_a['id']}").status_code == 404
    assert (
        client.patch(
            f"/errors/{err_a['id']}",
            headers={"X-CSRF-Token": csrf_b},
            json={"notes": "hack"},
        ).status_code
        == 404
    )
    assert client.delete(f"/errors/{err_a['id']}", headers={"X-CSRF-Token": csrf_b}).status_code == 404

    # User B cannot link User A's drill_attempt_id
    assert (
        client.post(
            "/errors",
            headers={"X-CSRF-Token": csrf_b},
            json={
                "error_category_id": cat_id,
                "drill_attempt_id": attempt_a["id"],
                "incorrect_answer": "wrong",
            },
        ).status_code
        == 404
    )
    assert client.get("/js/errors.js").status_code == 200
