from datetime import date, datetime
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.core.database import Base
from backend.models.core import new_uuid, utcnow

CASE_STATUSES = (
    "NEW",
    "UNDER_STUDY",
    "IN_PLEADING",
    "POSTPONED",
    "RESERVED_FOR_JUDGMENT",
    "JUDGMENT_ISSUED",
    "APPEAL",
    "CASSATION",
    "CLOSED",
    "ARCHIVED",
)

CLIENT_TYPES = ("INDIVIDUAL", "COMPANY", "INSTITUTION")
CLIENT_REL_STATUSES = ("ACTIVE", "INACTIVE", "ARCHIVED", "TERMINATED")
CONFIDENTIALITY_LEVELS = ("NORMAL", "CONFIDENTIAL", "STRICTLY_CONFIDENTIAL")
SESSION_STATUSES = ("SCHEDULED", "HELD", "POSTPONED", "CANCELLED")
TASK_STATUSES = ("PENDING", "IN_PROGRESS", "COMPLETED", "CANCELLED")
TASK_PRIORITIES = ("LOW", "MEDIUM", "HIGH", "URGENT")
CONTRACT_TYPES = ("CONTRACT", "POWER_OF_ATTORNEY")
CONTRACT_STATUSES = ("ACTIVE", "EXPIRED", "REVOKED")


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    normalized_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    national_id_or_passport: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    client_type: Mapped[str] = mapped_column(String(24), nullable=False, default="INDIVIDUAL")
    legal_representative_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    legal_representative_contact: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_opened_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    relationship_status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE")
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    cases: Mapped[list["Case"]] = relationship(back_populates="client")
    contracts: Mapped[list["ContractOrPOA"]] = relationship(back_populates="client")


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    case_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    court_case_number: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    case_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    legal_category: Mapped[str] = mapped_column(String(80), nullable=False)
    court_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    circuit_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    judge_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    parties_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), nullable=False, index=True)
    lead_lawyer_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    opponent_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    filing_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="NEW", index=True)
    last_session_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    next_session_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidentiality_level: Mapped[str] = mapped_column(String(24), nullable=False, default="NORMAL")
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    client: Mapped["Client"] = relationship(back_populates="cases")
    sessions: Mapped[list["CourtSession"]] = relationship(back_populates="case", cascade="all, delete-orphan")
    tasks: Mapped[list["Task"]] = relationship(back_populates="case")


class CourtSession(Base):
    __tablename__ = "court_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    session_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    session_time: Mapped[str | None] = mapped_column(String(16), nullable=True)
    court_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    circuit_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    judge_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="SCHEDULED")
    decision_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    follow_up_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_session_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    case: Mapped["Case"] = relationship(back_populates="sessions")


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    case_id: Mapped[str | None] = mapped_column(ForeignKey("cases.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_to_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="MEDIUM")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING", index=True)

    # Legal deadline guardrails (Section 26)
    is_legal_deadline: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    legal_basis_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    deadline_start_event: Mapped[str | None] = mapped_column(String(255), nullable=True)
    holiday_rules_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    case: Mapped["Case | None"] = relationship(back_populates="tasks")


class ContractOrPOA(Base):
    __tablename__ = "contracts_and_poas"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), nullable=False, index=True)
    case_id: Mapped[str | None] = mapped_column(ForeignKey("cases.id", ondelete="SET NULL"), nullable=True)
    record_type: Mapped[str] = mapped_column(String(24), nullable=False, default="CONTRACT", index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    parties_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    obligations_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    terms_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    alert_days_before_expiry: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    client: Mapped["Client"] = relationship(back_populates="contracts")


class StaffProfile(Base):
    """Non-financial lawyer/staff operational profile (Section 29)."""

    __tablename__ = "staff_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    job_title: Mapped[str] = mapped_column(String(120), nullable=False)
    specialization: Mapped[str | None] = mapped_column(String(160), nullable=True)
    bar_registration_no: Mapped[str | None] = mapped_column(String(64), nullable=True)
    max_active_cases: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
