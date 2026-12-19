"""Phase D Tables: documents (immutable originals + OCR) and document_derivatives

Revision ID: 0003_phase_d_documents_ocr
Revises: 0002_phase_c_office_and_cases
Create Date: 2026-12-19
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_phase_d_documents_ocr"
down_revision = "0002_phase_c_office_and_cases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="SET NULL"), nullable=True),
        sa.Column("client_id", sa.String(36), sa.ForeignKey("clients.id", ondelete="SET NULL"), nullable=True),
        sa.Column("doc_category", sa.String(64), nullable=False),
        sa.Column("document_date", sa.Date(), nullable=True),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("immutable_vault_path", sa.Text(), nullable=False, unique=True),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("file_extension", sa.String(16), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256_hash", sa.String(64), nullable=False),
        sa.Column("keywords", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("ocr_status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("ocr_text", sa.Text(), nullable=True),
        sa.Column("ocr_confidence_score", sa.Float(), nullable=True),
        sa.Column("requires_manual_review", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("extracted_entities_json", sa.Text(), nullable=True),
        sa.Column("source_device", sa.String(120), nullable=True),
        sa.Column("uploaded_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_documents_case_id", "documents", ["case_id"])
    op.create_index("ix_documents_sha256_hash", "documents", ["sha256_hash"])

    op.create_table(
        "document_derivatives",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("derivative_type", sa.String(48), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("sha256_hash", sa.String(64), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("document_derivatives")
    op.drop_table("documents")
