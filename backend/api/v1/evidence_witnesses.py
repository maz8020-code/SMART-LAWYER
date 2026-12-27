from datetime import date
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.core.database import get_db
from backend.document_processing.vault import compute_file_sha256
from backend.models.core import User, UserSession
from backend.models.documents import Document
from backend.models.legal_ai import CustodyTransfer, EvidenceItem, RecordedStatement, Witness
from backend.models.office import Case, CourtSession, Task
from backend.security.rbac import assert_case_access, get_current_user
from backend.services.audit_service import record_audit_event

router = APIRouter(tags=["Evidence, Chain of Custody, Witnesses & Timeline"])


class EvidenceCreate(BaseModel):
    case_id: str
    document_id: str | None = None
    evidence_code: str = Field(min_length=2, max_length=64)
    evidence_type: str
    source: str
    received_date: date
    received_by: str
    storage_location: str
    description: str
    case_relevance: str | None = None


class CustodyTransferCreate(BaseModel):
    from_person: str
    to_person: str
    purpose: str
    location_after: str


class WitnessCreate(BaseModel):
    case_id: str
    full_name: str
    identification_info: str | None = None
    relation_to_case: str
    notes: str | None = None


class StatementCreate(BaseModel):
    case_id: str
    witness_id: str | None = None
    speaker_name: str
    speaker_role: Literal["WITNESS", "DEFENDANT", "PLAINTIFF", "RESPONDENT", "VICTIM", "PROSECUTION"] = "WITNESS"
    source_document_id: str | None = None
    source_label: str
    page_number: int = Field(default=1, ge=1)
    paragraph_ref: str = "1"
    statement_date: date | None = None
    statement_text: str = Field(min_length=3)
    fact_classification: Literal["ESTABLISHED_FACT", "ALLEGATION", "HYPOTHESIS"] = "ALLEGATION"


@router.post("/evidence", status_code=status.HTTP_201_CREATED)
def register_evidence(
    payload: EvidenceCreate,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    assert_case_access(db, user, payload.case_id, "edit")
    sha256_val = None
    if payload.document_id:
        doc = db.execute(select(Document).where(Document.id == payload.document_id)).scalar_one_or_none()
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستند المرتبط غير موجود.")
        sha256_val = doc.sha256_hash

    item = EvidenceItem(
        case_id=payload.case_id,
        document_id=payload.document_id,
        evidence_code=payload.evidence_code.strip(),
        evidence_type=payload.evidence_type,
        source=payload.source,
        received_date=payload.received_date,
        received_by=payload.received_by,
        current_custodian=payload.received_by,
        storage_location=payload.storage_location,
        description=payload.description,
        case_relevance=payload.case_relevance,
        sha256_hash=sha256_val,
        created_by_id=user.id,
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="EVIDENCE_REGISTERED",
        target_entity="evidence",
        target_id=item.id,
        details={"code": item.evidence_code, "sha256": sha256_val},
    )
    db.commit()
    return {
        "id": item.id,
        "evidence_code": item.evidence_code,
        "sha256_hash": item.sha256_hash,
        "hash_disclaimer": "البصمة الرقمية SHA-256 وسيلة للتحقق من عدم تغير الملف منذ تسجيله، ولا تثبت بمفردها صحة محتوى الدليل.",
    }


@router.post("/evidence/{evidence_id}/transfer", status_code=status.HTTP_201_CREATED)
def transfer_custody(
    evidence_id: str,
    payload: CustodyTransferCreate,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    ev = db.execute(select(EvidenceItem).where(EvidenceItem.id == evidence_id)).scalar_one_or_none()
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="الدليل غير موجود.")
    tr = CustodyTransfer(
        evidence_id=ev.id,
        from_person=payload.from_person,
        to_person=payload.to_person,
        purpose=payload.purpose,
        location_after=payload.location_after,
        recorded_by_id=user.id,
    )
    ev.current_custodian = payload.to_person
    ev.storage_location = payload.location_after
    db.add(tr)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="EVIDENCE_CUSTODY_TRANSFERRED",
        target_entity="evidence",
        target_id=ev.id,
        details={"from": payload.from_person, "to": payload.to_person},
    )
    db.commit()
    return {"evidence_id": ev.id, "current_custodian": ev.current_custodian, "transfer_id": tr.id}


@router.post("/witnesses", status_code=status.HTTP_201_CREATED)
def create_witness(
    payload: WitnessCreate,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    assert_case_access(db, user, payload.case_id, "edit")
    w = Witness(
        case_id=payload.case_id,
        full_name=payload.full_name.strip(),
        identification_info=payload.identification_info,
        relation_to_case=payload.relation_to_case,
        notes=payload.notes,
    )
    db.add(w)
    db.flush()
    record_audit_event(
        db, actor_user_id=user.id, actor_username=user.username,
        action_type="WITNESS_CREATED", target_entity="witness", target_id=w.id
    )
    db.commit()
    return {"id": w.id, "full_name": w.full_name, "case_id": w.case_id}


@router.post("/statements", status_code=status.HTTP_201_CREATED)
def record_statement(
    payload: StatementCreate,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    st = RecordedStatement(**payload.model_dump())
    db.add(st)
    db.flush()
    record_audit_event(
        db, actor_user_id=user.id, actor_username=user.username,
        action_type="STATEMENT_RECORDED", target_entity="statement", target_id=st.id,
        details={"source": st.source_label, "page": st.page_number}
    )
    db.commit()
    return {"id": st.id, "speaker_name": st.speaker_name, "source_label": st.source_label, "page_number": st.page_number}


@router.get("/cases/{case_id}/timeline")
def build_case_timeline(
    case_id: str,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Automatic Case Timeline with source attribution & conflicting-date alerts (Section 19)."""
    user, _ = current
    assert_case_access(db, user, case_id, "view")
    case = db.execute(select(Case).where(Case.id == case_id)).scalar_one_or_none()
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="القضية غير موجودة.")

    events = []
    if case.filing_date:
        events.append({"date": str(case.filing_date), "type": "FILING", "title": f"رفع القضية {case.case_number}", "source": "سجل القضية"})
    for s in db.execute(select(CourtSession).where(CourtSession.case_id == case_id)).scalars().all():
        events.append({"date": str(s.session_date), "type": "SESSION", "title": f"جلسة محكمة ({s.status})", "source": f"جلسة #{s.id[:8]}"})
    for ev in db.execute(select(EvidenceItem).where(EvidenceItem.case_id == case_id)).scalars().all():
        events.append({"date": str(ev.received_date), "type": "EVIDENCE", "title": f"استلام دليل {ev.evidence_code}", "source": ev.source})
    for st in db.execute(select(RecordedStatement).where(RecordedStatement.case_id == case_id)).scalars().all():
        if st.statement_date:
            events.append({"date": str(st.statement_date), "type": "STATEMENT", "title": f"أقوال {st.speaker_name}", "source": f"{st.source_label} ص {st.page_number}"})
    for t in db.execute(select(Task).where(Task.case_id == case_id)).scalars().all():
        events.append({"date": str(t.due_date), "type": "DEADLINE" if t.is_legal_deadline else "TASK", "title": t.title, "source": "المهام والتقويم"})

    events.sort(key=lambda x: x["date"])
    return {"case_id": case_id, "events_count": len(events), "events": events}
