from datetime import date, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from backend.core.config import get_settings
from backend.core.database import get_db
from backend.models.core import AuditLog, Branch, Role, User
from backend.models.office import Case, Client, ContractOrPOA, CourtSession, Task
from backend.security.rbac import require_permission
from backend.services.audit_service import verify_audit_chain

router = APIRouter(prefix="/dashboard", tags=["Dashboard (Non-Financial)"])


@router.get("/summary")
def get_dashboard_summary(
    _actor: User = Depends(require_permission("dashboard:view")),
    db: Session = Depends(get_db),
):
    today = date.today()
    total_users = db.execute(select(func.count(User.id))).scalar_one()
    active_users = db.execute(select(func.count(User.id)).where(User.is_active.is_(True))).scalar_one()
    total_branches = db.execute(select(func.count(Branch.id))).scalar_one()
    total_roles = db.execute(select(func.count(Role.id))).scalar_one()

    total_clients = db.execute(select(func.count(Client.id))).scalar_one()
    cases_total = db.execute(select(func.count(Case.id))).scalar_one()
    cases_closed = db.execute(select(func.count(Case.id)).where(Case.status.in_(("CLOSED", "ARCHIVED")))).scalar_one()
    cases_active = cases_total - cases_closed

    upcoming_sessions = db.execute(
        select(func.count(CourtSession.id)).where(
            CourtSession.status == "SCHEDULED",
            CourtSession.session_date >= today,
        )
    ).scalar_one()
    overdue_tasks = db.execute(
        select(func.count(Task.id)).where(
            Task.status.in_(("PENDING", "IN_PROGRESS")),
            Task.due_date < today,
        )
    ).scalar_one()

    expiring_contracts = db.execute(
        select(func.count(ContractOrPOA.id)).where(
            ContractOrPOA.status == "ACTIVE",
            ContractOrPOA.expiry_date.is_not(None),
            ContractOrPOA.expiry_date >= today,
            ContractOrPOA.expiry_date <= today + timedelta(days=30),
        )
    ).scalar_one()

    by_type = dict(
        db.execute(select(Case.case_type, func.count(Case.id)).group_by(Case.case_type)).all()
    )
    by_court = dict(
        db.execute(select(Case.court_name, func.count(Case.id)).group_by(Case.court_name)).all()
    )

    audit_status = verify_audit_chain(db)
    recent_events = db.execute(select(AuditLog).order_by(AuditLog.seq_id.desc()).limit(10)).scalars().all()

    return {
        "mode": "OFFLINE_LOCAL" if get_settings().offline_only else "HYBRID",
        "phase": "Phase C – إدارة المكتب والقضايا",
        "metrics": {
            "total_users": total_users,
            "active_users": active_users,
            "total_branches": total_branches,
            "configured_roles": total_roles,
            "total_clients": total_clients,
            "cases_total": cases_total,
            "cases_active": cases_active,
            "cases_closed": cases_closed,
            "upcoming_sessions": upcoming_sessions,
            "overdue_tasks": overdue_tasks,
            "expiring_contracts_30d": expiring_contracts,
        },
        "breakdowns": {
            "cases_by_type": by_type,
            "cases_by_court": by_court,
        },
        "security": {
            "audit_chain_valid": audit_status["valid"],
            "audit_entries_count": audit_status["total_entries"],
            "idle_lock_minutes": get_settings().idle_lock_minutes,
        },
        "recent_activity": [
            {
                "seq_id": e.seq_id,
                "actor_username": e.actor_username,
                "action_type": e.action_type,
                "target_entity": e.target_entity,
                "created_at": e.created_at,
            }
            for e in recent_events
        ],
    }
