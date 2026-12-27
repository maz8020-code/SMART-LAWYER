from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, Field, model_validator


class ClientCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    national_id_or_passport: str | None = Field(default=None, max_length=64)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=160)
    address: str | None = None
    client_type: Literal["INDIVIDUAL", "COMPANY", "INSTITUTION"] = "INDIVIDUAL"
    legal_representative_name: str | None = None
    legal_representative_contact: str | None = None
    notes: str | None = None
    file_opened_date: date | None = None
    relationship_status: Literal["ACTIVE", "INACTIVE", "ARCHIVED", "TERMINATED"] = "ACTIVE"


class ClientUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    legal_representative_name: str | None = None
    legal_representative_contact: str | None = None
    notes: str | None = None
    relationship_status: Literal["ACTIVE", "INACTIVE", "ARCHIVED", "TERMINATED"] | None = None


class CaseCreateRequest(BaseModel):
    case_number: str = Field(min_length=2, max_length=64)
    court_case_number: str | None = None
    title: str = Field(min_length=3, max_length=255)
    case_type: str = Field(min_length=2, max_length=80)
    legal_category: str = Field(min_length=2, max_length=80)
    court_name: str = Field(min_length=2, max_length=160)
    circuit_name: str | None = None
    judge_name: str | None = None
    parties: list[str] = Field(default_factory=list)
    client_id: str
    lead_lawyer_id: str
    opponent_name: str | None = None
    filing_date: date | None = None
    status: Literal[
        "NEW", "UNDER_STUDY", "IN_PLEADING", "POSTPONED", "RESERVED_FOR_JUDGMENT",
        "JUDGMENT_ISSUED", "APPEAL", "CASSATION", "CLOSED", "ARCHIVED",
    ] = "NEW"
    notes: str | None = None
    confidentiality_level: Literal["NORMAL", "CONFIDENTIAL", "STRICTLY_CONFIDENTIAL"] = "NORMAL"


class CaseUpdateRequest(BaseModel):
    expected_updated_at: datetime | None = None
    title: str | None = None
    court_case_number: str | None = None
    court_name: str | None = None
    circuit_name: str | None = None
    judge_name: str | None = None
    parties: list[str] | None = None
    lead_lawyer_id: str | None = None
    opponent_name: str | None = None
    status: Literal[
        "NEW", "UNDER_STUDY", "IN_PLEADING", "POSTPONED", "RESERVED_FOR_JUDGMENT",
        "JUDGMENT_ISSUED", "APPEAL", "CASSATION", "CLOSED", "ARCHIVED",
    ] | None = None
    notes: str | None = None
    confidentiality_level: Literal["NORMAL", "CONFIDENTIAL", "STRICTLY_CONFIDENTIAL"] | None = None


class SessionCreateRequest(BaseModel):
    case_id: str
    session_date: date
    session_time: str | None = None
    court_name: str | None = None
    circuit_name: str | None = None
    judge_name: str | None = None
    status: Literal["SCHEDULED", "HELD", "POSTPONED", "CANCELLED"] = "SCHEDULED"
    decision_summary: str | None = None
    follow_up_notes: str | None = None
    next_session_date: date | None = None


class TaskCreateRequest(BaseModel):
    case_id: str | None = None
    title: str = Field(min_length=2, max_length=200)
    description: str | None = None
    assigned_to_id: str
    due_date: date
    priority: Literal["LOW", "MEDIUM", "HIGH", "URGENT"] = "MEDIUM"
    is_legal_deadline: bool = False
    legal_basis_text: str | None = None
    deadline_start_event: str | None = None
    holiday_rules_note: str | None = None

    @model_validator(mode="after")
    def _validate_legal_deadline(self):
        if self.is_legal_deadline:
            if not (self.legal_basis_text and self.legal_basis_text.strip()):
                raise ValueError("يجب تحديد النص القانوني النافذ قبل تسجيل موعد قانوني.")
            if not (self.deadline_start_event and self.deadline_start_event.strip()):
                raise ValueError("يجب تحديد نقطة بداية احتساب المدة القانونية.")
            if not (self.holiday_rules_note and self.holiday_rules_note.strip()):
                raise ValueError("يجب توضيح قواعد العطل والإجازات والاستثناءات ذات الصلة.")
        return self


class TaskUpdateRequest(BaseModel):
    status: Literal["PENDING", "IN_PROGRESS", "COMPLETED", "CANCELLED"] | None = None
    priority: Literal["LOW", "MEDIUM", "HIGH", "URGENT"] | None = None
    due_date: date | None = None
    description: str | None = None


class ContractCreateRequest(BaseModel):
    client_id: str
    case_id: str | None = None
    record_type: Literal["CONTRACT", "POWER_OF_ATTORNEY"] = "CONTRACT"
    title: str = Field(min_length=2, max_length=255)
    category: str | None = None
    parties: list[str] = Field(default_factory=list)
    start_date: date
    expiry_date: date | None = None
    obligations_text: str | None = None
    terms_text: str | None = None
    alert_days_before_expiry: int = Field(default=30, ge=1, le=365)


class StaffProfileUpsertRequest(BaseModel):
    job_title: str = Field(min_length=2, max_length=120)
    specialization: str | None = None
    bar_registration_no: str | None = None
    max_active_cases: int | None = Field(default=None, ge=1, le=500)
    notes: str | None = None
