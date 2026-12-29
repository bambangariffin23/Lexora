import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import tempfile
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.imports import ImportBatch
from app.models.source import Source, SourceTag, Tag, VocabularySource, VocabularyTag
from app.models.vocabulary import (
    Collocation,
    Example,
    Meaning,
    TensePattern,
    Vocabulary,
    VocabularyForm,
    VocabularyMeaning,
    VocabularyTensePattern,
)
from app.repositories.vocabulary_repository import find_duplicate_vocabulary, normalize_pos

MAX_IMPORT_FILE_BYTES = 2 * 1024 * 1024  # 2 MB

ALLOWED_CSV_HEADERS: set[str] = {
    "word",
    "part_of_speech",
    "meaning_en",
    "meaning_id",
    "v1",
    "v2",
    "v3",
    "v_ing",
    "is_stative",
    "collocation",
    "collocation_meaning",
    "example_en",
    "example_id",
    "tense_label",
    "source_title",
    "source_type",
    "source_url",
    "status",
}
REQUIRED_CSV_HEADERS: set[str] = {"word", "part_of_speech", "meaning_en", "meaning_id"}


def sanitize_csv_cell(value: str | None) -> str:
    """Neutralize spreadsheet formula injection (=, +, -, @, tab, CR) in exported CSV cells."""
    if value is None:
        return ""
    text_val = str(value)
    if not text_val:
        return ""
    stripped = text_val.lstrip(" ")
    if text_val[0] in ("=", "+", "-", "@", "\t", "\r") or (stripped and stripped[0] in ("=", "+", "-", "@")):
        return "'" + text_val
    return text_val


def _clean_text(value: object) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(str(value).strip().split())
    return cleaned if cleaned else None


def _parse_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    cleaned = _clean_text(value)
    if cleaned is None:
        return False
    lowered = cleaned.lower()
    if lowered in {"true", "1", "yes", "ya"}:
        return True
    if lowered in {"false", "0", "no", "tidak"}:
        return False
    raise ValueError(f"Invalid boolean value for is_stative: {cleaned}")


def _validate_url(url: str | None) -> str | None:
    if url is None:
        return None
    if not (url.startswith("http://") or url.startswith("https://")):
        raise ValueError("URL must start with http:// or https://")
    return url


def _get_or_create_user_tag(db: Session, user_id: uuid.UUID, name: str) -> Tag:
    existing = db.execute(
        select(Tag).where(Tag.user_id == user_id, func.lower(Tag.name) == name.lower())
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    tag = Tag(user_id=user_id, name=name)
    db.add(tag)
    db.flush()
    return tag


def _get_or_create_user_source(
    db: Session,
    user_id: uuid.UUID,
    *,
    title: str,
    source_type: str = "other",
    url: str | None = None,
    description: str | None = None,
    notes: str | None = None,
) -> Source:
    existing = db.execute(
        select(Source).where(
            Source.user_id == user_id,
            func.lower(Source.title) == title.lower(),
            func.lower(Source.source_type) == source_type.lower(),
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    src = Source(
        user_id=user_id,
        title=title,
        source_type=source_type,
        url=url,
        description=description,
        notes=notes,
    )
    db.add(src)
    db.flush()
    return src


def _get_or_create_meaning(
    db: Session,
    user_id: uuid.UUID,
    *,
    meaning_en: str | None,
    meaning_id: str | None,
) -> Meaning:
    conditions = [or_(Meaning.user_id.is_(None), Meaning.user_id == user_id)]
    if meaning_en is not None:
        conditions.append(func.lower(Meaning.meaning_en) == meaning_en.lower())
    else:
        conditions.append(Meaning.meaning_en.is_(None))
    if meaning_id is not None:
        conditions.append(func.lower(Meaning.meaning_id) == meaning_id.lower())
    else:
        conditions.append(Meaning.meaning_id.is_(None))

    existing = db.execute(select(Meaning).where(*conditions)).first()
    if existing is not None:
        return existing[0]

    meaning = Meaning(user_id=user_id, meaning_en=meaning_en, meaning_id=meaning_id)
    db.add(meaning)
    db.flush()
    return meaning


def _read_bounded_temp_bytes(raw_bytes: bytes, suffix: str) -> bytes:
    """Write upload temporarily for isolated validation and guarantee cleanup."""
    if not raw_bytes or not raw_bytes.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty")
    if len(raw_bytes) > MAX_IMPORT_FILE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File exceeds maximum size of {MAX_IMPORT_FILE_BYTES // (1024 * 1024)} MB",
        )

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(raw_bytes)
            tmp_path = Path(tmp.name)
        return tmp_path.read_bytes()
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def import_vocabularies_csv(
    db: Session,
    *,
    user_id: uuid.UUID,
    file_name: str,
    raw_bytes: bytes,
) -> ImportBatch:
    content_bytes = _read_bounded_temp_bytes(raw_bytes, ".csv")
    try:
        text_content = content_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV must be UTF-8 encoded") from exc

    reader = csv.DictReader(io.StringIO(text_content))
    if not reader.fieldnames:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV header is missing")

    headers = [h.strip() for h in reader.fieldnames if h is not None]
    if len(headers) != len(reader.fieldnames) or any(not h for h in headers):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV header contains empty column names")

    header_set = set(headers)
    if not REQUIRED_CSV_HEADERS.issubset(header_set):
        missing = sorted(REQUIRED_CSV_HEADERS - header_set)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Missing required CSV columns: {', '.join(missing)}",
        )
    unknown = header_set - ALLOWED_CSV_HEADERS
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported CSV columns: {', '.join(sorted(unknown))}",
        )

    rows = list(reader)
    if not rows:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV file contains no data rows")

    tense_rows = db.execute(select(TensePattern)).scalars().all()
    tense_by_name = {t.name.lower(): t for t in tense_rows}

    total_rows = len(rows)
    success_rows = 0
    failed_rows = 0
    duplicates_count = 0
    errors: list[dict] = []

    for idx, raw_row in enumerate(rows, start=2):
        row = {k.strip(): v for k, v in raw_row.items() if k is not None}
        if None in raw_row:
            failed_rows += 1
            errors.append(
                {
                    "row": idx,
                    "word": _clean_text(row.get("word")),
                    "error_type": "validation_error",
                    "reason": "Row has more columns than header",
                }
            )
            continue

        word = _clean_text(row.get("word"))
        pos_raw = _clean_text(row.get("part_of_speech"))
        part_of_speech = pos_raw.lower() if pos_raw else None

        if not word:
            failed_rows += 1
            errors.append({"row": idx, "word": None, "error_type": "validation_error", "reason": "word is required"})
            continue

        # Duplicate check including archived words
        if find_duplicate_vocabulary(db, user_id, word, part_of_speech) is not None:
            failed_rows += 1
            duplicates_count += 1
            errors.append(
                {
                    "row": idx,
                    "word": word,
                    "error_type": "duplicate",
                    "reason": "Duplicate vocabulary (active or archived) for (word, part_of_speech)",
                }
            )
            continue

        try:
            with db.begin_nested():
                is_stative = _parse_bool(row.get("is_stative"))
                status_val = (_clean_text(row.get("status")) or "active").lower()
                if status_val not in {"active", "archived"}:
                    raise ValueError(f"Invalid status: {status_val}")

                tense_label = _clean_text(row.get("tense_label"))
                tense_pattern = None
                if tense_label:
                    tense_pattern = tense_by_name.get(tense_label.lower())
                    if tense_pattern is None:
                        raise ValueError(f"Unknown system tense_label: {tense_label}")

                source_title = _clean_text(row.get("source_title"))
                source_type = (_clean_text(row.get("source_type")) or "other").lower()
                source_url = _validate_url(_clean_text(row.get("source_url")))
                source_obj = None
                if source_title:
                    source_obj = _get_or_create_user_source(
                        db, user_id, title=source_title, source_type=source_type, url=source_url
                    )

                vocab = Vocabulary(
                    user_id=user_id,
                    word=word,
                    part_of_speech=part_of_speech,
                    is_stative=is_stative,
                    status=status_val,
                )
                db.add(vocab)
                db.flush()

                meaning_en = _clean_text(row.get("meaning_en"))
                meaning_id = _clean_text(row.get("meaning_id"))
                if meaning_en or meaning_id:
                    meaning_obj = _get_or_create_meaning(
                        db, user_id, meaning_en=meaning_en, meaning_id=meaning_id
                    )
                    db.add(VocabularyMeaning(vocabulary_id=vocab.id, meaning_id=meaning_obj.id, display_order=0))

                for col_key, form_label in (("v1", "V1"), ("v2", "V2"), ("v3", "V3"), ("v_ing", "V-ing")):
                    raw_form = _clean_text(row.get(col_key))
                    if raw_form:
                        for part in raw_form.split(";"):
                            cleaned_part = _clean_text(part)
                            if cleaned_part:
                                db.add(
                                    VocabularyForm(
                                        vocabulary_id=vocab.id, form_type=form_label, form_value=cleaned_part
                                    )
                                )

                colloc_phrase = _clean_text(row.get("collocation"))
                if colloc_phrase:
                    db.add(
                        Collocation(
                            vocabulary_id=vocab.id,
                            phrase=colloc_phrase,
                            meaning=_clean_text(row.get("collocation_meaning")),
                        )
                    )

                ex_en = _clean_text(row.get("example_en"))
                if ex_en:
                    db.add(
                        Example(
                            vocabulary_id=vocab.id,
                            source_id=source_obj.id if source_obj else None,
                            tense_pattern_id=tense_pattern.id if tense_pattern else None,
                            example_en=ex_en,
                            example_id=_clean_text(row.get("example_id")),
                        )
                    )

                if source_obj is not None:
                    db.add(VocabularySource(vocabulary_id=vocab.id, source_id=source_obj.id))

                if tense_pattern is not None:
                    db.add(VocabularyTensePattern(vocabulary_id=vocab.id, tense_pattern_id=tense_pattern.id))

            success_rows += 1
        except Exception as exc:
            failed_rows += 1
            errors.append(
                {
                    "row": idx,
                    "word": word,
                    "error_type": "validation_error",
                    "reason": str(exc),
                }
            )

    batch_status = "completed" if failed_rows == 0 else ("completed_with_errors" if success_rows > 0 else "failed")
    batch = ImportBatch(
        user_id=user_id,
        file_name=file_name[:255],
        file_type="csv",
        status=batch_status,
        total_rows=total_rows,
        success_rows=success_rows,
        failed_rows=failed_rows,
        error_report={"duplicates_count": duplicates_count, "errors": errors},
        completed_at=datetime.now(timezone.utc),
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return batch


def import_vocabularies_json(
    db: Session,
    *,
    user_id: uuid.UUID,
    file_name: str,
    raw_bytes: bytes,
) -> ImportBatch:
    content_bytes = _read_bounded_temp_bytes(raw_bytes, ".json")
    try:
        payload = json.loads(content_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid UTF-8 JSON file") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("vocabularies"), list):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="JSON root must be an object containing a 'vocabularies' list",
        )

    items = payload["vocabularies"]
    if not items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="JSON 'vocabularies' list is empty")

    # Optional pre-declared user sources from export
    source_meta_by_title: dict[str, dict] = {}
    for src_item in payload.get("sources") or []:
        if isinstance(src_item, dict) and _clean_text(src_item.get("title")):
            source_meta_by_title[_clean_text(src_item["title"]).lower()] = src_item  # type: ignore[union-attr]

    tense_rows = db.execute(select(TensePattern)).scalars().all()
    tense_by_name = {t.name.lower(): t for t in tense_rows}
    tense_by_id = {str(t.id): t for t in tense_rows}

    total_rows = len(items)
    success_rows = 0
    failed_rows = 0
    duplicates_count = 0
    errors: list[dict] = []

    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            failed_rows += 1
            errors.append(
                {"row": idx, "word": None, "error_type": "validation_error", "reason": "Entry must be a JSON object"}
            )
            continue

        word = _clean_text(item.get("word"))
        pos_raw = _clean_text(item.get("part_of_speech"))
        part_of_speech = pos_raw.lower() if pos_raw else None

        if not word:
            failed_rows += 1
            errors.append({"row": idx, "word": None, "error_type": "validation_error", "reason": "word is required"})
            continue

        if find_duplicate_vocabulary(db, user_id, word, part_of_speech) is not None:
            failed_rows += 1
            duplicates_count += 1
            errors.append(
                {
                    "row": idx,
                    "word": word,
                    "error_type": "duplicate",
                    "reason": "Duplicate vocabulary (active or archived) for (word, part_of_speech)",
                }
            )
            continue

        try:
            with db.begin_nested():
                is_stative = _parse_bool(item.get("is_stative"))
                status_val = (_clean_text(item.get("status")) or "active").lower()
                if status_val not in {"active", "archived"}:
                    raise ValueError(f"Invalid status: {status_val}")

                vocab = Vocabulary(
                    user_id=user_id,
                    word=word,
                    part_of_speech=part_of_speech,
                    is_stative=is_stative,
                    status=status_val,
                )
                db.add(vocab)
                db.flush()

                # Meanings (validate ownership if id provided, or resolve/create under current user)
                linked_meaning_ids: set[uuid.UUID] = set()
                for m_idx, m in enumerate(item.get("meanings") or []):
                    if not isinstance(m, dict):
                        raise ValueError("Invalid meaning object")
                    m_en = _clean_text(m.get("meaning_en"))
                    m_id = _clean_text(m.get("meaning_id"))
                    if m.get("id") and not (m_en or m_id):
                        # Strict ownership check if referencing an ID directly
                        m_uuid = uuid.UUID(str(m["id"]))
                        found_m = db.execute(
                            select(Meaning).where(
                                Meaning.id == m_uuid,
                                or_(Meaning.user_id.is_(None), Meaning.user_id == user_id),
                            )
                        ).scalar_one_or_none()
                        if found_m is None:
                            raise ValueError(f"Unauthorized or missing meaning id: {m['id']}")
                        m_obj = found_m
                    else:
                        if not m_en and not m_id:
                            raise ValueError("Meaning requires meaning_en or meaning_id")
                        m_obj = _get_or_create_meaning(db, user_id, meaning_en=m_en, meaning_id=m_id)

                    if m_obj.id not in linked_meaning_ids:
                        db.add(
                            VocabularyMeaning(
                                vocabulary_id=vocab.id, meaning_id=m_obj.id, display_order=m_idx
                            )
                        )
                        linked_meaning_ids.add(m_obj.id)

                # Forms
                for f in item.get("forms") or []:
                    if not isinstance(f, dict):
                        raise ValueError("Invalid form object")
                    ft = _clean_text(f.get("form_type"))
                    fv = _clean_text(f.get("form_value"))
                    if not ft or not fv:
                        raise ValueError("Form requires form_type and form_value")
                    db.add(VocabularyForm(vocabulary_id=vocab.id, form_type=ft, form_value=fv))

                # Collocations
                for c in item.get("collocations") or []:
                    if not isinstance(c, dict):
                        raise ValueError("Invalid collocation object")
                    phrase = _clean_text(c.get("phrase"))
                    if not phrase:
                        raise ValueError("Collocation requires phrase")
                    db.add(
                        Collocation(
                            vocabulary_id=vocab.id,
                            phrase=phrase,
                            meaning=_clean_text(c.get("meaning")),
                            notes=_clean_text(c.get("notes")),
                        )
                    )

                # Sources (never allow linking another user's source_id)
                linked_source_ids: set[uuid.UUID] = set()
                sources_by_title_local: dict[str, Source] = {}
                for s in item.get("sources") or []:
                    if not isinstance(s, dict):
                        raise ValueError("Invalid source object")
                    if s.get("id") and not _clean_text(s.get("title")):
                        s_uuid = uuid.UUID(str(s["id"]))
                        found_s = db.execute(
                            select(Source).where(Source.id == s_uuid, Source.user_id == user_id)
                        ).scalar_one_or_none()
                        if found_s is None:
                            raise ValueError(f"Unauthorized or missing source id: {s['id']}")
                        s_obj = found_s
                    else:
                        s_title = _clean_text(s.get("title"))
                        if not s_title:
                            raise ValueError("Source requires title")
                        meta = source_meta_by_title.get(s_title.lower(), {})
                        s_type = (_clean_text(s.get("source_type") or meta.get("source_type")) or "other").lower()
                        s_url = _validate_url(_clean_text(s.get("url") or meta.get("url")))
                        s_obj = _get_or_create_user_source(
                            db,
                            user_id,
                            title=s_title,
                            source_type=s_type,
                            url=s_url,
                            description=_clean_text(s.get("description") or meta.get("description")),
                            notes=_clean_text(s.get("notes") or meta.get("notes")),
                        )
                    sources_by_title_local[s_obj.title.lower()] = s_obj
                    if s_obj.id not in linked_source_ids:
                        db.add(VocabularySource(vocabulary_id=vocab.id, source_id=s_obj.id))
                        linked_source_ids.add(s_obj.id)

                # Tags (never allow linking another user's tag_id)
                linked_tag_ids: set[uuid.UUID] = set()
                for t in item.get("tags") or []:
                    if isinstance(t, str):
                        t_name = _clean_text(t)
                        if not t_name:
                            continue
                        t_obj = _get_or_create_user_tag(db, user_id, t_name)
                    elif isinstance(t, dict):
                        if t.get("id") and not _clean_text(t.get("name")):
                            t_uuid = uuid.UUID(str(t["id"]))
                            found_t = db.execute(
                                select(Tag).where(Tag.id == t_uuid, Tag.user_id == user_id)
                            ).scalar_one_or_none()
                            if found_t is None:
                                raise ValueError(f"Unauthorized or missing tag id: {t['id']}")
                            t_obj = found_t
                        else:
                            t_name = _clean_text(t.get("name"))
                            if not t_name:
                                raise ValueError("Tag requires name")
                            t_obj = _get_or_create_user_tag(db, user_id, t_name)
                    else:
                        raise ValueError("Invalid tag entry")

                    if t_obj.id not in linked_tag_ids:
                        db.add(VocabularyTag(vocabulary_id=vocab.id, tag_id=t_obj.id))
                        linked_tag_ids.add(t_obj.id)

                # Tense patterns (system read-only)
                linked_tense_ids: set[uuid.UUID] = set()
                for tp in item.get("tense_patterns") or []:
                    if isinstance(tp, str):
                        tp_obj = tense_by_name.get(tp.strip().lower())
                    elif isinstance(tp, dict):
                        if tp.get("name"):
                            tp_obj = tense_by_name.get(str(tp["name"]).strip().lower())
                        elif tp.get("id"):
                            tp_obj = tense_by_id.get(str(tp["id"]))
                        else:
                            tp_obj = None
                    else:
                        tp_obj = None
                    if tp_obj is None:
                        raise ValueError(f"Unknown system tense_pattern: {tp}")
                    if tp_obj.id not in linked_tense_ids:
                        db.add(VocabularyTensePattern(vocabulary_id=vocab.id, tense_pattern_id=tp_obj.id))
                        linked_tense_ids.add(tp_obj.id)

                # Examples
                for ex in item.get("examples") or []:
                    if not isinstance(ex, dict):
                        raise ValueError("Invalid example object")
                    ex_en = _clean_text(ex.get("example_en"))
                    if not ex_en:
                        raise ValueError("Example requires example_en")

                    ex_source_id = None
                    if ex.get("source_id"):
                        s_uuid = uuid.UUID(str(ex["source_id"]))
                        found_s = db.execute(
                            select(Source).where(Source.id == s_uuid, Source.user_id == user_id)
                        ).scalar_one_or_none()
                        if found_s is None:
                            raise ValueError(f"Unauthorized or missing example source_id: {ex['source_id']}")
                        ex_source_id = found_s.id
                    elif _clean_text(ex.get("source_title")):
                        st_title = _clean_text(ex.get("source_title"))
                        assert st_title is not None
                        src_ref = sources_by_title_local.get(st_title.lower()) or _get_or_create_user_source(
                            db, user_id, title=st_title, source_type="other"
                        )
                        ex_source_id = src_ref.id

                    ex_tense_id = None
                    if _clean_text(ex.get("tense_pattern_name")):
                        tp_obj = tense_by_name.get(_clean_text(ex.get("tense_pattern_name")).lower())  # type: ignore[union-attr]
                        if tp_obj is None:
                            raise ValueError(f"Unknown system tense_pattern_name: {ex.get('tense_pattern_name')}")
                        ex_tense_id = tp_obj.id
                    elif ex.get("tense_pattern_id"):
                        tp_obj = tense_by_id.get(str(ex["tense_pattern_id"]))
                        if tp_obj is None:
                            raise ValueError(f"Unknown system tense_pattern_id: {ex['tense_pattern_id']}")
                        ex_tense_id = tp_obj.id

                    db.add(
                        Example(
                            vocabulary_id=vocab.id,
                            source_id=ex_source_id,
                            tense_pattern_id=ex_tense_id,
                            example_en=ex_en,
                            example_id=_clean_text(ex.get("example_id")),
                            notes=_clean_text(ex.get("notes")),
                        )
                    )

            success_rows += 1
        except Exception as exc:
            failed_rows += 1
            errors.append(
                {
                    "row": idx,
                    "word": word,
                    "error_type": "validation_error",
                    "reason": str(exc),
                }
            )

    batch_status = "completed" if failed_rows == 0 else ("completed_with_errors" if success_rows > 0 else "failed")
    batch = ImportBatch(
        user_id=user_id,
        file_name=file_name[:255],
        file_type="json",
        status=batch_status,
        total_rows=total_rows,
        success_rows=success_rows,
        failed_rows=failed_rows,
        error_report={"duplicates_count": duplicates_count, "errors": errors},
        completed_at=datetime.now(timezone.utc),
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return batch
