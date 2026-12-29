import csv
import io
import json
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.imports import ImportBatch
from app.models.srs import SrsProgress
from app.services.import_export_service import MAX_IMPORT_FILE_BYTES
from app.services.system_seeder import seed_system_references


def _register_user(client: TestClient, email: str) -> tuple[dict, str]:
    client.cookies.clear()
    res = client.post(
        "/auth/register",
        json={"email": email, "password": "Password123!", "timezone": "Asia/Jakarta"},
    )
    assert res.status_code == 201
    return dict(res.cookies), res.json()["csrf_token"]


def test_csv_import_partial_duplicates_archived_validation_and_srs_isolation(
    client: TestClient, db_session: Session
) -> None:
    seed_system_references(db_session)
    _, csrf = _register_user(client, "csvuser@example.com")

    # Existing archived word 'archiveword' (verb) to test duplicate detection on archived words
    arch_vocab = client.post(
        "/vocabularies",
        headers={"X-CSRF-Token": csrf},
        json={"word": "archiveword", "part_of_speech": "verb"},
    ).json()
    client.post(f"/vocabularies/{arch_vocab['id']}/archive", headers={"X-CSRF-Token": csrf})

    # 1. Invalid header (contains unsupported 'level' or missing required columns) -> 400
    bad_csv_header = "word,part_of_speech,meaning_en,meaning_id,level\ngo,verb,move,pergi,beginner\n"
    res_bad_hdr = client.post(
        "/import-export/import/csv",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("bad.csv", bad_csv_header.encode("utf-8"), "text/csv")},
    )
    assert res_bad_hdr.status_code == 400

    # 2. Empty file & oversized file -> 400 / 413
    assert (
        client.post(
            "/import-export/import/csv",
            headers={"X-CSRF-Token": csrf},
            files={"file": ("empty.csv", b"", "text/csv")},
        ).status_code
        == 400
    )
    oversized = b"word,part_of_speech,meaning_en,meaning_id\n" + b"a,noun,a,a\n" * (MAX_IMPORT_FILE_BYTES // 10)
    assert (
        client.post(
            "/import-export/import/csv",
            headers={"X-CSRF-Token": csrf},
            files={"file": ("big.csv", oversized, "text/csv")},
        ).status_code
        == 413
    )

    # 3. Valid + partial rows (blank part_of_speech allowed, duplicate in file, archived duplicate, bad tense)
    csv_body = (
        "word,part_of_speech,meaning_en,meaning_id,v1,v2,v3,v_ing,is_stative,collocation,collocation_meaning,example_en,example_id,tense_label,source_title,source_type,source_url\n"
        "go,verb,to move,pergi,go,went,gone,going,false,go home,pulang,I go home.,Saya pulang.,Simple Present,Daily Notes,note,https://example.org/notes\n"
        "hello,,greeting,halo,,,,,,say hello,menyapa,Hello there!,Halo!,Simple Present,,,\n"
        "go,Verb,duplicate,duplikat,,,,,,,,,,,,, \n"
        "archiveword,verb,archived dup,duplikat arsip,,,,,,,,,,,,,\n"
        "badtense,verb,bad,salah,,,,,,,,,,Nonexistent Tense,,,\n"
        ",noun,missing word,tanpa kata,,,,,,,,,,,,,\n"
    )
    res_csv = client.post(
        "/import-export/import/csv",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("vocab.csv", csv_body.encode("utf-8"), "text/csv")},
    )
    assert res_csv.status_code == 201
    report = res_csv.json()
    assert report["file_type"] == "csv"
    assert report["status"] == "completed_with_errors"
    assert report["total_rows"] == 6
    assert report["success_rows"] == 2
    assert report["duplicates_count"] == 2
    assert report["failed_rows"] == 4
    assert len(report["errors"]) == 4

    # No srs_progress created by import!
    assert db_session.execute(select(func.count(SrsProgress.id))).scalar_one() == 0
    assert db_session.execute(select(func.count(ImportBatch.id))).scalar_one() == 1

    # Batch history lists it
    batches = client.get("/import-export/batches").json()
    assert len(batches) == 1 and batches[0]["id"] == report["id"]

    # Imported empty-POS word exists and forms/examples/sources are intact
    vocabs = client.get("/vocabularies", params={"status": "all"}).json()
    assert len(vocabs) == 3  # archiveword + go + hello
    hello_v = next(v for v in vocabs if v["word"] == "hello")
    assert hello_v["part_of_speech"] is None


def test_json_import_export_formula_injection_and_isolation(
    client: TestClient, db_session: Session
) -> None:
    seed_system_references(db_session)
    cookies_a, csrf_a = _register_user(client, "impA@example.com")

    # User A creates a private source and a word with formula-like string to test CSV formula injection protection
    src_a = client.post(
        "/sources",
        headers={"X-CSRF-Token": csrf_a},
        json={"title": "Source A", "source_type": "article", "url": "https://example.org/a"},
    ).json()
    client.post(
        "/vocabularies",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "word": "=CMD('calc')",
            "part_of_speech": "noun",
            "new_meanings": [{"meaning_id": "+SUM(1,2)", "meaning_en": "-danger"}],
            "collocations": [{"phrase": "@evil"}],
            "source_ids": [src_a["id"]],
        },
    )

    # Export CSV -> verify formula injection sanitization and UTF-8
    csv_res = client.get("/import-export/export.csv")
    assert csv_res.status_code == 200
    rows = list(csv.reader(io.StringIO(csv_res.text)))
    assert rows[1][0].startswith("'=CMD")
    assert rows[1][2].startswith("'-danger")
    assert rows[1][3].startswith("'+SUM")
    assert rows[1][9].startswith("'@evil")

    # Export JSON -> verify schema and absence of secrets
    json_exp = client.get("/import-export/export.json")
    assert json_exp.status_code == 200
    assert "password" not in json_exp.text.lower()
    assert "session_token" not in json_exp.text.lower()
    assert "csrf_token" not in json_exp.text.lower()
    exp_data = json_exp.json()
    assert exp_data["schema_version"] == "1.0"
    assert len(exp_data["vocabularies"]) == 1

    # Switch to User B
    _, csrf_b = _register_user(client, "impB@example.com")

    # User B cannot see User A's batches or export User A's data
    assert client.get("/import-export/batches").json() == []
    assert client.get("/import-export/export.json").json()["vocabularies"] == []

    # Invalid JSON format -> 400
    assert (
        client.post(
            "/import-export/import/json",
            headers={"X-CSRF-Token": csrf_b},
            files={"file": ("bad.json", b"{not valid json", "application/json")},
        ).status_code
        == 400
    )

    # User B JSON import: valid item + unauthorized cross-user source_id reference + duplicate item
    import_payload = {
        "vocabularies": [
            {
                "word": "write",
                "part_of_speech": "verb",
                "meanings": [{"meaning_en": "to form letters or words", "meaning_id": "menulis", "is_system": True}],
                "forms": [{"form_type": "V2", "form_value": "wrote"}, {"form_type": "V3", "form_value": "written"}],
                "sources": [{"title": "Grammar Book", "source_type": "book"}],
                "tags": ["verbs"],
                "tense_patterns": ["Simple Past"],
                "examples": [
                    {
                        "example_en": "She wrote a letter.",
                        "source_title": "Grammar Book",
                        "tense_pattern_name": "Simple Past",
                    }
                ],
            },
            {
                "word": "steal_source",
                "part_of_speech": "verb",
                "sources": [{"id": src_a["id"]}],
            },
            {
                "word": "write",
                "part_of_speech": "verb",
            },
        ]
    }
    res_json = client.post(
        "/import-export/import/json",
        headers={"X-CSRF-Token": csrf_b},
        files={"file": ("backup.json", json.dumps(import_payload).encode("utf-8"), "application/json")},
    )
    assert res_json.status_code == 201
    rep_b = res_json.json()
    assert rep_b["total_rows"] == 3
    assert rep_b["success_rows"] == 1
    assert rep_b["duplicates_count"] == 1
    assert rep_b["failed_rows"] == 2
    assert any("Unauthorized or missing source id" in e["reason"] for e in rep_b["errors"])

    # Verify User B's imported 'write' did NOT create srs_progress and reconstructed relations
    assert db_session.execute(select(func.count(SrsProgress.id))).scalar_one() == 0
    vocabs_b = client.get("/vocabularies").json()
    assert len(vocabs_b) == 1
    assert vocabs_b[0]["word"] == "write"
    assert vocabs_b[0]["sources"][0]["title"] == "Grammar Book"
    assert vocabs_b[0]["tags"][0]["name"] == "verbs"
    assert vocabs_b[0]["tense_patterns"][0]["name"] == "Simple Past"
    assert client.get("/js/import_export.js").status_code == 200
