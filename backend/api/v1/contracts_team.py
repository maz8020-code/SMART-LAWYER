from datetime import date, timedelta
import json
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from backend.core.database import get_db
from backend.models.core import User, UserSession
from backend.models.office import Case, Client, ContractOrPOA, CourtSession, StaffProfile, Task
from backend.schemas.office import ContractCreateRequest, StaffProfileUpsertRequest
from backend.security.rbac import assert_case_access, get_allowed_case_ids, get_current_user, require_permission
from backend.services.audit_service import record_audit_event

router = APIRouter(tags=["Contracts, POAs & Office Team (Non-Financial)"])


def _serialize_contract(c: ContractOrPOA) -> dict:
    today = date.today()
    days_left = (c.expiry_date - today).days if c.expiry_date else None
    expiring_soon = bool(
        c.status == "ACTIVE"
        and days_left is not None
        and 0 <= days_left <= c.alert_days_before_expiry
    )
    return {
        "id": c.id,
        "client_id": c.client_id,
        "case_id": c.case_id,
        "record_type": c.record_type,
        "title": c.title,
        "category": c.category,
        "parties": json.loads(c.parties_json) if c.parties_json else [],
        "start_date": c.start_date,
        "expiry_date": c.expiry_date,
        "days_until_expiry": days_left,
        "expiring_soon": expiring_soon,
        "obligations_text": c.obligations_text,
        "terms_text": c.terms_text,
        "status": c.status,
        "alert_days_before_expiry": c.alert_days_before_expiry,
    }


@router.post("/contracts", status_code=status.HTTP_201_CREATED)
def create_contract_or_poa(
    payload: ContractCreateRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code in ("read_only", "legal_researcher"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ليس لديك صلاحية تسجيل العقود أو الوكالات.")
    if not db.execute(select(Client).where(Client.id == payload.client_id)).scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="الموكل غير موجود.")
    if payload.case_id:
        assert_case_access(db, user, payload.case_id, "edit")

    rec = ContractOrPOA(
        client_id=payload.client_id,
        case_id=payload.case_id,
        record_type=payload.record_type,
        title=payload.title.strip(),
        category=payload.category,
        parties_json=json.dumps(payload.parties, ensure_ascii=False),
        start_date=payload.start_date,
        expiry_date=payload.expiry_date,
        obligations_text=payload.obligations_text,
        terms_text=payload.terms_text,
        alert_days_before_expiry=payload.alert_days_before_expiry,
        status="ACTIVE",
        created_by_id=user.id,
    )
    db.add(rec)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="CONTRACT_OR_POA_CREATED",
        target_entity="contract_or_poa",
        target_id=rec.id,
        details={"record_type": rec.record_type, "title": rec.title},
    )
    db.commit()
    db.refresh(rec)
    return _serialize_contract(rec)


@router.get("/contracts")
def list_contracts_or_poas(
    q: str | None = Query(default=None),
    client_id: str | None = None,
    record_type: str | None = None,
    expiring_only: bool = False,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    stmt = select(ContractOrPOA).order_by(ContractOrPOA.created_at.desc())
    allowed_cases = get_allowed_case_ids(db, user)
    if allowed_cases is not None:
        if allowed_cases:
            stmt = stmt.where(or_(ContractOrPOA.case_id.is_(None), ContractOrPOA.case_id.in_(allowed_cases)))
        else:
            stmt = stmt.where(ContractOrPOA.case_id.is_(None))
    if client_id:
        stmt = stmt.where(ContractOrPOA.client_id == client_id)
    if record_type:
        stmt = stmt.where(ContractOrPOA.record_type == record_type)
    if q:
        like_q = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                ContractOrPOA.title.ilike(like_q),
                ContractOrPOA.obligations_text.ilike(like_q),
                ContractOrPOA.terms_text.ilike(like_q),
                ContractOrPOA.parties_json.ilike(like_q),
            )
        )
    items = [_serialize_contract(r) for r in db.execute(stmt).scalars().all()]
    if expiring_only:
        items = [x for x in items if x["expiring_soon"]]
    return items


@router.put("/team/{user_id}/profile")
def upsert_staff_profile(
    user_id: str,
    payload: StaffProfileUpsertRequest,
    actor: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    if not db.execute(select(User).where(User.id == user_id)).scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="الموظف غير موجود.")
    prof = db.execute(select(StaffProfile).where(StaffProfile.user_id == user_id)).scalar_one_or_none()
    if not prof:
        prof = StaffProfile(user_id=user_id, job_title=payload.job_title)
        db.add(prof)
    prof.job_title = payload.job_title.strip()
    prof.specialization = payload.specialization
    prof.bar_registration_no = payload.bar_registration_no
    prof.max_active_cases = payload.max_active_cases
    prof.notes = payload.notes

    record_audit_event(
        db,
        actor_user_id=actor.id,
        actor_username=actor.username,
        action_type="STAFF_PROFILE_UPDATED",
        target_entity="staff_profile",
        target_id=user_id,
    )
    db.commit()
    return {
        "user_id": user_id,
        "job_title": prof.job_title,
        "specialization": prof.specialization,
        "bar_registration_no": prof.bar_registration_no,
        "max_active_cases": prof.max_active_cases,
    }


@router.get("/team/performance")
def get_team_performance(
    _actor: User = Depends(require_permission("users:read")),
    db: Session = Depends(get_db),
):
    """Non-financial workload & task completion summary per team member."""
    today = date.today()
    users = db.execute(select(User).where(User.is_active.is_(True)).order_by(User.full_name.asc())).scalars().all()
    report = []
    for u in users:
        prof = db.execute(select(StaffProfile).where(StaffProfile.user_id == u.id)).scalar_one_or_none()
        active_cases = db.execute(
            select(func.count(Case.id)).where(
                Case.lead_lawyer_id == u.id,
                Case.status.notin_(("CLOSED", "ARCHIVED")),
            )
        ).scalar_one()
        completed_tasks = db.execute(
            select(func.count(Task.id)).where(Task.assigned_to_id == u.id, Task.status == "COMPLETED")
        ).scalar_one()
        overdue_tasks = db.execute(
            select(func.count(Task.id)).where(
                Task.assigned_to_id == u.id,
                Task.status.in_(("PENDING", "IN_PROGRESS")),
                Task.due_date < today,
            )
        ).scalar_one()
        report.append(
            {
                "user_id": u.id,
                "full_name": u.full_name,
                "role_code": u.role.code,
                "specialization": prof.specialization if prof else None,
                "active_cases_count": active_cases,
                "completed_tasks_count": completed_tasks,
                "overdue_tasks_count": overdue_tasks,
            }
        )
    return {"financial_data_excluded": True, "members": report}
