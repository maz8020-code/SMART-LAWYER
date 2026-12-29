from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api.v1.cases import _authorized_case_ids
from backend.core.database import get_db
from backend.models.core import User, UserSession
from backend.models.documents import Document
from backend.models.legal_ai import EvidenceItem
from backend.models.office import Case, Client, ContractOrPOA, CourtSession, Task
from backend.security.rbac import check_case_access, get_current_user
from backend.services.arabic_search_service import arabic_matches, normalize_arabic
from backend.services.audit_service import record_audit_event
from backend.services.conflict_service import detect_session_conflicts
from backend.services.finance_v20_service import (
    add_ledger_entry,
    add_partner_share,
    list_ledger_and_summary,
    list_partner_shares,
)
from backend.services.hijri_service import format_hijri_ar

router = APIRouter(tags=["SMART LAWYER 2.0 Core"])


def _can_view_finance(user: User) -> bool:
    return user.role.code in ("system_admin", "office_manager", "accountant")


def _can_access_case(db: Session, user: User, case_id: str) -> bool:
    c = db.get(Case, case_id)
    if not c:
        return False
    return c.lead_lawyer_id == user.id or check_case_access(db, user, case_id, "view")


class SessionOutcomeRequest(BaseModel):
    outcome_status: Literal["HELD", "POSTPONED", "ADJOURNED", "JUDGMENT_ISSUED"] = "POSTPONED"
    decision_summary: str = Field(min_length=2, max_length=2000)
    postponement_reason: str | None = None
    next_session_date: date | None = None
    next_session_time: str | None = None
    next_court_name: str | None = None
    next_purpose: str | None = None


class FinanceEntryRequest(BaseModel):
    entry_type: Literal["FEE_AGREEMENT", "RECEIPT", "EXPENSE", "TRUST_DEPOSIT", "TRUST_DISBURSEMENT"]
    description: str = Field(min_length=2, max_length=300)
    amount: str = Field(min_length=1, max_length=32)
    currency: Literal["YER", "SAR", "USD", "AED"] = "YER"
    entry_date: date = Field(default_factory=date.today)
    case_id: str | None = None
    client_id: str | None = None
    is_trust_fund: bool = False


class PartnerShareRequest(BaseModel):
    partner_name: str = Field(min_length=2, max_length=160)
    share_percent: str = Field(min_length=1, max_length=16)
    effective_date: date = Field(default_factory=date.today)
    notes: str = ""


# ---------- 1. Session Conflict Detection ----------

@router.get("/sessions/check-conflict")
def api_check_session_conflict(
    case_id: str = Query(...),
    session_date: date = Query(...),
    session_time: str | None = Query(default=None),
    court_name: str | None = Query(default=None),
    lawyer_id: str | None = Query(default=None),
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if not _can_access_case(db, user, case_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="غير مصرح لك بالوصول إلى هذه القضية.")
    c = db.get(Case, case_id)
    target_lawyer = lawyer_id or (c.lead_lawyer_id if c else None)
    return detect_session_conflicts(
        db,
        case_id=case_id,
        session_date=session_date,
        session_time=session_time,
        court_name=court_name or (c.court_name if c else None),
        lawyer_id=target_lawyer,
    )


# ---------- 2. Record Session Outcome & Schedule Linked Next Session ----------

@router.post("/sessions/{session_id}/outcome-and-next")
def api_record_outcome_and_next(
    session_id: str,
    payload: SessionOutcomeRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code in ("read_only", "archivist"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ليس لديك صلاحية تسجيل نتائج الجلسات.")
    sess = db.get(CourtSession, session_id)
    if not sess:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="الجلسة غير موجودة.")
    if not _can_access_case(db, user, sess.case_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="غير مصرح لك بتعديل هذه الجلسة.")

    # Preserve original record history and update outcome
    sess.status = payload.outcome_status
    sess.decision_summary = payload.decision_summary.strip()
    if payload.postponement_reason:
        prev = sess.follow_up_notes or ""
        sess.follow_up_notes = (prev + f"\nسبب التأجيل: {payload.postponement_reason.strip()}").strip()

    new_sess_id = None
    case = db.get(Case, sess.case_id)
    if payload.next_session_date:
        sess.next_session_date = payload.next_session_date
        new_sess = CourtSession(
            case_id=sess.case_id,
            session_date=payload.next_session_date,
            session_time=payload.next_session_time,
            court_name=payload.next_court_name or sess.court_name,
            circuit_name=sess.circuit_name,
            judge_name=sess.judge_name,
            status="SCHEDULED",
            follow_up_notes=payload.next_purpose or f"جلسة تالية مرتبطة بالجلسة ({sess.session_date.isoformat()})",
            created_by_id=user.id,
        )
        db.add(new_sess)
        db.flush()
        new_sess_id = new_sess.id
        if case:
            case.next_session_date = payload.next_session_date
            case.last_session_date = sess.session_date

    db.commit()
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="SESSION_OUTCOME_AND_NEXT",
        target_entity="court_session",
        target_id=sess.id,
        details={"new_session_id": new_sess_id, "outcome": payload.outcome_status},
    )
    return {
        "updated_session_id": sess.id,
        "new_next_session_id": new_sess_id,
        "outcome_status": sess.status,
        "next_session_date": payload.next_session_date.isoformat() if payload.next_session_date else None,
    }


# ---------- 3. Neglected Cases Detector ----------

@router.get("/cases-neglected")
def api_neglected_cases(
    idle_days: int = Query(default=30, ge=7, le=365),
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    allowed_ids = _authorized_case_ids(db, user)
    today = date.today()
    cutoff = datetime.now(timezone.utc) - timedelta(days=idle_days)

    stmt = select(Case)
    if allowed_ids is not None:
        stmt = stmt.where(Case.id.in_(allowed_ids)) if allowed_ids else stmt.where(False)
    cases = db.execute(stmt).scalars().all()

    alerts: list[dict] = []
    for c in cases:
        if (c.status or "").upper() in ("CLOSED", "ARCHIVED"):
            continue
        reasons: list[str] = []
        # Rule 1: idle case
        last_touch = c.updated_at if getattr(c, "updated_at", None) else c.created_at
        if last_touch and last_touch.tzinfo is None:
            last_touch = last_touch.replace(tzinfo=timezone.utc)
        if last_touch and last_touch < cutoff:
            reasons.append(f"لم يحدث تحديث على القضية منذ أكثر من {idle_days} يوماً.")

        # Rule 2: past session without outcome
        past_unrecorded = db.execute(
            select(CourtSession).where(
                CourtSession.case_id == c.id,
                CourtSession.session_date < today,
                CourtSession.decision_summary.is_(None),
            )
        ).scalars().all()
        if past_unrecorded:
            reasons.append(f"توجد {len(past_unrecorded)} جلسة سابقة دون تسجيل نتيجتها.")

        # Rule 3: open case without upcoming session or open task
        future_sess = db.execute(
            select(CourtSession).where(CourtSession.case_id == c.id, CourtSession.session_date >= today)
        ).scalars().first()
        open_task = db.execute(
            select(Task).where(Task.case_id == c.id, Task.status != "DONE")
        ).scalars().first()
        if not future_sess and not open_task:
            reasons.append("القضية نشطة دون جلسة قادمة أو مهمة متابعة مفتوحة.")

        # Rule 4: expired PoA attached to active case
        expired_poa = db.execute(
            select(ContractOrPOA).where(
                ContractOrPOA.case_id == c.id,
                ContractOrPOA.expiry_date.is_not(None),
                ContractOrPOA.expiry_date < today,
            )
        ).scalars().first()
        if expired_poa:
            reasons.append("توجد وكالة مرتبطة بالقضية منتهية الصلاحية.")

        if reasons:
            alerts.append({
                "case_id": c.id,
                "case_number": c.case_number,
                "title": c.title,
                "court_name": c.court_name,
                "reasons": reasons,
            })

    return {"idle_days_threshold": idle_days, "total_neglected": len(alerts), "cases": alerts}


# ---------- 4. Case Readiness Score (0-100 Administrative Only) ----------

@router.get("/cases/{case_id}/readiness")
def api_case_readiness(
    case_id: str,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if not _can_access_case(db, user, case_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="غير مصرح لك بالوصول إلى هذه القضية.")
    c = db.get(Case, case_id)
    if not c:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="القضية غير موجودة.")
    today = date.today()
    checks = []
    score = 0

    def add_check(label: str, passed: bool, weight: int):
        nonlocal score
        if passed:
            score += weight
        checks.append({"label_ar": label, "passed": passed, "weight": weight})

    valid_poa = db.execute(
        select(ContractOrPOA).where(
            ContractOrPOA.case_id == c.id,
            (ContractOrPOA.expiry_date.is_(None)) | (ContractOrPOA.expiry_date >= today),
        )
    ).scalars().first()
    docs_cnt = len(db.execute(select(Document).where(Document.case_id == c.id)).scalars().all())
    ev_cnt = len(db.execute(select(EvidenceItem).where(EvidenceItem.case_id == c.id)).scalars().all())
    has_next = bool(db.execute(select(CourtSession).where(CourtSession.case_id == c.id, CourtSession.session_date >= today)).scalars().first())

    add_check("تحديد المحامي الأساسي للقضية", bool(c.lead_lawyer_id), 20)
    add_check("وجود وكالة سارية الصلاحية", valid_poa is not None, 25)
    add_check("أرشفة مستندات القضية", docs_cnt > 0, 20)
    add_check("توثيق الأدلة والمبرزات", ev_cnt > 0, 15)
    add_check("جدولة الجلسة القادمة", has_next, 20)

    return {
        "case_id": c.id,
        "case_number": c.case_number,
        "readiness_score": score,
        "note_ar": "مؤشر إداري لجاهزية الملف فقط ولا يُستخدم للتنبؤ بنتيجة الحكم القضائي.",
        "checks": checks,
    }


# ---------- 5. Smart Morning Legal Brief & Notification Center ----------

@router.get("/briefs/morning")
def api_morning_brief(
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    today = date.today()
    week_end = today + timedelta(days=7)
    allowed_ids = _authorized_case_ids(db, user)

    sess_stmt = select(CourtSession, Case).join(Case, CourtSession.case_id == Case.id).where(CourtSession.session_date == today)
    if allowed_ids is not None:
        sess_stmt = sess_stmt.where(Case.id.in_(allowed_ids)) if allowed_ids else sess_stmt.where(False)
    today_sessions = [
        {
            "session_id": s.id,
            "case_number": c.case_number,
            "case_title": c.title,
            "court_name": s.court_name or c.court_name,
            "session_time": s.session_time or "غير محددة",
            "status": s.status,
        }
        for s, c in db.execute(sess_stmt).all()
    ]

    overdue_tasks = db.execute(
        select(Task).where(Task.due_date.is_not(None), Task.due_date < today, Task.status != "DONE")
    ).scalars().all()
    upcoming_deadlines = db.execute(
        select(Task).where(Task.due_date.is_not(None), Task.due_date >= today, Task.due_date <= week_end, Task.status != "DONE")
    ).scalars().all()
    unrecorded = db.execute(
        select(CourtSession).where(CourtSession.session_date < today, CourtSession.decision_summary.is_(None))
    ).scalars().all()

    return {
        "date_gregorian": today.isoformat(),
        "date_hijri": format_hijri_ar(today),
        "today_sessions": today_sessions,
        "overdue_tasks_count": len(overdue_tasks),
        "upcoming_deadlines_7d": [
            {"id": t.id, "title": t.title, "due_date": t.due_date.isoformat(), "priority": t.priority}
            for t in upcoming_deadlines[:15]
        ],
        "sessions_missing_outcome_count": len(unrecorded),
    }


@router.get("/notifications/center")
def api_notification_center(
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today = date.today()
    items: list[dict] = []
    windows = [
        (7, "قبل 7 أيام", "مراجعة الملف وتجهيز المستندات"),
        (3, "قبل 72 ساعة", "مراجعة المذكرات والدفوع"),
        (2, "قبل 48 ساعة", "تأكيد المحامي المكلف"),
        (1, "قبل 24 ساعة", "تأكيد الاستعداد للجلسة"),
        (0, "اليوم", "إشعار الحضور للجلسة"),
    ]
    for days_ahead, label, action_ar in windows:
        target_d = today + timedelta(days=days_ahead)
        rows = db.execute(
            select(CourtSession, Case).join(Case, CourtSession.case_id == Case.id).where(CourtSession.session_date == target_d)
        ).all()
        for s, c in rows:
            items.append({
                "window_label": label,
                "action_ar": action_ar,
                "case_number": c.case_number,
                "case_title": c.title,
                "session_date": s.session_date.isoformat(),
                "hijri_ar": format_hijri_ar(s.session_date),
                "severity": "CRITICAL" if days_ahead <= 1 else ("HIGH" if days_ahead <= 3 else "NORMAL"),
            })
    return {"total": len(items), "notifications": items}


# ---------- 6. Conflict of Interest Checker (Arabic Fuzzy, ACL-Safe) ----------

@router.get("/conflicts/check-client")
def api_conflict_of_interest(
    name: str = Query(min_length=2, max_length=200),
    national_id: str | None = Query(default=None),
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    nq = normalize_arabic(name)
    matches: list[dict] = []

    for cl in db.execute(select(Client).limit(500)).scalars().all():
        id_match = bool(national_id and cl.national_id_or_passport and national_id.strip() == cl.national_id_or_passport.strip())
        if id_match or arabic_matches(nq, cl.full_name):
            matches.append({
                "match_type": "موكل حالي/سابق",
                "display_name": cl.full_name if user.role.code in ("system_admin", "office_manager", "senior_lawyer") else "سجل مطابق (راجع مدير المكتب)",
                "reason": "تطابق رقم الهوية" if id_match else "تشابه في الاسم العربي",
            })

    for c in db.execute(select(Case).limit(500)).scalars().all():
        if c.opponent_name and arabic_matches(nq, c.opponent_name):
            can_see = _can_access_case(db, user, c.id)
            matches.append({
                "match_type": "خصم في قضية",
                "display_name": f"{c.opponent_name} (القضية {c.case_number})" if can_see else "تشابه مع خصم في قضية غير مصرح بعرض تفاصيلها",
                "reason": "تشابه اسم مع خصم مسجّل",
            })

    return {
        "query": name,
        "has_potential_conflict": len(matches) > 0,
        "disclaimer_ar": "تنبيه آلي للمراجعة فقط ولا يُعدّ جزماً بوجود تعارض مصالح قانوني.",
        "matches": matches[:20],
    }


# ---------- 7. Legal Financial Management (Decimal, Multi-Currency, Isolated DB) ----------

@router.get("/finance/ledger")
def api_finance_ledger(
    case_id: str | None = Query(default=None),
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    user, _ = current
    if not _can_view_finance(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="الاطلاع المالي مخصّص للمدير أو المحاسب فقط.")
    return list_ledger_and_summary(case_id=case_id)


@router.post("/finance/entries", status_code=status.HTTP_201_CREATED)
def api_add_finance_entry(
    payload: FinanceEntryRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if not _can_view_finance(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="إضافة القيود المالية مخصّصة للمدير أو المحاسب فقط.")
    try:
        entry = add_ledger_entry(
            entry_type=payload.entry_type,
            description=payload.description,
            amount=payload.amount,
            currency=payload.currency,
            entry_date=payload.entry_date,
            created_by=user.username,
            case_id=payload.case_id,
            client_id=payload.client_id,
            is_trust_fund=payload.is_trust_fund,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="FINANCE_ENTRY_CREATED",
        target_entity="finance_ledger",
        target_id=entry["id"],
        details={"type": entry["entry_type"], "currency": entry["currency"], "amount": entry["amount"]},
    )
    return entry


@router.get("/finance/partners")
def api_list_partners(current: tuple[User, UserSession] = Depends(get_current_user)):
    user, _ = current
    if not _can_view_finance(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="بيانات الشراكة مخصّصة للمدير أو المحاسب فقط.")
    return {"partners": list_partner_shares()}


@router.post("/finance/partners", status_code=status.HTTP_201_CREATED)
def api_add_partner(
    payload: PartnerShareRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    user, _ = current
    if user.role.code not in ("system_admin", "office_manager"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="تعديل نسب الشراكة متاح للمدير فقط.")
    try:
        return add_partner_share(payload.partner_name, payload.share_percent, payload.effective_date, payload.notes, user.username)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
