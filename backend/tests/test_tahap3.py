from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.grammar import ErrorCategory
from app.models.srs import SrsProgress
from app.models.vocabulary import Meaning, TensePattern
from app.services.system_seeder import seed_system_references


def _register_user(client: TestClient, email: str, password: str = "Password123!") -> tuple[dict, str]:
    client.cookies.clear()
    res = client.post(
        "/auth/register",
        json={"email": email, "password": password, "timezone": "Asia/Jakarta"},
    )
    assert res.status_code == 201
    return dict(res.cookies), res.json()["csrf_token"]


def test_system_seeder_idempotent_and_readonly_meanings(client: TestClient, db_session: Session) -> None:
    first = seed_system_references(db_session)
    assert first["tense_patterns"] == 9
    assert first["error_categories"] == 6
    assert first["meanings"] == 3
    assert first["drills"] == 3
    assert first["drill_items"] == 7

    second = seed_system_references(db_session)
    assert second == {
        "tense_patterns": 0,
        "error_categories": 0,
        "meanings": 0,
        "drills": 0,
        "drill_items": 0,
    }

    assert db_session.execute(select(func.count(TensePattern.id))).scalar_one() == 9
    assert db_session.execute(select(func.count(ErrorCategory.id))).scalar_one() == 6
    assert db_session.execute(select(func.count(Meaning.id)).where(Meaning.user_id.is_(None))).scalar_one() == 3

    _, csrf = _register_user(client, "reader@example.com")

    # References endpoints work for authenticated user
    assert client.get("/references/parts-of-speech").status_code == 200
    tenses = client.get("/references/tense-patterns").json()
    assert len(tenses) == 9
    assert len(client.get("/references/error-categories").json()) == 6

    # System meanings are readable, but cannot be modified or deleted by regular user
    meanings = client.get("/meanings").json()
    sys_meaning = next(m for m in meanings if m["is_system"])
    assert (
        client.patch(
            f"/meanings/{sys_meaning['id']}",
            headers={"X-CSRF-Token": csrf},
            json={"meaning_id": "diubah"},
        ).status_code
        == 403
    )
    assert client.delete(f"/meanings/{sys_meaning['id']}", headers={"X-CSRF-Token": csrf}).status_code == 403

    # User can create, edit, and delete private meaning
    own = client.post(
        "/meanings",
        headers={"X-CSRF-Token": csrf},
        json={"meaning_id": "mempelajari", "meaning_en": "to acquire knowledge"},
    )
    assert own.status_code == 201
    own_id = own.json()["id"]
    assert own.json()["is_system"] is False

    upd = client.patch(
        f"/meanings/{own_id}",
        headers={"X-CSRF-Token": csrf},
        json={"meaning_id": "belajar", "meaning_en": "to gain knowledge"},
    )
    assert upd.status_code == 200
    assert upd.json()["meaning_id"] == "belajar"
    assert client.delete(f"/meanings/{own_id}", headers={"X-CSRF-Token": csrf}).status_code == 204


def test_source_hub_tags_and_vocabulary_contextual_crud(client: TestClient, db_session: Session) -> None:
    seed_system_references(db_session)
    _, csrf = _register_user(client, "learner@example.com")

    # 1. Create tags
    t1 = client.post("/tags", headers={"X-CSRF-Token": csrf}, json={"name": "grammar"}).json()
    t2 = client.post("/tags", headers={"X-CSRF-Token": csrf}, json={"name": "daily"}).json()
    assert client.post("/tags", headers={"X-CSRF-Token": csrf}, json={"name": "Grammar"}).status_code == 409

    # 2. Create source with tags, description, notes
    src_res = client.post(
        "/sources",
        headers={"X-CSRF-Token": csrf},
        json={
            "title": "BBC Learning English",
            "source_type": "article",
            "url": "https://example.org/bbc",
            "description": "Artikel belajar tenses sehari-hari",
            "notes": "Fokus ke irregular verbs",
            "tag_ids": [t1["id"]],
        },
    )
    assert src_res.status_code == 201
    src = src_res.json()
    assert src["description"] == "Artikel belajar tenses sehari-hari"
    assert [t["name"] for t in src["tags"]] == ["grammar"]

    # 3. Fetch system meaning & tense pattern
    meanings = client.get("/meanings").json()
    sys_meaning = meanings[0]
    tenses = client.get("/references/tense-patterns").json()
    simple_past = next(tp for tp in tenses if tp["name"] == "Simple Past")

    # 4. Create vocabulary with system meaning + private meaning, variant forms (learned/learnt), collocations, examples, M:N sources, tags, tenses
    vocab_res = client.post(
        "/vocabularies",
        headers={"X-CSRF-Token": csrf},
        json={
            "word": "learn",
            "part_of_speech": "Verb",
            "is_stative": False,
            "meaning_ids": [sys_meaning["id"]],
            "new_meanings": [{"meaning_id": "belajar", "meaning_en": "to acquire skill"}],
            "forms": [
                {"form_type": "V1", "form_value": "learn"},
                {"form_type": "V2", "form_value": "learned"},
                {"form_type": "V2", "form_value": "learnt"},
                {"form_type": "V3", "form_value": "learned"},
                {"form_type": "V-ing", "form_value": "learning"},
            ],
            "collocations": [{"phrase": "learn by heart", "meaning": "menghafal"}],
            "examples": [
                {
                    "example_en": "She learned English quickly.",
                    "example_id": "Dia belajar bahasa Inggris dengan cepat.",
                    "source_id": src["id"],
                    "tense_pattern_id": simple_past["id"],
                }
            ],
            "source_ids": [src["id"]],
            "tag_ids": [t2["id"]],
            "tense_pattern_ids": [simple_past["id"]],
        },
    )
    assert vocab_res.status_code == 201
    vocab = vocab_res.json()
    assert vocab["word"] == "learn"
    assert vocab["part_of_speech"] == "verb"
    assert len(vocab["forms"]) == 5
    assert [f["form_value"] for f in vocab["forms"] if f["form_type"] == "V2"] == ["learned", "learnt"]
    assert vocab["examples"][0]["source_title"] == "BBC Learning English"
    assert vocab["examples"][0]["tense_pattern_name"] == "Simple Past"
    assert len(vocab["sources"]) == 1
    assert len(vocab["tags"]) == 1

    # Adding vocabulary does NOT create srs_progress
    assert db_session.execute(select(func.count(SrsProgress.id))).scalar_one() == 0

    # 5. Duplicate rule: (user_id, lower(word), normalized_part_of_speech)
    dup_res = client.post(
        "/vocabularies",
        headers={"X-CSRF-Token": csrf},
        json={"word": " LEARN ", "part_of_speech": "verb"},
    )
    assert dup_res.status_code == 409

    # Same word with empty part_of_speech IS allowed and distinct from 'verb', and second empty POS duplicates first
    empty_pos = client.post("/vocabularies", headers={"X-CSRF-Token": csrf}, json={"word": "learn"})
    assert empty_pos.status_code == 201
    assert empty_pos.json()["part_of_speech"] is None

    dup_empty_pos = client.post(
        "/vocabularies",
        headers={"X-CSRF-Token": csrf},
        json={"word": "learn", "part_of_speech": "   "},
    )
    assert dup_empty_pos.status_code == 409

    # 6. Search and filters
    by_q = client.get("/vocabularies", params={"q": "heart"}).json()
    assert len(by_q) == 1 and by_q[0]["id"] == vocab["id"]
    by_source = client.get("/vocabularies", params={"source_id": src["id"]}).json()
    assert len(by_source) == 1 and by_source[0]["id"] == vocab["id"]
    by_tag = client.get("/vocabularies", params={"tag_id": t2["id"]}).json()
    assert len(by_tag) == 1

    # 7. Archive / unarchive does not permanently delete
    arch = client.post(f"/vocabularies/{vocab['id']}/archive", headers={"X-CSRF-Token": csrf})
    assert arch.status_code == 200 and arch.json()["status"] == "archived"
    assert len(client.get("/vocabularies", params={"status": "active"}).json()) == 1
    assert len(client.get("/vocabularies", params={"status": "archived"}).json()) == 1

    unarch = client.post(f"/vocabularies/{vocab['id']}/unarchive", headers={"X-CSRF-Token": csrf})
    assert unarch.status_code == 200 and unarch.json()["status"] == "active"

    # 8. Dashboard summary reflects real counts
    summary = client.get("/dashboard/summary").json()
    assert summary["active_vocabularies"] == 2
    assert summary["archived_vocabularies"] == 0
    assert summary["sources_count"] == 1
    assert summary["tags_count"] == 2
    assert summary["learned_today_count"] == 0


def test_multi_user_isolation_across_sources_tags_meanings_and_vocabularies(client: TestClient) -> None:
    cookies_a, csrf_a = _register_user(client, "usera@example.com")
    tag_a = client.post("/tags", headers={"X-CSRF-Token": csrf_a}, json={"name": "tagA"}).json()
    src_a = client.post(
        "/sources",
        headers={"X-CSRF-Token": csrf_a},
        json={"title": "Source A", "source_type": "note"},
    ).json()
    meaning_a = client.post(
        "/meanings",
        headers={"X-CSRF-Token": csrf_a},
        json={"meaning_id": "arti rahasia A"},
    ).json()
    vocab_a = client.post(
        "/vocabularies",
        headers={"X-CSRF-Token": csrf_a},
        json={"word": "apple", "part_of_speech": "noun"},
    ).json()

    # Switch to User B
    _, csrf_b = _register_user(client, "userb@example.com")

    # User B cannot see User A's resources
    assert client.get("/tags").json() == []
    assert client.get("/sources").json() == []
    assert client.get("/vocabularies").json() == []
    assert all(m["id"] != meaning_a["id"] for m in client.get("/meanings").json())

    # User B gets 404 accessing/mutating User A's resources
    assert client.get(f"/sources/{src_a['id']}").status_code == 404
    assert client.patch(f"/sources/{src_a['id']}", headers={"X-CSRF-Token": csrf_b}, json={"title": "Hack"}).status_code == 404
    assert client.delete(f"/sources/{src_a['id']}", headers={"X-CSRF-Token": csrf_b}).status_code == 404

    assert client.get(f"/vocabularies/{vocab_a['id']}").status_code == 404
    assert client.post(f"/vocabularies/{vocab_a['id']}/archive", headers={"X-CSRF-Token": csrf_b}).status_code == 404
    assert client.patch(f"/tags/{tag_a['id']}", headers={"X-CSRF-Token": csrf_b}, json={"name": "x"}).status_code == 404
    assert client.patch(
        f"/meanings/{meaning_a['id']}", headers={"X-CSRF-Token": csrf_b}, json={"meaning_id": "x"}
    ).status_code == 404

    # User B cannot link User A's tag, source, meaning, or vocabulary to User B's items
    assert (
        client.post(
            "/vocabularies",
            headers={"X-CSRF-Token": csrf_b},
            json={"word": "banana", "source_ids": [src_a["id"]]},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/vocabularies",
            headers={"X-CSRF-Token": csrf_b},
            json={"word": "banana", "tag_ids": [tag_a["id"]]},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/vocabularies",
            headers={"X-CSRF-Token": csrf_b},
            json={"word": "banana", "meaning_ids": [meaning_a["id"]]},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/sources",
            headers={"X-CSRF-Token": csrf_b},
            json={"title": "Source B", "source_type": "note", "vocabulary_ids": [vocab_a["id"]]},
        ).status_code
        == 400
    )

    # User B CAN create their own word 'apple' (noun) without conflicting with User A
    vocab_b = client.post(
        "/vocabularies",
        headers={"X-CSRF-Token": csrf_b},
        json={"word": "apple", "part_of_speech": "noun"},
    )
    assert vocab_b.status_code == 201

    # Verify User A still only sees User A's data
    client.cookies.clear()
    client.cookies.update(cookies_a)
    assert len(client.get("/vocabularies").json()) == 1


def test_frontend_index_served(client: TestClient) -> None:
    res = client.get("/")
    assert res.status_code == 200
    assert "Lexora" in res.text
