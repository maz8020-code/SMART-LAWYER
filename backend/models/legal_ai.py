from datetime import date, datetime
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.core.database import Base
from backend.models.core import new_uuid, utcnow


class LegalArticle(Base):
    """Yemeni Legal Library (default YE) with multi-country extensibility (Section 15)."""

    __tablename__ = "legal_articles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    jurisdiction_code: Mapped[str] = mapped_column(String(8), nullable=False, default="YE", index=True)
    legislation_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    legislation_type: Mapped[str] = mapped_column(String(40), nullable=False, default="LAW")
    law_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    issue_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    official_source: Mapped[str | None] = mapped_column(Text, nullable=True)
    article_number: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    article_text: Mapped[str] = mapped_column(Text, nullable=False)
    consolidated_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    amendments_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    legal_status: Mapped[str] = mapped_column(String(24), nullable=False, default="UNVERIFIED", index=True)
    case_type_tags: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EvidenceItem(Base):
    """Evidence Management & Chain of Custody (Section 17)."""

    __tablename__ = "evidence_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    evidence_code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    evidence_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(200), nullable=False)
    received_date: Mapped[date] = mapped_column(Date, nullable=False)
    received_by: Mapped[str] = mapped_column(String(160), nullable=False)
    current_custodian: Mapped[str] = mapped_column(String(160), nullable=False)
    storage_location: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    case_relevance: Mapped[str | None] = mapped_column(Text, nullable=True)
    sha256_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    custody_transfers: Mapped[list["CustodyTransfer"]] = relationship(
        back_populates="evidence", cascade="all, delete-orphan"
    )


class CustodyTransfer(Base):
    __tablename__ = "custody_transfers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    evidence_id: Mapped[str] = mapped_column(ForeignKey("evidence_items.id", ondelete="CASCADE"), nullable=False, index=True)
    from_person: Mapped[str] = mapped_column(String(160), nullable=False)
    to_person: Mapped[str] = mapped_column(String(160), nullable=False)
    purpose: Mapped[str] = mapped_column(String(255), nullable=False)
    location_after: Mapped[str] = mapped_column(String(200), nullable=False)
    transferred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    recorded_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    evidence: Mapped["EvidenceItem"] = relationship(back_populates="custody_transfers")


class Witness(Base):
    """Independent Witness File (Section 18)."""

    __tablename__ = "witnesses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    identification_info: Mapped[str | None] = mapped_column(String(160), nullable=True)
    relation_to_case: Mapped[str] = mapped_column(String(160), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    statements: Mapped[list["RecordedStatement"]] = relationship(
        back_populates="witness", cascade="all, delete-orphan"
    )


class RecordedStatement(Base):
    """Source-anchored statement from minutes/investigations (Sections 12, 13, 18)."""

    __tablename__ = "recorded_statements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    witness_id: Mapped[str | None] = mapped_column(ForeignKey("witnesses.id", ondelete="SET NULL"), nullable=True)
    speaker_name: Mapped[str] = mapped_column(String(160), nullable=False)
    speaker_role: Mapped[str] = mapped_column(String(40), nullable=False)
    source_document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    source_label: Mapped[str] = mapped_column(String(200), nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    paragraph_ref: Mapped[str] = mapped_column(String(32), nullable=False, default="1")
    statement_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    statement_text: Mapped[str] = mapped_column(Text, nullable=False)
    fact_classification: Mapped[str] = mapped_column(String(32), nullable=False, default="ALLEGATION")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    witness: Mapped["Witness | None"] = relationship(back_populates="statements")


class LegalDraft(Base):
    """Legal Memos, Pleadings & Proofreading with Original Preservation (Sections 22 & 27)."""

    __tablename__ = "legal_drafts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    draft_type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    revised_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    cited_sources_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING_LAWYER_REVIEW")
    reviewed_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIAnalysisRun(Base):
    """Persisted MULTI-AI analysis outputs anchored to a case (Section 24)."""

    __tablename__ = "ai_analysis_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    case_id: Mapped[str | None] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), nullable=True, index=True)
    analysis_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False)
    is_external_provider: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    explicit_consent_granted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    result_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class LegalLibraryDocument(Base):
    """Uploaded PDF / scanned image files for Yemeni laws & regulations in the Legal Library."""

    __tablename__ = "legal_library_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    jurisdiction_code: Mapped[str] = mapped_column(String(8), nullable=False, default="YE", index=True)
    law_category: Mapped[str] = mapped_column(String(48), nullable=False, default="CUSTOM", index=True)
    legislation_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    law_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    issue_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    official_source: Mapped[str | None] = mapped_column(Text, nullable=True)
    legal_status: Mapped[str] = mapped_column(String(24), nullable=False, default="UNVERIFIED", index=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    immutable_vault_path: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    file_extension: Mapped[str] = mapped_column(String(16), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    ocr_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    ocr_confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    requires_manual_review: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
