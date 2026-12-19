from datetime import datetime, timezone
import json
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.models.core import AuditLog
from backend.security.crypto import compute_audit_hash

GENESIS_HASH = "0" * 64


def _iso_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")


def record_audit_event(
    db: Session,
    *,
    actor_user_id: str | None,
    actor_username: str,
    action_type: str,
    target_entity: str,
    target_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    last_entry = db.execute(
        select(AuditLog).order_by(AuditLog.seq_id.desc()).limit(1)
    ).scalar_one_or_none()
    prev_hash = last_entry.row_hash if last_entry else GENESIS_HASH

    created_at = datetime.now(timezone.utc)
    details_json = json.dumps(details, ensure_ascii=False, sort_keys=True) if details else None

    row_hash = compute_audit_hash(
        prev_hash=prev_hash,
        actor_user_id=actor_user_id,
        actor_username=actor_username,
        action_type=action_type,
        target_entity=target_entity,
        target_id=target_id,
        details_json=details_json,
        created_at_iso=_iso_utc(created_at),
    )

    entry = AuditLog(
        actor_user_id=actor_user_id,
        actor_username=actor_username,
        action_type=action_type,
        target_entity=target_entity,
        target_id=target_id,
        details_json=details_json,
        prev_hash=prev_hash,
        row_hash=row_hash,
        created_at=created_at,
    )
    db.add(entry)
    db.flush()
    return entry


def verify_audit_chain(db: Session) -> dict[str, Any]:
    rows = db.execute(select(AuditLog).order_by(AuditLog.seq_id.asc())).scalars().all()
    expected_prev = GENESIS_HASH

    for row in rows:
        if row.prev_hash != expected_prev:
            return {
                "valid": False,
                "total_entries": len(rows),
                "broken_at_seq_id": row.seq_id,
                "reason": "prev_hash_mismatch",
            }
        recalculated = compute_audit_hash(
            prev_hash=row.prev_hash,
            actor_user_id=row.actor_user_id,
            actor_username=row.actor_username,
            action_type=row.action_type,
            target_entity=row.target_entity,
            target_id=row.target_id,
            details_json=row.details_json,
            created_at_iso=_iso_utc(row.created_at),
        )
        if recalculated != row.row_hash:
            return {
                "valid": False,
                "total_entries": len(rows),
                "broken_at_seq_id": row.seq_id,
                "reason": "row_hash_tampered",
            }
        expected_prev = row.row_hash

    return {
        "valid": True,
        "total_entries": len(rows),
        "broken_at_seq_id": None,
        "reason": None,
    }
