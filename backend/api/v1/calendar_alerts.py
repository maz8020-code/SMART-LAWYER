"""Court Calendar (monthly/weekly), Proactive 48h/PoA Alerts, and Weekly Sessions Printout."""

from __future__ import annotations

from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.core.database import get_db
from backend.models.core import User, UserCaseAccess, UserSession
from backend.models.office import Case, ContractOrPOA, CourtSession, Task
from backend.security.rbac import get_allowed_case_ids, get_current_user
from backend.services.firm_settings_service import load_firm_settings

router = APIRouter(prefix="/calendar", tags=["Court Calendar & Proactive Alerts"])


def _allowed_case_ids(db: Session, user: User) -> set[str] | None:
    """Return None if user can see all cases, else the set of permitted case IDs."""
    return get_allowed_case_ids(db, user)


@router.get("/events")
def get_calendar_events(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    today = date.today()
    if start_date is None or end_date is None:
        y = year or today.year
        m = month or today.month
        start_date = date(y, m, 1)
        next_month = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
        end_date = next_month - timedelta(days=1)

    allowed_ids = _allowed_case_ids(db, user)
    events: list[dict] = []

    # 1. Court sessions
    sess_q = (
        select(CourtSession)
        .options(joinedload(CourtSession.case).joinedload(Case.client))
        .where(CourtSession.session_date >= start_date, CourtSession.session_date <= end_date)
        .order_by(CourtSession.session_date.asc())
    )
    for s in db.execute(sess_q).scalars().all():
        if allowed_ids is not None and s.case_id not in allowed_ids:
            continue
        events.append({
            "id": f"session-{s.id}",
            "entity_id": s.id,
            "event_type": "SESSION",
            "date": s.session_date.isoformat(),
            "time": s.session_time or "",
            "title": f"جلسة: {s.case.title if s.case else ''}",
            "case_id": s.case_id,
            "case_number": s.case.case_number if s.case else "",
            "client_name": s.case.client.full_name if (s.case and s.case.client) else "",
            "court_name": s.court_name or (s.case.court_name if s.case else ""),
            "circuit_name": s.circuit_name or (s.case.circuit_name if s.case else ""),
            "status": s.status,
            "notes": s.decision_summary or s.follow_up_notes or "",
        })

    # 2. Legal Deadlines (Appeal / Cassation / Statutory Deadlines)
    task_q = (
        select(Task)
        .options(joinedload(Task.case))
        .where(
            Task.is_legal_deadline == True,  # noqa: E712
            Task.due_date >= start_date,
            Task.due_date <= end_date,
        )
        .order_by(Task.due_date.asc())
    )
    for t in db.execute(task_q).scalars().all():
        if allowed_ids is not None:
            if t.case_id and t.case_id not in allowed_ids and t.assigned_to_id != user.id:
                continue
            if not t.case_id and t.assigned_to_id != user.id:
                continue
        events.append({
            "id": f"deadline-{t.id}",
            "entity_id": t.id,
            "event_type": "LEGAL_DEADLINE",
            "date": t.due_date.isoformat(),
            "time": "",
            "title": f"موعد طعن/قانوني: {t.title}",
            "case_id": t.case_id,
            "case_number": t.case.case_number if t.case else "",
            "client_name": "",
            "court_name": t.case.court_name if t.case else "",
            "circuit_name": "",
            "status": t.status,
            "priority": t.priority,
            "notes": t.legal_basis_text or t.deadline_start_event or "",
        })

    # 3. Expiring Powers of Attorney & Contracts
    poa_q = (
        select(ContractOrPOA)
        .options(joinedload(ContractOrPOA.client))
        .where(
            ContractOrPOA.expiry_date.is_not(None),
            ContractOrPOA.expiry_date >= start_date,
            ContractOrPOA.expiry_date <= end_date,
            ContractOrPOA.status == "ACTIVE",
        )
        .order_by(ContractOrPOA.expiry_date.asc())
    )
    for c in db.execute(poa_q).scalars().all():
        if allowed_ids is not None and c.case_id and c.case_id not in allowed_ids:
            continue
        label = "انتهاء وكالة" if c.record_type == "POWER_OF_ATTORNEY" else "انتهاء عقد"
        events.append({
            "id": f"poa-{c.id}",
            "entity_id": c.id,
            "event_type": "POA_EXPIRY",
            "date": c.expiry_date.isoformat() if c.expiry_date else "",
            "time": "",
            "title": f"{label}: {c.title}",
            "case_id": c.case_id,
            "case_number": "",
            "client_name": c.client.full_name if c.client else "",
            "court_name": "",
            "circuit_name": "",
            "status": c.status,
            "notes": f"الموكل: {c.client.full_name if c.client else '-'}",
        })

    events.sort(key=lambda x: (x["date"], x["time"]))
    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "count": len(events),
        "events": events,
    }


@router.get("/alerts")
def get_proactive_alerts(
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Immediate startup alert feed: 48h sessions, 7d appeal/legal deadlines, and expiring PoAs."""
    user, _ = current
    today = date.today()
    in_48h = today + timedelta(days=2)
    in_7d = today + timedelta(days=7)
    allowed_ids = _allowed_case_ids(db, user)

    # 1. Sessions within next 48 hours
    sess_rows = db.execute(
        select(CourtSession)
        .options(joinedload(CourtSession.case).joinedload(Case.client))
        .where(
            CourtSession.session_date >= today,
            CourtSession.session_date <= in_48h,
            CourtSession.status == "SCHEDULED",
        )
        .order_by(CourtSession.session_date.asc())
    ).scalars().all()
    sessions_48h = []
    for s in sess_rows:
        if allowed_ids is not None and s.case_id not in allowed_ids:
            continue
        days_left = (s.session_date - today).days
        sessions_48h.append({
            "id": s.id,
            "case_id": s.case_id,
            "case_number": s.case.case_number if s.case else "",
            "case_title": s.case.title if s.case else "",
            "client_name": s.case.client.full_name if (s.case and s.case.client) else "",
            "court_name": s.court_name or (s.case.court_name if s.case else ""),
            "session_date": s.session_date.isoformat(),
            "session_time": s.session_time or "",
            "days_left": days_left,
            "urgency": "TODAY" if days_left == 0 else "TOMORROW" if days_left == 1 else "WITHIN_48H",
        })

    # 2. Appeal / legal deadlines within 7 days (or overdue)
    dl_rows = db.execute(
        select(Task)
        .options(joinedload(Task.case))
        .where(
            Task.is_legal_deadline == True,  # noqa: E712
            Task.status.in_(("PENDING", "IN_PROGRESS")),
            Task.due_date <= in_7d,
        )
        .order_by(Task.due_date.asc())
    ).scalars().all()
    deadlines_upcoming = []
    for t in dl_rows:
        if allowed_ids is not None:
            if t.case_id and t.case_id not in allowed_ids and t.assigned_to_id != user.id:
                continue
            if not t.case_id and t.assigned_to_id != user.id:
                continue
        days_left = (t.due_date - today).days
        deadlines_upcoming.append({
            "id": t.id,
            "title": t.title,
            "case_id": t.case_id,
            "case_number": t.case.case_number if t.case else "",
            "due_date": t.due_date.isoformat(),
            "days_left": days_left,
            "is_overdue": days_left < 0,
            "legal_basis_text": t.legal_basis_text or "",
        })

    # 3. Expiring Powers of Attorney (and contracts) within alert window
    poa_rows = db.execute(
        select(ContractOrPOA)
        .options(joinedload(ContractOrPOA.client))
        .where(
            ContractOrPOA.status == "ACTIVE",
            ContractOrPOA.expiry_date.is_not(None),
        )
        .order_by(ContractOrPOA.expiry_date.asc())
    ).scalars().all()
    expiring_poas = []
    for c in poa_rows:
        if allowed_ids is not None and c.case_id and c.case_id not in allowed_ids:
            continue
        days_left = (c.expiry_date - today).days
        threshold = c.alert_days_before_expiry or 30
        if days_left <= threshold:
            expiring_poas.append({
                "id": c.id,
                "record_type": c.record_type,
                "title": c.title,
                "client_name": c.client.full_name if c.client else "",
                "expiry_date": c.expiry_date.isoformat(),
                "days_left": days_left,
                "is_expired": days_left < 0,
            })

    total = len(sessions_48h) + len(deadlines_upcoming) + len(expiring_poas)
    return {
        "as_of": today.isoformat(),
        "total_alerts": total,
        "sessions_48h": sessions_48h,
        "upcoming_deadlines": deadlines_upcoming,
        "expiring_poas": expiring_poas,
    }


@router.get("/weekly-schedule")
def get_weekly_schedule(
    start_date: date | None = Query(default=None),
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Structured 7-day court schedule sheet for printing «كشف جلسات الأسبوع»."""
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="طباعة كشف جلسات الأسبوع محظورة لحساب القراءة فقط.",
        )
    start = start_date or date.today()
    end = start + timedelta(days=6)
    allowed_ids = _allowed_case_ids(db, user)

    sess_rows = db.execute(
        select(CourtSession)
        .options(joinedload(CourtSession.case).joinedload(Case.client))
        .where(CourtSession.session_date >= start, CourtSession.session_date <= end)
        .order_by(CourtSession.session_date.asc())
    ).scalars().all()

    items = []
    for s in sess_rows:
        if allowed_ids is not None and s.case_id not in allowed_ids:
            continue
        items.append({
            "id": s.id,
            "session_date": s.session_date.isoformat(),
            "session_time": s.session_time or "-",
            "case_number": s.case.case_number if s.case else "-",
            "court_case_number": s.case.court_case_number if s.case else "-",
            "case_title": s.case.title if s.case else "-",
            "client_name": s.case.client.full_name if (s.case and s.case.client) else "-",
            "opponent_name": s.case.opponent_name if s.case else "-",
            "court_name": s.court_name or (s.case.court_name if s.case else "-"),
            "circuit_name": s.circuit_name or (s.case.circuit_name if s.case else "-"),
            "judge_name": s.judge_name or (s.case.judge_name if s.case else "-"),
            "status": s.status,
            "notes": s.follow_up_notes or s.decision_summary or "",
        })

    return {
        "title_ar": "كشف جلسات الأسبوع للمحامين",
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "firm": load_firm_settings(),
        "count": len(items),
        "sessions": items,
    }
