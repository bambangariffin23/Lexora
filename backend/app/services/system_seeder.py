from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.grammar import Drill, DrillItem, ErrorCategory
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
        "description": "Menyatakan kebiasaan, fakta umum, jadwal tetap, dan keadaan dengan stative verb.",
        "pattern": "(+) S + V1(s/es) | (-) S + do/does + not + V1 | (?) Do/Does + S + V1?",
    },
    {
        "name": "Present Continuous",
        "description": "Menyatakan aksi yang sedang berlangsung saat berbicara atau rencana dekat; hindari untuk stative verb.",
        "pattern": "(+) S + am/is/are + V-ing | (-) S + am/is/are + not + V-ing | (?) Am/Is/Are + S + V-ing?",
    },
    {
        "name": "Present Perfect",
        "description": "Menyatakan aksi yang selesai di masa lalu dengan hasil yang masih relevan di masa kini.",
        "pattern": "(+) S + have/has + V3 | (-) S + have/has + not + V3 | (?) Have/Has + S + V3?",
    },
    {
        "name": "Present Perfect Continuous",
        "description": "Menyatakan aksi yang dimulai di masa lalu dan masih berlangsung hingga sekarang.",
        "pattern": "(+) S + have/has + been + V-ing | (-) S + have/has + not + been + V-ing | (?) Have/Has + S + been + V-ing?",
    },
    {
        "name": "Simple Past",
        "description": "Menyatakan aksi yang terjadi dan selesai pada waktu spesifik di masa lalu.",
        "pattern": "(+) S + V2 | (-) S + did + not + V1 | (?) Did + S + V1?",
    },
    {
        "name": "Past Continuous",
        "description": "Menyatakan aksi yang sedang berlangsung pada titik waktu tertentu di masa lalu.",
        "pattern": "(+) S + was/were + V-ing | (-) S + was/were + not + V-ing | (?) Was/Were + S + V-ing?",
    },
    {
        "name": "Past Perfect",
        "description": "Menyatakan aksi yang lebih dulu selesai sebelum kejadian lain di masa lalu.",
        "pattern": "(+) S + had + V3 | (-) S + had + not + V3 | (?) Had + S + V3?",
    },
    {
        "name": "Simple Future",
        "description": "Menyatakan prediksi, keputusan spontan, atau janji di masa depan.",
        "pattern": "(+) S + will + V1 | (-) S + will + not + V1 | (?) Will + S + V1?",
    },
    {
        "name": "Be Going To",
        "description": "Menyatakan rencana atau niat yang sudah diputuskan sebelum saat berbicara.",
        "pattern": "(+) S + am/is/are + going to + V1 | (-) S + am/is/are + not + going to + V1 | (?) Am/Is/Are + S + going to + V1?",
    },
]

# Verified structured examples keyed by TensePattern.name (read-only reference examples)
TENSE_REFERENCE_DETAILS: dict[str, dict[str, list[str]]] = {
    "Simple Present": {
        "positive": ["I go home every day.", "She knows the answer."],
        "negative": ["I do not go home early.", "She does not know the answer."],
        "interrogative": ["Do you go home every day?", "Does she know the answer?"],
    },
    "Present Continuous": {
        "positive": ["They are writing a report right now."],
        "negative": ["They are not writing a report right now."],
        "interrogative": ["Are they writing a report right now?"],
    },
    "Present Perfect": {
        "positive": ["She has written a report."],
        "negative": ["She has not written a report yet."],
        "interrogative": ["Has she written a report?"],
    },
    "Present Perfect Continuous": {
        "positive": ["We have been studying English for two hours."],
        "negative": ["We have not been studying for long."],
        "interrogative": ["Have you been studying English for two hours?"],
    },
    "Simple Past": {
        "positive": ["He went to the office yesterday."],
        "negative": ["He did not go to the office yesterday."],
        "interrogative": ["Did he go to the office yesterday?"],
    },
    "Past Continuous": {
        "positive": ["She was reading when I called."],
        "negative": ["She was not reading when I called."],
        "interrogative": ["Was she reading when you called?"],
    },
    "Past Perfect": {
        "positive": ["They had finished dinner before we arrived."],
        "negative": ["They had not finished dinner before we arrived."],
        "interrogative": ["Had they finished dinner before you arrived?"],
    },
    "Simple Future": {
        "positive": ["I will call you tomorrow."],
        "negative": ["I will not forget your message."],
        "interrogative": ["Will you call me tomorrow?"],
    },
    "Be Going To": {
        "positive": ["We are going to review these notes tonight."],
        "negative": ["We are not going to skip practice tonight."],
        "interrogative": ["Are we going to review these notes tonight?"],
    },
}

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

SYSTEM_DRILLS: list[dict] = [
    {
        "title": "Simple Present & Stative Verbs",
        "description": "Latihan dasar pola Simple Present, auxiliary do/does, dan penggunaan stative verb.",
        "items": [
            {
                "prompt": "She ___ (know) the answer very well.",
                "question_type": "word_form",
                "accepted_answers": ["knows"],
                "options": ["know", "knows", "is knowing", "knew"],
                "explanation": "Subjek tunggal 'She' pada Simple Present memakai V1+s ('knows'), dan 'know' adalah stative verb sehingga tidak memakai bentuk continuous.",
                "ambiguity_flag": False,
            },
            {
                "prompt": "Lengkapi kalimat negatif: They ___ like loud music. (do not / don't)",
                "question_type": "cloze",
                "accepted_answers": ["do not", "don't"],
                "options": None,
                "explanation": "Subjek jamak 'They' menggunakan auxiliary 'do not' atau kontraksi 'don't' sebelum V1.",
                "ambiguity_flag": False,
            },
            {
                "prompt": "Isi slot kalimat tanya: [Auxiliary] ___ he go home every evening?",
                "question_type": "slot_fill",
                "accepted_answers": ["does"],
                "options": None,
                "explanation": "Kalimat interogatif Simple Present untuk subjek 'he' diawali auxiliary 'Does'.",
                "ambiguity_flag": False,
            },
        ],
    },
    {
        "title": "Simple Past & Present Perfect",
        "description": "Latihan pemilihan bentuk kata kerja V2/V3 dan konteks waktu lampau vs hasil saat ini.",
        "items": [
            {
                "prompt": "She has ___ (write) a detailed report today.",
                "question_type": "word_form",
                "accepted_answers": ["written"],
                "options": ["write", "wrote", "written", "writing"],
                "explanation": "Present Perfect menggunakan pola 'has/have + V3'. Bentuk V3 dari 'write' adalah 'written'.",
                "ambiguity_flag": False,
            },
            {
                "prompt": "I ___ (learn) a lot of new words last week.",
                "question_type": "cloze",
                "accepted_answers": ["learned", "learnt"],
                "options": None,
                "explanation": "Simple Past untuk 'learn' menerima dua variasi bentuk V2 yang baku: 'learned' (US/umum) maupun 'learnt' (UK).",
                "ambiguity_flag": False,
            },
            {
                "prompt": "I ___ (live) in Jakarta since 2020.",
                "question_type": "cloze",
                "accepted_answers": ["have lived", "have been living", "'ve lived", "'ve been living"],
                "options": None,
                "explanation": "Dengan penanda 'since 2020', Present Perfect ('have lived') maupun Present Perfect Continuous ('have been living') sama-sama benar secara tata bahasa.",
                "ambiguity_flag": True,
            },
        ],
    },
    {
        "title": "Menyusun Kalimat & Penilaian Mandiri",
        "description": "Latihan menyusun kalimat bahasa Inggris berdasarkan pola tenses dengan penilaian mandiri.",
        "items": [
            {
                "prompt": "Susun kalimat positif Present Perfect dari kata: (she / finish / the report / already).",
                "question_type": "self_assess",
                "accepted_answers": [
                    "She has already finished the report.",
                    "She has finished the report already.",
                ],
                "options": None,
                "explanation": "Pola Present Perfect: S + has + V3. Kata keterangan 'already' umum ditempatkan di antara 'has' dan V3 atau di akhir kalimat.",
                "ambiguity_flag": True,
            },
        ],
    },
]


def seed_system_references(db: Session) -> dict[str, int]:
    """Idempotently seed system read-only reference records."""
    inserted = {"tense_patterns": 0, "error_categories": 0, "meanings": 0, "drills": 0, "drill_items": 0}

    for item in SYSTEM_TENSE_PATTERNS:
        existing = db.execute(select(TensePattern).where(TensePattern.name == item["name"])).scalar_one_or_none()
        if existing is None:
            db.add(TensePattern(**item))
            inserted["tense_patterns"] += 1
        else:
            existing.description = item["description"]
            existing.pattern = item["pattern"]
            db.add(existing)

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

    for drill_data in SYSTEM_DRILLS:
        drill = db.execute(
            select(Drill).where(Drill.user_id.is_(None), Drill.title == drill_data["title"])
        ).scalar_one_or_none()
        if drill is None:
            drill = Drill(user_id=None, title=drill_data["title"], description=drill_data["description"])
            db.add(drill)
            db.flush()
            inserted["drills"] += 1

        for item_data in drill_data["items"]:
            existing_item = db.execute(
                select(DrillItem).where(DrillItem.drill_id == drill.id, DrillItem.prompt == item_data["prompt"])
            ).scalar_one_or_none()
            if existing_item is None:
                db.add(DrillItem(drill_id=drill.id, **item_data))
                inserted["drill_items"] += 1

    db.commit()
    return inserted
