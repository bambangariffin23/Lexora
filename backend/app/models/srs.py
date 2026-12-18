import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class SrsProgress(Base):
    __tablename__ = "srs_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "vocabulary_id", name="uq_srs_progress_user_vocabulary"),
        CheckConstraint("repetition >= 0", name="ck_srs_progress_repetition_non_negative"),
        CheckConstraint("easiness_factor >= 1.30", name="ck_srs_progress_ef_minimum"),
        CheckConstraint("interval_days >= 1", name="ck_srs_progress_interval_minimum"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    vocabulary_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vocabularies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    repetition: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    easiness_factor: Mapped[float] = mapped_column(Float, nullable=False, default=2.5, server_default=text("2.5"))
    interval_days: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    next_review_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    review_logs: Mapped[list["ReviewLog"]] = relationship(back_populates="srs_progress")


class ReviewLog(Base):
    __tablename__ = "review_logs"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_review_logs_user_idempotency"),
        CheckConstraint("rating IN ('Again', 'Hard', 'Good', 'Easy')", name="ck_review_logs_rating"),
        CheckConstraint("quality IN (0, 3, 4, 5)", name="ck_review_logs_quality"),
        CheckConstraint(
            "response_time_ms IS NULL OR response_time_ms >= 0",
            name="ck_review_logs_response_time_non_negative",
        ),
        CheckConstraint("ef_before >= 1.30 AND ef_after >= 1.30", name="ck_review_logs_ef_minimum"),
        CheckConstraint("interval_before >= 0 AND interval_after >= 1", name="ck_review_logs_interval_bounds"),
        CheckConstraint("repetition_before >= 0 AND repetition_after >= 0", name="ck_review_logs_repetition_bounds"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    srs_progress_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("srs_progress.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    rating: Mapped[str] = mapped_column(String(10), nullable=False)
    quality: Mapped[int] = mapped_column(Integer, nullable=False)
    response_time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    repetition_before: Mapped[int] = mapped_column(Integer, nullable=False)
    repetition_after: Mapped[int] = mapped_column(Integer, nullable=False)
    interval_before: Mapped[int] = mapped_column(Integer, nullable=False)
    interval_after: Mapped[int] = mapped_column(Integer, nullable=False)
    ef_before: Mapped[float] = mapped_column(Float, nullable=False)
    ef_after: Mapped[float] = mapped_column(Float, nullable=False)
    next_review_at_before: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_review_at_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    srs_progress: Mapped["SrsProgress"] = relationship(back_populates="review_logs")
