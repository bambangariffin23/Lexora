from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.grammar import ErrorCategory
from app.models.vocabulary import Meaning, TensePattern

PARTS_OF_SPEECH: list[str] = [
    "noun",
    "verb",
    "adjective",
    "adverb",
    "pronoun",
    "preposition",
    "conjunction",
    "interjection",
    "determiner",
    "phrasal verb",
]

SYSTEM_TENSE_PATTERNS: list[dict[str, str]] = [
    {
        "name": "Simple Present",
        "description": "Kebiasaan, fakta umum, atau jadwal tetap.",
        "pattern": "S + V1(s/es)",
    },
    {
        "name": "Present Continuous",
        "description": "Aksi yang sedang berlangsung saat ini.",
        "pattern": "S + am/is/are + V-ing",
    },
    {
        "name": "Present Perfect",
        "description": "Aksi yang telah selesai atau berhubungan dengan masa kini.",
        "pattern": "S + have/has + V3",
    },
    {
        "name": "Present Perfect Continuous",
        "description": "Aksi yang dimulai di masa lalu dan masih berlangsung.",
        "pattern": "S + have/has + been + V-ing",
    },
    {
        "name": "Simple Past",
        "description": "Aksi yang selesai pada waktu tertentu di masa lalu.",
        "pattern": "S + V2",
    },
    {
        "name": "Past Continuous",
        "description": "Aksi yang sedang berlangsung pada waktu tertentu di masa lalu.",
        "pattern": "S + was/were + V-ing",
    },
    {
        "name": "Past Perfect",
        "description": "Aksi yang selesai sebelum kejadian lain di masa lalu.",
        "pattern": "S + had + V3",
    },
    {
        "name": "Simple Future",
        "description": "Prediksi, keputusan spontan, atau janji di masa depan.",
        "pattern": "S + will + V1",
    },
    {
        "name": "Be Going To",
        "description": "Rencana atau niat yang sudah diputuskan sebelumnya.",
        "pattern": "S + am/is/are + going to + V1",
    },
]

SYSTEM_ERROR_CATEGORIES: list[dict[str, str]] = [
    {
        "name": "Auxiliary",
        "description": "Kesalahan penggunaan kata bantu (do/does/did, be, have, modal).",
    },
    {
        "name": "Verb Form",
        "description": "Kesalahan bentuk kata kerja (V1, V2, V3, V-ing).",
    },
    {
        "name": "Tense Usage",
        "description": "Ketidaktepatan pemilihan atau penggunaan tenses.",
    },
    {
        "name": "Stative Verb Continuous",
        "description": "Penggunaan stative verb dalam bentuk continuous yang tidak sesuai konteks.",
    },
    {
        "name": "Spelling",
        "description": "Kesalahan ejaan kata.",
    },
    {
        "name": "Word Order",
        "description": "Kesalahan susunan kata dalam frasa atau kalimat.",
    },
]

SYSTEM_MEANINGS: list[dict[str, str]] = [
    {"meaning_en": "to move from one place to another", "meaning_id": "pergi"},
    {"meaning_en": "to form letters or words", "meaning_id": "menulis"},
    {"meaning_en": "to have information", "meaning_id": "mengetahui"},
]


def seed_system_references(db: Session) -> dict[str, int]:
    """Idempotently seed system read-only reference records."""
    inserted = {"tense_patterns": 0, "error_categories": 0, "meanings": 0}

    for item in SYSTEM_TENSE_PATTERNS:
        existing = db.execute(select(TensePattern).where(TensePattern.name == item["name"])).scalar_one_or_none()
        if existing is None:
            db.add(TensePattern(**item))
            inserted["tense_patterns"] += 1

    for item in SYSTEM_ERROR_CATEGORIES:
        existing = db.execute(select(ErrorCategory).where(ErrorCategory.name == item["name"])).scalar_one_or_none()
        if existing is None:
            db.add(ErrorCategory(**item))
            inserted["error_categories"] += 1

    for item in SYSTEM_MEANINGS:
        existing = db.execute(
            select(Meaning).where(
                Meaning.user_id.is_(None),
                Meaning.meaning_en == item["meaning_en"],
                Meaning.meaning_id == item["meaning_id"],
            )
        ).scalar_one_or_none()
        if existing is None:
            db.add(Meaning(user_id=None, meaning_en=item["meaning_en"], meaning_id=item["meaning_id"]))
            inserted["meanings"] += 1

    db.commit()
    return inserted
