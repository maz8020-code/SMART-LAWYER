"""Phase E Tables: legal_articles, evidence_items, custody_transfers, witnesses, recorded_statements, legal_drafts, ai_analysis_runs

Revision ID: 0004_phase_e_legal_ai
Revises: 0003_phase_d_documents_ocr
Create Date: 2026-12-19
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_phase_e_legal_ai"
down_revision = "0003_phase_d_documents_ocr"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "legal_articles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("jurisdiction_code", sa.String(8), nullable=False, server_default="YE"),
        sa.Column("legislation_name", sa.String(255), nullable=False),
        sa.Column("legislation_type", sa.String(40), nullable=False, server_default="LAW"),
        sa.Column("law_number", sa.String(64), nullable=True),
        sa.Column("issue_year", sa.Integer(), nullable=True),
        sa.Column("publication_date", sa.Date(), nullable=True),
        sa.Column("effective_date", sa.Date(), nullable=True),
        sa.Column("official_source", sa.Text(), nullable=True),
        sa.Column("article_number", sa.String(32), nullable=False),
        sa.Column("article_text", sa.Text(), nullable=False),
        sa.Column("consolidated_text", sa.Text(), nullable=True),
        sa.Column("amendments_note", sa.Text(), nullable=True),
        sa.Column("legal_status", sa.String(24), nullable=False, server_default="UNVERIFIED"),
        sa.Column("case_type_tags", sa.String(255), nullable=True),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "evidence_items",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("evidence_code", sa.String(64), nullable=False, unique=True),
        sa.Column("evidence_type", sa.String(64), nullable=False),
        sa.Column("source", sa.String(200), nullable=False),
        sa.Column("received_date", sa.Date(), nullable=False),
        sa.Column("received_by", sa.String(160), nullable=False),
        sa.Column("current_custodian", sa.String(160), nullable=False),
        sa.Column("storage_location", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("case_relevance", sa.Text(), nullable=True),
        sa.Column("sha256_hash", sa.String(64), nullable=True),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "custody_transfers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("evidence_id", sa.String(36), sa.ForeignKey("evidence_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_person", sa.String(160), nullable=False),
        sa.Column("to_person", sa.String(160), nullable=False),
        sa.Column("purpose", sa.String(255), nullable=False),
        sa.Column("location_after", sa.String(200), nullable=False),
        sa.Column("transferred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    )
    op.create_table(
        "witnesses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("full_name", sa.String(160), nullable=False),
        sa.Column("identification_info", sa.String(160), nullable=True),
        sa.Column("relation_to_case", sa.String(160), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "recorded_statements",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("witness_id", sa.String(36), sa.ForeignKey("witnesses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("speaker_name", sa.String(160), nullable=False),
        sa.Column("speaker_role", sa.String(40), nullable=False),
        sa.Column("source_document_id", sa.String(36), sa.ForeignKey("documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_label", sa.String(200), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("paragraph_ref", sa.String(32), nullable=False, server_default="1"),
        sa.Column("statement_date", sa.Date(), nullable=True),
        sa.Column("statement_text", sa.Text(), nullable=False),
        sa.Column("fact_classification", sa.String(32), nullable=False, server_default="ALLEGATION"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "legal_drafts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("draft_type", sa.String(48), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("original_text", sa.Text(), nullable=False),
        sa.Column("revised_text", sa.Text(), nullable=True),
        sa.Column("cited_sources_json", sa.Text(), nullable=True),
        sa.Column("review_status", sa.String(32), nullable=False, server_default="PENDING_LAWYER_REVIEW"),
        sa.Column("reviewed_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "ai_analysis_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=True),
        sa.Column("analysis_type", sa.String(48), nullable=False),
        sa.Column("provider_id", sa.String(64), nullable=False),
        sa.Column("is_external_provider", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("explicit_consent_granted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("result_json", sa.Text(), nullable=False),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    for tbl in ("ai_analysis_runs", "legal_drafts", "recorded_statements", "witnesses", "custody_transfers", "evidence_items", "legal_articles"):
        op.drop_table(tbl)
