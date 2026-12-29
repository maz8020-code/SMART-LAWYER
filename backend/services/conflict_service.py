from __future__ import annotations

from datetime import date
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.models.core import User
from backend.models.office import Case, CourtSession, Task


def detect_session_conflicts(
    db: Session,
    *,
    case_id: str,
    session_date: date,
    session_time: str | None,
    court_name: str | None,
    lawyer_id: str | None,
) -> dict:
    """Detect scheduling conflicts for a court session and suggest available backup lawyers."""
    conflicts: list[dict] = []

    # 1. Duplicate session for the same case on the same day
    dup_rows = db.execute(
        select(CourtSession).where(
            CourtSession.case_id == case_id,
            CourtSession.session_date == session_date,
        )
    ).scalars().all()
    if dup_rows:
        conflicts.append({
            "type": "DUPLICATE_CASE_SESSION",
            "severity": "HIGH",
            "message_ar": f"توجد {len(dup_rows)} جلسة مسجّلة مسبقاً لهذه القضية في نفس التاريخ ({session_date.isoformat()}).",
        })

    busy_lawyer_ids: set[str] = set()
    same_day_sessions = db.execute(
        select(CourtSession, Case)
        .join(Case, CourtSession.case_id == Case.id)
        .where(CourtSession.session_date == session_date)
    ).all()

    for s, c in same_day_sessions:
        if c.lead_lawyer_id:
            busy_lawyer_ids.add(c.lead_lawyer_id)
        if lawyer_id and c.lead_lawyer_id == lawyer_id and c.id != case_id:
            same_time = bool(session_time and s.session_time and session_time.strip() == s.session_time.strip())
            diff_court = bool(court_name and s.court_name and court_name.strip() != s.court_name.strip())
            if same_time:
                conflicts.append({
                    "type": "LAWYER_TIME_OVERLAP",
                    "severity": "CRITICAL",
                    "message_ar": f"تعارض وقت: المحامي مرتبط بجلسة أخرى في نفس الوقت ({session_time}) للقضية {c.case_number}.",
                })
            elif diff_court:
                conflicts.append({
                    "type": "DIFFERENT_COURT_SAME_DAY",
                    "severity": "WARNING",
                    "message_ar": f"محكمتان مختلفتان في نفس اليوم: القضية {c.case_number} في «{s.court_name}».",
                })

    # 2. Check conflicting high-priority tasks for the lawyer
    if lawyer_id:
        day_tasks = db.execute(
            select(Task).where(
                Task.assigned_to_id == lawyer_id,
                Task.due_date == session_date,
                Task.status != "DONE",
            )
        ).scalars().all()
        if day_tasks:
            conflicts.append({
                "type": "TASK_CONFLICT",
                "severity": "INFO",
                "message_ar": f"لدى المحامي {len(day_tasks)} مهمة غير مكتملة مستحقة في نفس يوم الجلسة.",
            })

    # 3. Suggest available backup lawyers
    lawyers = db.execute(select(User).where(User.is_active == True)).scalars().all()  # noqa: E712
    suggestions = [
        {"id": u.id, "full_name": u.full_name, "username": u.username}
        for u in lawyers
        if u.id not in busy_lawyer_ids and u.id != lawyer_id and u.role and u.role.code not in ("read_only", "archivist")
    ][:5]

    return {
        "has_conflict": len(conflicts) > 0,
        "conflicts": conflicts,
        "suggested_backup_lawyers": suggestions,
    }
