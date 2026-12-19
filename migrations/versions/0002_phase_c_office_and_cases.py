"""Phase C Tables: clients, cases, court_sessions, tasks, contracts_and_poas, staff_profiles

Revision ID: 0002_phase_c_office_and_cases
Revises: 0001_phase_b_core
Create Date: 2026-12-19
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_phase_c_office_and_cases"
down_revision = "0001_phase_b_core"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "clients",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("normalized_name", sa.String(200), nullable=False),
        sa.Column("national_id_or_passport", sa.String(64), unique=True, nullable=True),
        sa.Column("phone", sa.String(40), nullable=True),
        sa.Column("email", sa.String(160), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("client_type", sa.String(24), nullable=False, server_default="INDIVIDUAL"),
        sa.Column("legal_representative_name", sa.String(160), nullable=True),
        sa.Column("legal_representative_contact", sa.String(120), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("file_opened_date", sa.Date(), nullable=False),
        sa.Column("relationship_status", sa.String(24), nullable=False, server_default="ACTIVE"),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_clients_full_name", "clients", ["full_name"])
    op.create_index("ix_clients_normalized_name", "clients", ["normalized_name"])

    op.create_table(
        "cases",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_number", sa.String(64), unique=True, nullable=False),
        sa.Column("court_case_number", sa.String(64), nullable=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("case_type", sa.String(80), nullable=False),
        sa.Column("legal_category", sa.String(80), nullable=False),
        sa.Column("court_name", sa.String(160), nullable=False),
        sa.Column("circuit_name", sa.String(120), nullable=True),
        sa.Column("judge_name", sa.String(120), nullable=True),
        sa.Column("parties_json", sa.Text(), nullable=True),
        sa.Column("client_id", sa.String(36), sa.ForeignKey("clients.id"), nullable=False),
        sa.Column("lead_lawyer_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("opponent_name", sa.String(255), nullable=True),
        sa.Column("filing_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="NEW"),
        sa.Column("last_session_date", sa.Date(), nullable=True),
        sa.Column("next_session_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("confidentiality_level", sa.String(24), nullable=False, server_default="NORMAL"),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_cases_case_number", "cases", ["case_number"])
    op.create_index("ix_cases_status", "cases", ["status"])

    op.create_table(
        "court_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("session_time", sa.String(16), nullable=True),
        sa.Column("court_name", sa.String(160), nullable=True),
        sa.Column("circuit_name", sa.String(120), nullable=True),
        sa.Column("judge_name", sa.String(120), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="SCHEDULED"),
        sa.Column("decision_summary", sa.Text(), nullable=True),
        sa.Column("follow_up_notes", sa.Text(), nullable=True),
        sa.Column("next_session_date", sa.Date(), nullable=True),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "tasks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("assigned_to_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("priority", sa.String(16), nullable=False, server_default="MEDIUM"),
        sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"),
        sa.Column("is_legal_deadline", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("legal_basis_text", sa.Text(), nullable=True),
        sa.Column("deadline_start_event", sa.String(255), nullable=True),
        sa.Column("holiday_rules_note", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "contracts_and_poas",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("client_id", sa.String(36), sa.ForeignKey("clients.id"), nullable=False),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="SET NULL"), nullable=True),
        sa.Column("record_type", sa.String(24), nullable=False, server_default="CONTRACT"),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("category", sa.String(80), nullable=True),
        sa.Column("parties_json", sa.Text(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("obligations_text", sa.Text(), nullable=True),
        sa.Column("terms_text", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("alert_days_before_expiry", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "staff_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("job_title", sa.String(120), nullable=False),
        sa.Column("specialization", sa.String(160), nullable=True),
        sa.Column("bar_registration_no", sa.String(64), nullable=True),
        sa.Column("max_active_cases", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("staff_profiles")
    op.drop_table("contracts_and_poas")
    op.drop_table("tasks")
    op.drop_table("court_sessions")
    op.drop_table("cases")
    op.drop_table("clients")
