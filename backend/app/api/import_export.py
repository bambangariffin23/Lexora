import csv
from datetime import datetime, timezone
import io

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_csrf
from app.api.vocabularies import _serialize_vocabularies
from app.core.database import get_db
from app.models.imports import ImportBatch
from app.models.user import User, UserSession
from app.repositories.source_repository import list_user_sources, list_user_tags
from app.repositories.vocabulary_repository import list_user_vocabularies
from app.schemas.imports import ImportBatchReportOut, ImportRowErrorOut
from app.services.import_export_service import (
    import_vocabularies_csv,
    import_vocabularies_json,
    sanitize_csv_cell,
)

router = APIRouter(prefix="/import-export", tags=["import & export"])


def _serialize_batch(batch: ImportBatch) -> ImportBatchReportOut:
    report = batch.error_report if isinstance(batch.error_report, dict) else {}
    raw_errors = report.get("errors", [])
    return ImportBatchReportOut(
        id=batch.id,
        file_name=batch.file_name,
        file_type=batch.file_type,
        status=batch.status,
        total_rows=batch.total_rows,
        success_rows=batch.success_rows,
        duplicates_count=int(report.get("duplicates_count", 0)),
        failed_rows=batch.failed_rows,
        errors=[ImportRowErrorOut(**err) for err in raw_errors],
        created_at=batch.created_at,
        completed_at=batch.completed_at,
    )


@router.post("/import/csv", response_model=ImportBatchReportOut, status_code=status.HTTP_201_CREATED)
async def upload_csv_import(
    file: UploadFile = File(...),
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ImportBatchReportOut:
    file_name = (file.filename or "import.csv").strip()
    if not file_name.lower().endswith(".csv"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File must have a .csv extension")
    raw_bytes = await file.read()
    batch = import_vocabularies_csv(
        db,
        user_id=session.user_id,
        file_name=file_name,
        raw_bytes=raw_bytes,
    )
    return _serialize_batch(batch)


@router.post("/import/json", response_model=ImportBatchReportOut, status_code=status.HTTP_201_CREATED)
async def upload_json_import(
    file: UploadFile = File(...),
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ImportBatchReportOut:
    file_name = (file.filename or "import.json").strip()
    if not file_name.lower().endswith(".json"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File must have a .json extension")
    raw_bytes = await file.read()
    batch = import_vocabularies_json(
        db,
        user_id=session.user_id,
        file_name=file_name,
        raw_bytes=raw_bytes,
    )
    return _serialize_batch(batch)


@router.get("/batches", response_model=list[ImportBatchReportOut])
def list_import_batches(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ImportBatchReportOut]:
    rows = (
        db.execute(
            select(ImportBatch)
            .where(ImportBatch.user_id == current_user.id)
            .order_by(ImportBatch.created_at.desc())
            .limit(30)
        )
        .scalars()
        .all()
    )
    return [_serialize_batch(b) for b in rows]


@router.get("/export.csv")
def export_csv(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export current user's vocabularies as UTF-8 CSV protected against formula injection."""
    vocabs = _serialize_vocabularies(db, list_user_vocabularies(db, current_user.id))
    user_sources = {s.id: s for s in list_user_sources(db, current_user.id)}

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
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
        ]
    )

    for v in vocabs:
        forms_map: dict[str, list[str]] = {}
        for f in v.forms:
            forms_map.setdefault(f.form_type.upper(), []).append(f.form_value)
        first_meaning = v.meanings[0] if v.meanings else None
        first_colloc = v.collocations[0] if v.collocations else None
        first_ex = v.examples[0] if v.examples else None
        first_src_summary = v.sources[0] if v.sources else None
        first_src_full = user_sources.get(first_src_summary.id) if first_src_summary else None
        first_tense = v.tense_patterns[0] if v.tense_patterns else None

        writer.writerow(
            [
                sanitize_csv_cell(v.word),
                sanitize_csv_cell(v.part_of_speech or ""),
                sanitize_csv_cell(first_meaning.meaning_en if first_meaning else ""),
                sanitize_csv_cell(first_meaning.meaning_id if first_meaning else ""),
                sanitize_csv_cell(";".join(forms_map.get("V1", []))),
                sanitize_csv_cell(";".join(forms_map.get("V2", []))),
                sanitize_csv_cell(";".join(forms_map.get("V3", []))),
                sanitize_csv_cell(";".join(forms_map.get("V-ING", forms_map.get("V_ING", [])))),
                "true" if v.is_stative else "false",
                sanitize_csv_cell(first_colloc.phrase if first_colloc else ""),
                sanitize_csv_cell(first_colloc.meaning if first_colloc else ""),
                sanitize_csv_cell(first_ex.example_en if first_ex else ""),
                sanitize_csv_cell(first_ex.example_id if first_ex else ""),
                sanitize_csv_cell(
                    (first_ex.tense_pattern_name if first_ex and first_ex.tense_pattern_name else None)
                    or (first_tense.name if first_tense else "")
                ),
                sanitize_csv_cell(
                    (first_ex.source_title if first_ex and first_ex.source_title else None)
                    or (first_src_summary.title if first_src_summary else "")
                ),
                sanitize_csv_cell(first_src_summary.source_type if first_src_summary else ""),
                sanitize_csv_cell(first_src_full.url if first_src_full else ""),
                sanitize_csv_cell(v.status),
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="lexora_vocabularies.csv"'},
    )


@router.get("/export.json")
def export_json(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Export structured portable JSON for current user (excludes auth secrets & system ownership)."""
    vocabs = _serialize_vocabularies(db, list_user_vocabularies(db, current_user.id))
    sources = list_user_sources(db, current_user.id)
    tags = list_user_tags(db, current_user.id)

    payload = {
        "schema_version": "1.0",
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "user": {
            "timezone": current_user.settings.timezone if current_user.settings else "UTC",
            "default_daily_new_word_goal": (
                current_user.settings.default_daily_new_word_goal if current_user.settings else 10
            ),
        },
        "tags": [{"name": t.name} for t in tags],
        "sources": [
            {
                "title": s.title,
                "source_type": s.source_type,
                "url": s.url,
                "description": s.description,
                "notes": s.notes,
                "tags": [st.tag.name for st in s.source_tags],
            }
            for s in sources
        ],
        "vocabularies": [
            {
                "word": v.word,
                "part_of_speech": v.part_of_speech,
                "is_stative": v.is_stative,
                "status": v.status,
                "meanings": [
                    {
                        "meaning_en": m.meaning_en,
                        "meaning_id": m.meaning_id,
                        "is_system": m.is_system,
                    }
                    for m in v.meanings
                ],
                "forms": [{"form_type": f.form_type, "form_value": f.form_value} for f in v.forms],
                "collocations": [
                    {"phrase": c.phrase, "meaning": c.meaning, "notes": c.notes} for c in v.collocations
                ],
                "examples": [
                    {
                        "example_en": ex.example_en,
                        "example_id": ex.example_id,
                        "notes": ex.notes,
                        "source_title": ex.source_title,
                        "tense_pattern_name": ex.tense_pattern_name,
                    }
                    for ex in v.examples
                ],
                "sources": [{"title": s.title, "source_type": s.source_type} for s in v.sources],
                "tags": [t.name for t in v.tags],
                "tense_patterns": [tp.name for tp in v.tense_patterns],
            }
            for v in vocabs
        ],
    }

    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": 'attachment; filename="lexora_import_export.json"'},
    )
