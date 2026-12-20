"""Local non-OS drive storage status and safe data migration endpoints."""

import os
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.database import get_db
from backend.core.storage_paths import (
    get_system_drive,
    is_on_system_drive,
    list_available_drives,
    migrate_data_root,
    read_configured_data_root,
)
from backend.models.core import User
from backend.security.rbac import get_current_user, require_permission
from backend.services.audit_service import record_audit_event

router = APIRouter(prefix="/storage", tags=["Safe Non-OS Storage"])


def _current_sqlite_db_path() -> Path:
    db_url = get_settings().db_url
    if db_url.startswith("sqlite:///"):
        return Path(db_url[len("sqlite:///"):]).resolve()
    return Path("./data/smart_lawyer.db").resolve()


def _current_data_root() -> Path:
    env_root = os.environ.get("SMART_LAWYER_DATA_ROOT", "").strip()
    if env_root:
        return Path(env_root)
    return Path(get_settings().vault_dir).resolve().parent


class StorageMigrateRequest(BaseModel):
    target_root: str = Field(min_length=3, max_length=300)
    allow_system_drive: bool = False


@router.get("/info")
def get_storage_info(
    _user: User = Depends(get_current_user),
):
    settings = get_settings()
    data_root = _current_data_root()
    sys_drv = get_system_drive()
    drives = list_available_drives(system_drive=sys_drv)
    configured = read_configured_data_root()
    on_sys = is_on_system_drive(data_root, sys_drv)
    return {
        "data_root": str(data_root),
        "db_path": str(_current_sqlite_db_path()),
        "vault_dir": str(Path(settings.vault_dir).resolve()),
        "backup_dir": str(Path(settings.backup_dir).resolve()),
        "system_drive": sys_drv,
        "on_system_drive": on_sys,
        "configured_next_root": configured or str(data_root),
        "available_drives": drives,
    }


@router.post("/migrate")
def migrate_storage_location(
    payload: StorageMigrateRequest,
    actor: User = Depends(require_permission("backup:manage")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    try:
        result = migrate_data_root(
            current_db_path=_current_sqlite_db_path(),
            current_vault_dir=Path(settings.vault_dir).resolve(),
            current_backup_dir=Path(settings.backup_dir).resolve(),
            target_root=payload.target_root,
            allow_system_drive=payload.allow_system_drive,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    record_audit_event(
        db,
        actor_user_id=actor.id,
        actor_username=actor.username,
        action_type="STORAGE_MIGRATED",
        target_entity="storage",
        details={
            "new_root": result["new_root"],
            "copied_vault_files": result["copied_vault_files"],
            "copied_backup_files": result["copied_backup_files"],
        },
    )
    db.commit()
    return result
