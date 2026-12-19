from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from backend.core.config import get_settings
from backend.core.database import get_db
from backend.models.core import AuditLog, Branch, Role, User
from backend.security.rbac import require_permission
from backend.services.audit_service import verify_audit_chain

router = APIRouter(prefix="/dashboard", tags=["Dashboard (Non-Financial)"])


@router.get("/summary")
def get_dashboard_summary(
    _actor: User = Depends(require_permission("dashboard:view")),
    db: Session = Depends(get_db),
):
    total_users = db.execute(select(func.count(User.id))).scalar_one()
    active_users = db.execute(select(func.count(User.id)).where(User.is_active.is_(True))).scalar_one()
    total_branches = db.execute(select(func.count(Branch.id))).scalar_one()
    total_roles = db.execute(select(func.count(Role.id))).scalar_one()
    audit_status = verify_audit_chain(db)

    recent_events = db.execute(
        select(AuditLog).order_by(AuditLog.seq_id.desc()).limit(10)
    ).scalars().all()

    return {
        "mode": "OFFLINE_LOCAL" if get_settings().offline_only else "HYBRID",
        "phase": "Phase B – نواة النظام",
        "metrics": {
            "total_users": total_users,
            "active_users": active_users,
            "total_branches": total_branches,
            "configured_roles": total_roles,
            "cases_total": 0,
            "cases_active": 0,
            "upcoming_sessions": 0,
            "overdue_tasks": 0,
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
