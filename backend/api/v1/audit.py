from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.core.database import get_db
from backend.models.core import AuditLog, User
from backend.security.rbac import require_permission
from backend.services.audit_service import verify_audit_chain

router = APIRouter(prefix="/audit-logs", tags=["Audit Log (Read-Only)"])


@router.get("")
def list_audit_logs(
    action_type: str | None = None,
    actor_username: str | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    _actor: User = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
):
    stmt = select(AuditLog).order_by(AuditLog.seq_id.desc()).limit(limit)
    if action_type:
        stmt = stmt.where(AuditLog.action_type == action_type)
    if actor_username:
        stmt = stmt.where(AuditLog.actor_username == actor_username.lower())

    rows = db.execute(stmt).scalars().all()
    return [
        {
            "seq_id": r.seq_id,
            "actor_user_id": r.actor_user_id,
            "actor_username": r.actor_username,
            "action_type": r.action_type,
            "target_entity": r.target_entity,
            "target_id": r.target_id,
            "details_json": r.details_json,
            "row_hash": r.row_hash,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/verify")
def verify_audit_log_integrity(
    _actor: User = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
):
    return verify_audit_chain(db)
