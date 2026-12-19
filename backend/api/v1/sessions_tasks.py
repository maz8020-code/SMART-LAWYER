from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.core.database import get_db
from backend.models.core import User, UserSession
from backend.models.office import Case, CourtSession, Task
from backend.schemas.office import SessionCreateRequest, TaskCreateRequest, TaskUpdateRequest
from backend.security.rbac import check_case_access, get_current_user
from backend.services.audit_service import record_audit_event

router = APIRouter(tags=["Sessions, Tasks & Local Calendar"])

LEGAL_DEADLINE_DISCLAIMER = "تنبيه مساعد للموعد القانوني يخضع لمراجعة المحامي واعتماده."


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
def create_session(
    payload: SessionCreateRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code in ("read_only", "archivist"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ليس لديك صلاحية جدولة الجلسات.")

    case = db.execute(select(Case).where(Case.id == payload.case_id)).scalar_one_or_none()
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="القضية غير موجودة.")
    if case.lead_lawyer_id != user.id and not check_case_access(db, user, case.id, "view"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="غير مصرح لك بإضافة جلسة لهذه القضية.")

    sess = CourtSession(
        case_id=case.id,
        session_date=payload.session_date,
        session_time=payload.session_time,
        court_name=payload.court_name or case.court_name,
        circuit_name=payload.circuit_name or case.circuit_name,
        judge_name=payload.judge_name or case.judge_name,
        status=payload.status,
        decision_summary=payload.decision_summary,
        follow_up_notes=payload.follow_up_notes,
        next_session_date=payload.next_session_date,
        created_by_id=user.id,
    )
    db.add(sess)

    # Keep parent case last/next session dates synchronized
    today = date.today()
    if payload.status == "HELD" or payload.session_date <= today:
        if not case.last_session_date or payload.session_date > case.last_session_date:
            case.last_session_date = payload.session_date
    if payload.next_session_date:
        case.next_session_date = payload.next_session_date
    elif payload.status == "SCHEDULED" and payload.session_date >= today:
        case.next_session_date = payload.session_date

    db.flush()
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="SESSION_CREATED",
        target_entity="court_session",
        target_id=sess.id,
        details={"case_id": case.id, "session_date": str(sess.session_date)},
    )
    db.commit()
    db.refresh(sess)
    return {
        "id": sess.id,
        "case_id": sess.case_id,
        "session_date": sess.session_date,
        "session_time": sess.session_time,
        "status": sess.status,
        "decision_summary": sess.decision_summary,
        "next_session_date": sess.next_session_date,
    }


@router.get("/cases/{case_id}/sessions")
def list_case_sessions(
    case_id: str,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    case = db.execute(select(Case).where(Case.id == case_id)).scalar_one_or_none()
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="القضية غير موجودة.")
    if case.lead_lawyer_id != user.id and not check_case_access(db, user, case.id, "view"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="غير مصرح لك بالوصول إلى جلسات هذه القضية.")

    rows = db.execute(
        select(CourtSession).where(CourtSession.case_id == case_id).order_by(CourtSession.session_date.desc())
    ).scalars().all()
    return [
        {
            "id": s.id,
            "case_id": s.case_id,
            "session_date": s.session_date,
            "session_time": s.session_time,
            "status": s.status,
            "decision_summary": s.decision_summary,
            "follow_up_notes": s.follow_up_notes,
            "next_session_date": s.next_session_date,
        }
        for s in rows
    ]


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreateRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="مستخدم القراءة فقط لا يمكنه إنشاء مهام.")

    if not db.execute(select(User).where(User.id == payload.assigned_to_id)).scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستخدم المكلف بالمهمة غير موجود.")

    task = Task(
        case_id=payload.case_id,
        title=payload.title.strip(),
        description=payload.description,
        assigned_to_id=payload.assigned_to_id,
        created_by_id=user.id,
        due_date=payload.due_date,
        priority=payload.priority,
        status="PENDING",
        is_legal_deadline=payload.is_legal_deadline,
        legal_basis_text=payload.legal_basis_text,
        deadline_start_event=payload.deadline_start_event,
        holiday_rules_note=payload.holiday_rules_note,
    )
    db.add(task)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="TASK_CREATED",
        target_entity="task",
        target_id=task.id,
        details={"title": task.title, "is_legal_deadline": task.is_legal_deadline, "due_date": str(task.due_date)},
    )
    db.commit()
    db.refresh(task)
    return _serialize_task(task)


def _serialize_task(t: Task) -> dict:
    is_overdue = t.status in ("PENDING", "IN_PROGRESS") and t.due_date < date.today()
    return {
        "id": t.id,
        "case_id": t.case_id,
        "title": t.title,
        "description": t.description,
        "assigned_to_id": t.assigned_to_id,
        "due_date": t.due_date,
        "priority": t.priority,
        "status": t.status,
        "is_overdue": is_overdue,
        "is_legal_deadline": t.is_legal_deadline,
        "legal_basis_text": t.legal_basis_text,
        "deadline_start_event": t.deadline_start_event,
        "holiday_rules_note": t.holiday_rules_note,
        "legal_deadline_disclaimer": LEGAL_DEADLINE_DISCLAIMER if t.is_legal_deadline else None,
        "completed_at": t.completed_at,
    }


@router.get("/tasks")
def list_tasks(
    status_filter: str | None = None,
    overdue_only: bool = False,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    stmt = select(Task).order_by(Task.due_date.asc())
    if user.role.code not in ("system_admin", "office_manager"):
        stmt = stmt.where(Task.assigned_to_id == user.id)
    if status_filter:
        stmt = stmt.where(Task.status == status_filter)
    tasks = [_serialize_task(t) for t in db.execute(stmt).scalars().all()]
    if overdue_only:
        tasks = [t for t in tasks if t["is_overdue"]]
    return tasks


@router.patch("/tasks/{task_id}")
def update_task(
    task_id: str,
    payload: TaskUpdateRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="غير مصرح بتعديل المهام.")
    task = db.execute(select(Task).where(Task.id == task_id)).scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المهمة غير موجودة.")

    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(task, k, v)
    if data.get("status") == "COMPLETED":
        task.completed_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="TASK_UPDATED",
        target_entity="task",
        target_id=task.id,
        details={k: str(v) for k, v in data.items()},
    )
    db.commit()
    db.refresh(task)
    return _serialize_task(task)


@router.get("/calendar")
def get_local_calendar(
    start_date: date | None = None,
    end_date: date | None = None,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    s_stmt = select(CourtSession).order_by(CourtSession.session_date.asc())
    t_stmt = select(Task).order_by(Task.due_date.asc())
    if start_date:
        s_stmt = s_stmt.where(CourtSession.session_date >= start_date)
        t_stmt = t_stmt.where(Task.due_date >= start_date)
    if end_date:
        s_stmt = s_stmt.where(CourtSession.session_date <= end_date)
        t_stmt = t_stmt.where(Task.due_date <= end_date)

    sessions = db.execute(s_stmt).scalars().all()
    tasks = db.execute(t_stmt).scalars().all()
    return {
        "sessions": [
            {
                "id": s.id,
                "case_id": s.case_id,
                "date": s.session_date,
                "time": s.session_time,
                "court_name": s.court_name,
                "status": s.status,
            }
            for s in sessions
        ],
        "tasks": [_serialize_task(t) for t in tasks],
    }
