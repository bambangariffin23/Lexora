from datetime import datetime
import uuid

from pydantic import BaseModel, Field


class ImportRowErrorOut(BaseModel):
    row: int
    word: str | None = None
    error_type: str
    reason: str


class ImportBatchReportOut(BaseModel):
    id: uuid.UUID
    file_name: str
    file_type: str
    status: str
    total_rows: int
    success_rows: int
    duplicates_count: int
    failed_rows: int
    errors: list[ImportRowErrorOut] = Field(default_factory=list)
    created_at: datetime
    completed_at: datetime | None
