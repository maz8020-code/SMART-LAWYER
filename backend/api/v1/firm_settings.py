"""Firm Identity Settings & Office LAN HTTPS UI management endpoints."""

from __future__ import annotations

import os
from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.storage_paths import ensure_local_tls_cert
from backend.models.core import User, UserSession
from backend.security.rbac import get_current_user
from backend.services.audit_service import record_audit_event
from backend.services.firm_settings_service import (
    get_firm_logo_path,
    get_lan_cert_info,
    load_firm_settings,
    resolve_active_data_dir,
    save_firm_logo,
    save_firm_settings,
)

router = APIRouter(prefix="/settings", tags=["Firm Identity & LAN HTTPS Settings"])


def _require_admin_or_manager(current: tuple[User, UserSession] = Depends(get_current_user)) -> User:
    user, _ = current
    if user.role.code not in ("system_admin", "office_manager"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="تعديل إعدادات هوية المكتب والشبكة متاح فقط لمدير النظام أو مدير المكتب.",
        )
    return user


class FirmSettingsUpdate(BaseModel):
    firm_name: str | None = Field(default=None, max_length=200)
    managing_lawyer: str | None = Field(default=None, max_length=160)
    license_number: str | None = Field(default=None, max_length=80)
    address: str | None = Field(default=None, max_length=300)
    phone: str | None = Field(default=None, max_length=60)
    email: str | None = Field(default=None, max_length=160)
    footer_note: str | None = Field(default=None, max_length=250)


class LanHttpsUpdate(BaseModel):
    enabled: bool


@router.get("/firm")
def get_firm_identity(
    _current: tuple[User, UserSession] = Depends(get_current_user),
):
    return load_firm_settings()


@router.put("/firm")
def update_firm_identity(
    payload: FirmSettingsUpdate,
    actor: User = Depends(_require_admin_or_manager),
    db: Session = Depends(get_db),
):
    updated = save_firm_settings(payload.model_dump(exclude_none=True))
    record_audit_event(
        db,
        actor_user_id=actor.id,
        actor_username=actor.username,
        action_type="FIRM_IDENTITY_UPDATED",
        target_entity="settings",
        details={"firm_name": updated.get("firm_name")},
    )
    db.commit()
    return updated


@router.post("/firm/logo")
async def upload_firm_logo(
    file: UploadFile = File(...),
    actor: User = Depends(_require_admin_or_manager),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    ext = Path(file.filename or "logo.png").suffix or ".png"
    try:
        updated = save_firm_logo(raw, ext)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    record_audit_event(
        db,
        actor_user_id=actor.id,
        actor_username=actor.username,
        action_type="FIRM_LOGO_UPDATED",
        target_entity="settings",
        details={"filename": updated.get("logo_filename"), "size_bytes": len(raw)},
    )
    db.commit()
    return updated


@router.get("/firm/logo")
def get_firm_logo(
    _current: tuple[User, UserSession] = Depends(get_current_user),
):
    p = get_firm_logo_path()
    if p is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="لم يتم رفع شعار للمكتب بعد.")
    media = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
    return FileResponse(path=str(p), media_type=media)


@router.get("/lan-https")
def get_lan_https_status(
    _current: tuple[User, UserSession] = Depends(get_current_user),
):
    from backend.main import _detect_local_lan_ips  # noqa: PLC0415

    cfg = load_firm_settings()
    cert_info = get_lan_cert_info()
    port = int(os.environ.get("SMART_LAWYER_PORT", "8765"))
    ips = _detect_local_lan_ips()
    return {
        "enabled": bool(cfg.get("lan_https_enabled", False)),
        "cert_exists": cert_info["cert_exists"],
        "cert_sha256": cert_info["cert_sha256"],
        "lan_urls_https": [f"https://{ip}:{port}" for ip in ips],
        "local_url_https": f"https://127.0.0.1:{port}",
        "note_ar": "عند تفعيل الاتصال المشفّر (HTTPS) أعد تشغيل البرنامج ليعمل على المنفذ المشفّر، ونزّل الشهادة لتثبيتها على الأجهزة الموثوقة في المكتب.",
    }


@router.put("/lan-https")
def set_lan_https_status(
    payload: LanHttpsUpdate,
    actor: User = Depends(_require_admin_or_manager),
    db: Session = Depends(get_db),
):
    from backend.main import _detect_local_lan_ips  # noqa: PLC0415

    if payload.enabled:
        ensure_local_tls_cert(resolve_active_data_dir(), _detect_local_lan_ips())
    save_firm_settings({"lan_https_enabled": payload.enabled})
    record_audit_event(
        db,
        actor_user_id=actor.id,
        actor_username=actor.username,
        action_type="LAN_HTTPS_TOGGLED",
        target_entity="settings",
        details={"enabled": payload.enabled},
    )
    db.commit()
    return get_lan_https_status((actor, None))  # type: ignore[arg-type]


@router.get("/lan-https/cert")
def download_lan_https_cert(
    _current: tuple[User, UserSession] = Depends(get_current_user),
):
    from backend.main import _detect_local_lan_ips  # noqa: PLC0415

    cert_file, _ = ensure_local_tls_cert(resolve_active_data_dir(), _detect_local_lan_ips())
    return FileResponse(
        path=str(cert_file),
        media_type="application/x-x509-ca-cert",
        filename="SMART-LAWYER-LAN-Cert.crt",
    )
