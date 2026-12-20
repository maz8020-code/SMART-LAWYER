from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.core.database import get_db
from backend.models.backups import BackupRecord
from backend.models.core import User
from backend.security.rbac import require_permission
from backend.services.audit_service import record_audit_event
from backend.services.backup_service import (
    create_encrypted_backup,
    decrypt_and_verify_backup,
    restore_encrypted_backup,
)

router = APIRouter(prefix="/backups", tags=["Encrypted Local Backup & Recovery"])


class BackupCreateRequest(BaseModel):
    passphrase: str = Field(min_length=8, max_length=128)
    destination_dir: str | None = None
    backup_type: Literal["MANUAL", "SCHEDULED"] = "MANUAL"


class BackupVerifyRequest(BaseModel):
    passphrase: str = Field(min_length=8, max_length=128)


class BackupRestoreRequest(BaseModel):
    passphrase: str = Field(min_length=8, max_length=128)
    target_dir: str


@router.post("", status_code=status.HTTP_201_CREATED)
def run_local_backup(
    payload: BackupCreateRequest,
    actor: User = Depends(require_permission("backup:manage")),
    db: Session = Depends(get_db),
):
    try:
        info = create_encrypted_backup(
            passphrase=payload.passphrase,
            destination_dir=payload.destination_dir,
        )
        rec = BackupRecord(
            backup_type=payload.backup_type,
            destination_path=info["destination_path"],
            archive_filename=info["archive_filename"],
            size_bytes=info["size_bytes"],
            sha256_hash=info["sha256_hash"],
            encryption_algorithm="AES-256-GCM",
            status="COMPLETED",
            created_by_id=actor.id,
        )
        db.add(rec)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_username=actor.username,
            action_type="BACKUP_CREATED",
            target_entity="backup",
            target_id=rec.id,
            details={"filename": rec.archive_filename, "sha256": rec.sha256_hash},
        )
        db.commit()
        return {
            "id": rec.id,
            "archive_filename": rec.archive_filename,
            "destination_path": rec.destination_path,
            "size_bytes": rec.size_bytes,
            "sha256_hash": rec.sha256_hash,
            "encryption_algorithm": rec.encryption_algorithm,
            "status": rec.status,
        }
    except Exception as exc:
        rec = BackupRecord(
            backup_type=payload.backup_type,
            destination_path=payload.destination_dir or "",
            archive_filename="failed",
            size_bytes=0,
            status="FAILED",
            error_message=str(exc),
            created_by_id=actor.id,
        )
        db.add(rec)
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_username=actor.username,
            action_type="BACKUP_FAILED",
            target_entity="backup",
            details={"error": str(exc)},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"فشل النسخ الاحتياطي: {exc}")


@router.get("")
def list_backups(
    _actor: User = Depends(require_permission("backup:manage")),
    db: Session = Depends(get_db),
):
    rows = db.execute(select(BackupRecord).order_by(BackupRecord.created_at.desc())).scalars().all()
    return [
        {
            "id": r.id,
            "backup_type": r.backup_type,
            "archive_filename": r.archive_filename,
            "destination_path": r.destination_path,
            "size_bytes": r.size_bytes,
            "sha256_hash": r.sha256_hash,
            "status": r.status,
            "verified_restore_at": r.verified_restore_at,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/{backup_id}/verify")
def verify_backup(
    backup_id: str,
    payload: BackupVerifyRequest,
    _actor: User = Depends(require_permission("backup:manage")),
    db: Session = Depends(get_db),
):
    rec = db.execute(select(BackupRecord).where(BackupRecord.id == backup_id)).scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="سجل النسخة الاحتياطية غير موجود.")
    try:
        _zip_bytes, manifest = decrypt_and_verify_backup(rec.destination_path, payload.passphrase, rec.sha256_hash)
        return {"backup_id": rec.id, "integrity_valid": True, "manifest": manifest}
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/{backup_id}/restore")
def restore_backup(
    backup_id: str,
    payload: BackupRestoreRequest,
    actor: User = Depends(require_permission("backup:manage")),
    db: Session = Depends(get_db),
):
    rec = db.execute(select(BackupRecord).where(BackupRecord.id == backup_id)).scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="سجل النسخة الاحتياطية غير موجود.")
    try:
        result = restore_encrypted_backup(
            backup_file=rec.destination_path,
            passphrase=payload.passphrase,
            target_dir=payload.target_dir,
            expected_sha256=rec.sha256_hash,
        )
        rec.status = "VERIFIED_RESTORE"
        rec.verified_restore_at = datetime.now(timezone.utc)
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_username=actor.username,
            action_type="BACKUP_RESTORED_AND_VERIFIED",
            target_entity="backup",
            target_id=rec.id,
            details={"target_dir": result["target_dir"], "files": result["restored_files_count"]},
        )
        db.commit()
        return result
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
