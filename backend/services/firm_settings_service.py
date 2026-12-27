"""Persistent local Firm Identity & LAN HTTPS configuration stored outside C:."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from backend.core.config import get_settings

DEFAULT_FIRM_SETTINGS: dict[str, Any] = {
    "firm_name": "مكتب المحاماة والاستشارات القانونية",
    "managing_lawyer": "",
    "license_number": "",
    "address": "",
    "phone": "",
    "email": "",
    "footer_note": "صادر عن نظام المحامي الذكي (SMART LAWYER) — محلي بالكامل",
    "logo_filename": None,
    "lan_https_enabled": False,
}


def resolve_active_data_dir() -> Path:
    """Resolve the active local data directory (non-OS drive in production, ./data in dev/tests)."""
    data_root = os.environ.get("SMART_LAWYER_DATA_ROOT")
    if data_root:
        d = Path(data_root) / "data"
        d.mkdir(parents=True, exist_ok=True)
        return d
    db_url = get_settings().db_url
    if db_url.startswith("sqlite:///"):
        raw = db_url.replace("sqlite:///", "", 1)
        p = Path(raw).resolve().parent
        p.mkdir(parents=True, exist_ok=True)
        return p
    d = Path("./data").resolve()
    d.mkdir(parents=True, exist_ok=True)
    return d


def _settings_file() -> Path:
    return resolve_active_data_dir() / "firm_settings.json"


def load_firm_settings() -> dict[str, Any]:
    path = _settings_file()
    merged = dict(DEFAULT_FIRM_SETTINGS)
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                merged.update(raw)
        except Exception:
            pass
    logo_path = get_firm_logo_path(merged)
    merged["has_logo"] = logo_path is not None
    return merged


def save_firm_settings(updates: dict[str, Any]) -> dict[str, Any]:
    current = load_firm_settings()
    current.pop("has_logo", None)
    for k, v in updates.items():
        if k in DEFAULT_FIRM_SETTINGS and v is not None:
            current[k] = v
    path = _settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    return load_firm_settings()


def save_firm_logo(file_bytes: bytes, ext: str) -> dict[str, Any]:
    clean_ext = ext.lower().lstrip(".")
    if clean_ext not in ("png", "jpg", "jpeg"):
        raise ValueError("يُسمح فقط برفع شعار بصيغة PNG أو JPG.")
    if len(file_bytes) > 3 * 1024 * 1024:
        raise ValueError("حجم الشعار يتجاوز الحد الأقصى المسموح (3 ميجابايت).")
    data_dir = resolve_active_data_dir()
    # Remove any old logo files
    for old_ext in ("png", "jpg", "jpeg"):
        old_file = data_dir / f"firm_logo.{old_ext}"
        if old_file.is_file():
            try:
                old_file.unlink()
            except OSError:
                pass
    filename = f"firm_logo.{clean_ext}"
    (data_dir / filename).write_bytes(file_bytes)
    return save_firm_settings({"logo_filename": filename})


def get_firm_logo_path(settings_dict: dict[str, Any] | None = None) -> Path | None:
    cfg = settings_dict if settings_dict is not None else load_firm_settings()
    fname = cfg.get("logo_filename")
    if not fname:
        return None
    p = resolve_active_data_dir() / Path(fname).name
    return p if p.is_file() else None


def get_lan_cert_info() -> dict[str, Any]:
    data_dir = resolve_active_data_dir()
    cert_file = data_dir / "lan_cert.pem"
    key_file = data_dir / "lan_key.pem"
    exists = cert_file.is_file() and key_file.is_file()
    fingerprint = None
    if exists:
        fingerprint = hashlib.sha256(cert_file.read_bytes()).hexdigest()
    return {
        "cert_exists": exists,
        "cert_path": str(cert_file) if exists else None,
        "cert_sha256": fingerprint,
    }
