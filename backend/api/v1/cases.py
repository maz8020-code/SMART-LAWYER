import json
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from backend.core.database import get_db
from backend.models.core import User, UserCaseAccess, UserSession
from backend.models.office import Case, Client
from backend.schemas.office import CaseCreateRequest, CaseUpdateRequest
from backend.security.rbac import (
    check_case_access,
    get_current_user,
    get_user_permission_codes,
    require_permission,
)
from backend.services.audit_service import record_audit_event

router = APIRouter(prefix="/cases", tags=["Cases"])


def _serialize_case(c: Case) -> dict:
    return {
        "id": c.id,
        "case_number": c.case_number,
        "court_case_number": c.court_case_number,
        "title": c.title,
        "case_type": c.case_type,
        "legal_category": c.legal_category,
        "court_name": c.court_name,
        "circuit_name": c.circuit_name,
        "judge_name": c.judge_name,
        "parties": json.loads(c.parties_json) if c.parties_json else [],
        "client_id": c.client_id,
        "lead_lawyer_id": c.lead_lawyer_id,
        "opponent_name": c.opponent_name,
        "filing_date": c.filing_date,
        "status": c.status,
        "last_session_date": c.last_session_date,
        "next_session_date": c.next_session_date,
        "notes": c.notes,
        "confidentiality_level": c.confidentiality_level,
        "created_at": c.created_at,
    }


def _authorized_case_ids(db: Session, user: User) -> set[str] | None:
    """Returns None if user can access all cases, otherwise set of permitted case IDs."""
    perms = get_user_permission_codes(user)
    if "cases:access_all" in perms:
        return None
    acl_ids = set(
        db.execute(
            select(UserCaseAccess.case_id).where(
                UserCaseAccess.user_id == user.id,
                UserCaseAccess.can_view.is_(True),
            )
        ).scalars().all()
    )
    lead_ids = set(
        db.execute(select(Case.id).where(Case.lead_lawyer_id == user.id)).scalars().all()
    )
    return acl_ids | lead_ids


@router.get("")
def list_cases(
    case_number: str | None = None,
    client_id: str | None = None,
    court_name: str | None = None,
    case_type: str | None = None,
    case_status: str | None = Query(default=None, alias="status"),
    lead_lawyer_id: str | None = None,
    q: str | None = None,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    allowed_ids = _authorized_case_ids(db, user)

    stmt = select(Case).order_by(Case.created_at.desc())
    if allowed_ids is not None:
        if not allowed_ids:
            return []
        stmt = stmt.where(Case.id.in_(allowed_ids))

    if case_number:
        stmt = stmt.where(Case.case_number.ilike(f"%{case_number.strip()}%"))
    if client_id:
        stmt = stmt.where(Case.client_id == client_id)
    if court_name:
        stmt = stmt.where(Case.court_name.ilike(f"%{court_name.strip()}%"))
    if case_type:
        stmt = stmt.where(Case.case_type == case_type)
    if case_status:
        stmt = stmt.where(Case.status == case_status)
    if lead_lawyer_id:
        stmt = stmt.where(Case.lead_lawyer_id == lead_lawyer_id)
    if q:
        like_q = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Case.title.ilike(like_q),
                Case.case_number.ilike(like_q),
                Case.opponent_name.ilike(like_q),
                Case.court_name.ilike(like_q),
            )
        )

    return [_serialize_case(c) for c in db.execute(stmt).scalars().all()]


@router.get("/{case_id}")
def get_case(
    case_id: str,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    case = db.execute(select(Case).where(Case.id == case_id)).scalar_one_or_none()
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="القضية غير موجودة.")

    if case.lead_lawyer_id != user.id and not check_case_access(db, user, case.id, "view"):
        record_audit_event(
            db,
            actor_user_id=user.id,
            actor_username=user.username,
            action_type="UNAUTHORIZED_CASE_READ_BLOCKED",
            target_entity="case",
            target_id=case.id,
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="غير مصرح لك بالوصول إلى بيانات هذه القضية.")

    if case.confidentiality_level in ("CONFIDENTIAL", "STRICTLY_CONFIDENTIAL"):
        record_audit_event(
            db,
            actor_user_id=user.id,
            actor_username=user.username,
            action_type="CONFIDENTIAL_CASE_VIEWED",
            target_entity="case",
            target_id=case.id,
            details={"confidentiality_level": case.confidentiality_level},
        )
        db.commit()

    return _serialize_case(case)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CaseCreateRequest,
    actor: User = Depends(require_permission("cases:write")),
    db: Session = Depends(get_db),
):
    if db.execute(select(Case).where(Case.case_number == payload.case_number.strip())).scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="رقم القضية مسجل مسبقاً.")
    if not db.execute(select(Client).where(Client.id == payload.client_id)).scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="الموكل المحدد غير موجود.")
    if not db.execute(select(User).where(User.id == payload.lead_lawyer_id)).scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المحامي المسؤول غير موجود.")

    case = Case(
        case_number=payload.case_number.strip(),
        court_case_number=payload.court_case_number,
        title=payload.title.strip(),
        case_type=payload.case_type.strip(),
        legal_category=payload.legal_category.strip(),
        court_name=payload.court_name.strip(),
        circuit_name=payload.circuit_name,
        judge_name=payload.judge_name,
        parties_json=json.dumps(payload.parties, ensure_ascii=False),
        client_id=payload.client_id,
        lead_lawyer_id=payload.lead_lawyer_id,
        opponent_name=payload.opponent_name,
        filing_date=payload.filing_date,
        status=payload.status,
        notes=payload.notes,
        confidentiality_level=payload.confidentiality_level,
        created_by_id=actor.id,
    )
    db.add(case)
    db.flush()

    # Automatically grant lead lawyer explicit Case-Level ACL
    db.add(
        UserCaseAccess(
            user_id=payload.lead_lawyer_id,
            case_id=case.id,
            can_view=True,
            can_edit=True,
            can_add_documents=True,
            can_edit_documents=True,
            can_delete_documents=False,
            granted_by_id=actor.id,
        )
    )

    record_audit_event(
        db,
        actor_user_id=actor.id,
        actor_username=actor.username,
        action_type="CASE_CREATED",
        target_entity="case",
        target_id=case.id,
        details={"case_number": case.case_number, "status": case.status, "lead_lawyer_id": case.lead_lawyer_id},
    )
    db.commit()
    db.refresh(case)
    return _serialize_case(case)


@router.patch("/{case_id}")
def update_case(
    case_id: str,
    payload: CaseUpdateRequest,
    actor: User = Depends(require_permission("cases:write")),
    db: Session = Depends(get_db),
):
    case = db.execute(select(Case).where(Case.id == case_id)).scalar_one_or_none()
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="القضية غير موجودة.")

    if case.lead_lawyer_id != actor.id and not check_case_access(db, actor, case.id, "edit"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ليس لديك صلاحية تعديل هذه القضية.")

    data = payload.model_dump(exclude_unset=True)
    expected_ts = data.pop("expected_updated_at", None)
    if expected_ts is not None and case.updated_at is not None:
        cur = case.updated_at.replace(tzinfo=None)
        exp = expected_ts.replace(tzinfo=None)
        if abs((cur - exp).total_seconds()) > 1.0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="تم تعديل هذه القضية من جهاز آخر قبل حفظك. حدّث الصفحة لعرض أحدث البيانات ثم أعد الحفظ.",
            )
    if "parties" in data and data["parties"] is not None:
        case.parties_json = json.dumps(data.pop("parties"), ensure_ascii=False)
    for k, v in data.items():
        setattr(case, k, v)

    record_audit_event(
        db,
        actor_user_id=actor.id,
        actor_username=actor.username,
        action_type="CASE_UPDATED",
        target_entity="case",
        target_id=case.id,
        details=data,
    )
    db.commit()
    db.refresh(case)
    return _serialize_case(case)
