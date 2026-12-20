"""Phase F Table: backup_records (AES-256-GCM encrypted local backups & restore verification)

Revision ID: 0005_phase_f_backups
Revises: 0004_phase_e_legal_ai
Create Date: 2026-12-20
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_phase_f_backups"
down_revision = "0004_phase_e_legal_ai"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "backup_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("backup_type", sa.String(24), nullable=False, server_default="MANUAL"),
        sa.Column("destination_path", sa.Text(), nullable=False),
        sa.Column("archive_filename", sa.String(255), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("sha256_hash", sa.String(64), nullable=True),
        sa.Column("encryption_algorithm", sa.String(32), nullable=False, server_default="AES-256-GCM"),
        sa.Column("status", sa.String(24), nullable=False, server_default="COMPLETED"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("verified_restore_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("backup_records")
