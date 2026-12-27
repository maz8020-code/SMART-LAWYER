"""Scheduled local AES-256-GCM Auto-Backup service with retention pruning."""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import threading
import time
from typing import Any

from cryptography.fernet import Fernet

from backend.core.config import get_settings
from backend.core.database import SessionLocal
from backend.models.backups import BackupRecord
from backend.services.audit_service import record_audit_event
from backend.services.backup_service import create_encrypted_backup
from backend.services.firm_settings_service import resolve_active_data_dir

logger = logging.getLogger(__name__)

DEFAULT_SCHEDULE: dict[str, Any] = {
    "enabled": False,
    "frequency": "DAILY",  # DAILY or WEEKLY
    "run_time": "02:00",  # HH:MM (24h local time)
    "weekday": 4,  # 0=Mon .. 6=Sun (4=Friday)
    "destination_dir": "",
    "retention_count": 7,
    "passphrase_enc": None,
    "last_run_at": None,
    "last_status": None,
    "last_error": None,
    "last_archive_filename": None,
}


def _schedule_file() -> Path:
    return resolve_active_data_dir() / "auto_backup_schedule.json"


def _fernet() -> Fernet:
    key_material = hashlib.sha256(get_settings().jwt_secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(key_material))


def _encrypt_passphrase(passphrase: str) -> str:
    return _fernet().encrypt(passphrase.encode("utf-8")).decode("ascii")


def _decrypt_passphrase(token: str) -> str:
    return _fernet().decrypt(token.encode("ascii")).decode("utf-8")


def load_backup_schedule(mask_secret: bool = True) -> dict[str, Any]:
    cfg = dict(DEFAULT_SCHEDULE)
    p = _schedule_file()
    if p.is_file():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
        except Exception:
            pass
    if not cfg.get("destination_dir"):
        cfg["destination_dir"] = str(Path(get_settings().backup_dir).resolve())
    has_passphrase = bool(cfg.get("passphrase_enc"))
    if mask_secret:
        cfg.pop("passphrase_enc", None)
    cfg["has_passphrase"] = has_passphrase
    return cfg


def save_backup_schedule(
    *,
    enabled: bool,
    frequency: str,
    run_time: str,
    weekday: int,
    destination_dir: str | None,
    retention_count: int,
    passphrase: str | None = None,
) -> dict[str, Any]:
    raw_cfg = load_backup_schedule(mask_secret=False)
    raw_cfg.pop("has_passphrase", None)

    freq = frequency.upper()
    if freq not in ("DAILY", "WEEKLY"):
        raise ValueError("التكرار يجب أن يكون DAILY أو WEEKLY.")
    if retention_count < 1 or retention_count > 60:
        raise ValueError("عدد النسخ المحتفظ بها يجب أن يكون بين 1 و 60.")
    if enabled and not passphrase and not raw_cfg.get("passphrase_enc"):
        raise ValueError("يجب تعيين كلمة مرور التشفير (8 أحرف على الأقل) لتفعيل النسخ الاحتياطي التلقائي.")

    raw_cfg["enabled"] = bool(enabled)
    raw_cfg["frequency"] = freq
    raw_cfg["run_time"] = run_time.strip() or "02:00"
    raw_cfg["weekday"] = int(weekday) % 7
    raw_cfg["destination_dir"] = (destination_dir or "").strip() or str(Path(get_settings().backup_dir).resolve())
    raw_cfg["retention_count"] = int(retention_count)
    if passphrase:
        if len(passphrase) < 8:
            raise ValueError("كلمة مرور التشفير يجب أن تكون 8 أحرف على الأقل.")
        raw_cfg["passphrase_enc"] = _encrypt_passphrase(passphrase)

    p = _schedule_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(raw_cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return load_backup_schedule(mask_secret=True)


def _prune_old_backups(dest_dir: Path, retention_count: int) -> list[str]:
    """Delete oldest .slbak files in dest_dir exceeding retention_count."""
    if not dest_dir.is_dir():
        return []
    files = sorted(dest_dir.glob("smart_lawyer_backup_*"), key=lambda x: x.stat().st_mtime, reverse=True)
    removed: list[str] = []
    for old in files[retention_count:]:
        try:
            old.unlink()
            removed.append(old.name)
        except OSError:
            pass
    return removed


def run_scheduled_backup_now(actor_user_id: str | None = None, actor_username: str = "auto_scheduler") -> dict[str, Any]:
    """Execute one encrypted backup using the saved schedule settings and prune old copies."""
    cfg = load_backup_schedule(mask_secret=False)
    enc_pass = cfg.get("passphrase_enc")
    if not enc_pass:
        raise ValueError("لم يتم حفظ كلمة مرور تشفير للنسخ التلقائي بعد.")
    passphrase = _decrypt_passphrase(enc_pass)
    dest_dir = Path(cfg["destination_dir"]).resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)

    db = SessionLocal()
    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        info = create_encrypted_backup(passphrase=passphrase, destination_dir=str(dest_dir))
        pruned = _prune_old_backups(dest_dir, int(cfg.get("retention_count", 7)))
        rec = BackupRecord(
            backup_type="SCHEDULED",
            destination_path=info["destination_path"],
            archive_filename=info["archive_filename"],
            size_bytes=info["size_bytes"],
            sha256_hash=info["sha256_hash"],
            encryption_algorithm="AES-256-GCM",
            status="COMPLETED",
            created_by_id=actor_user_id,
        )
        db.add(rec)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            action_type="AUTO_BACKUP_COMPLETED",
            target_entity="backup",
            target_id=rec.id,
            details={"filename": rec.archive_filename, "pruned": pruned},
        )
        db.commit()

        cfg.pop("has_passphrase", None)
        cfg["last_run_at"] = now_iso
        cfg["last_status"] = "COMPLETED"
        cfg["last_error"] = None
        cfg["last_archive_filename"] = rec.archive_filename
        _schedule_file().write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

        return {
            "id": rec.id,
            "archive_filename": rec.archive_filename,
            "destination_path": rec.destination_path,
            "size_bytes": rec.size_bytes,
            "sha256_hash": rec.sha256_hash,
            "pruned_files": pruned,
            "status": "COMPLETED",
        }
    except Exception as exc:
        cfg.pop("has_passphrase", None)
        cfg["last_run_at"] = now_iso
        cfg["last_status"] = "FAILED"
        cfg["last_error"] = str(exc)
        _schedule_file().write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        raise
    finally:
        db.close()


class _AutoBackupWorker:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="smart-lawyer-auto-backup", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _is_due(self, cfg: dict[str, Any], now_local: datetime) -> bool:
        if not cfg.get("enabled") or not cfg.get("passphrase_enc"):
            return False
        try:
            hh, mm = [int(x) for x in str(cfg.get("run_time", "02:00")).split(":")[:2]]
        except Exception:
            hh, mm = 2, 0
        if now_local.hour != hh or now_local.minute < mm:
            return False
        if cfg.get("frequency") == "WEEKLY" and now_local.weekday() != int(cfg.get("weekday", 4)):
            return False
        last_run = cfg.get("last_run_at")
        if last_run:
            try:
                last_dt = datetime.fromisoformat(last_run).astimezone()
                if last_dt.date() == now_local.date():
                    return False
            except Exception:
                pass
        return True

    def _loop(self) -> None:
        while not self._stop.wait(60.0):
            try:
                cfg = load_backup_schedule(mask_secret=False)
                if self._is_due(cfg, datetime.now().astimezone()):
                    run_scheduled_backup_now()
            except Exception as exc:
                logger.warning("Auto-backup cycle failed: %s", exc)


auto_backup_worker = _AutoBackupWorker()
