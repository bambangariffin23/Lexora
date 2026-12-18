import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Meaning(Base):
    __tablename__ = "meanings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    meaning_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    meaning_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    vocabulary_links: Mapped[list["VocabularyMeaning"]] = relationship(
        back_populates="meaning", cascade="all, delete-orphan"
    )


class TensePattern(Base):
    __tablename__ = "tense_patterns"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    pattern: Mapped[str | None] = mapped_column(String(255), nullable=True)


class Vocabulary(Base):
    __tablename__ = "vocabularies"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'archived')", name="ck_vocabularies_status"),
        Index(
            "uq_vocabularies_user_word_pos",
            "user_id",
            text("lower(btrim(word))"),
            text("coalesce(lower(btrim(part_of_speech)), '')"),
            unique=True,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    word: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    part_of_speech: Mapped[str | None] = mapped_column(String(50), nullable=True)
    is_stative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", server_default=text("'active'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    meaning_links: Mapped[list["VocabularyMeaning"]] = relationship(
        back_populates="vocabulary", cascade="all, delete-orphan", order_by="VocabularyMeaning.display_order"
    )
    forms: Mapped[list["VocabularyForm"]] = relationship(back_populates="vocabulary", cascade="all, delete-orphan")
    collocations: Mapped[list["Collocation"]] = relationship(back_populates="vocabulary", cascade="all, delete-orphan")
    examples: Mapped[list["Example"]] = relationship(back_populates="vocabulary", cascade="all, delete-orphan")
    tense_links: Mapped[list["VocabularyTensePattern"]] = relationship(
        back_populates="vocabulary", cascade="all, delete-orphan"
    )
    source_links: Mapped[list["VocabularySource"]] = relationship(  # type: ignore[name-defined]
        back_populates="vocabulary", cascade="all, delete-orphan"
    )
    tag_links: Mapped[list["VocabularyTag"]] = relationship(  # type: ignore[name-defined]
        back_populates="vocabulary", cascade="all, delete-orphan"
    )


class VocabularyMeaning(Base):
    __tablename__ = "vocabulary_meanings"

    vocabulary_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vocabularies.id", ondelete="CASCADE"), primary_key=True
    )
    meaning_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("meanings.id", ondelete="CASCADE"), primary_key=True
    )
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))

    vocabulary: Mapped["Vocabulary"] = relationship(back_populates="meaning_links")
    meaning: Mapped["Meaning"] = relationship(back_populates="vocabulary_links")


class VocabularyForm(Base):
    __tablename__ = "vocabulary_forms"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    vocabulary_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vocabularies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    form_type: Mapped[str] = mapped_column(String(20), nullable=False)
    form_value: Mapped[str] = mapped_column(String(255), nullable=False)

    vocabulary: Mapped["Vocabulary"] = relationship(back_populates="forms")


class Collocation(Base):
    __tablename__ = "collocations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    vocabulary_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vocabularies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    phrase: Mapped[str] = mapped_column(String(255), nullable=False)
    meaning: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    vocabulary: Mapped["Vocabulary"] = relationship(back_populates="collocations")


class Example(Base):
    __tablename__ = "examples"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    vocabulary_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vocabularies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    tense_pattern_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tense_patterns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    example_en: Mapped[str] = mapped_column(Text, nullable=False)
    example_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    vocabulary: Mapped["Vocabulary"] = relationship(back_populates="examples")


class VocabularyTensePattern(Base):
    __tablename__ = "vocabulary_tense_patterns"

    vocabulary_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vocabularies.id", ondelete="CASCADE"), primary_key=True
    )
    tense_pattern_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tense_patterns.id", ondelete="CASCADE"), primary_key=True
    )

    vocabulary: Mapped["Vocabulary"] = relationship(back_populates="tense_links")
