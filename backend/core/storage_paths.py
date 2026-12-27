"""Non-OS drive storage discovery, auto-recovery, and safe migration for SMART LAWYER."""

from __future__ import annotations

import ctypes
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
from typing import Any

DATA_FOLDER_NAME = "SMART-LAWYER-DATA"
CONFIG_FILENAME = "storage_config.json"


def get_system_drive() -> str:
    """Return the Windows OS drive letter (e.g. 'C:'), or '' on non-Windows unless overridden."""
    override = os.environ.get("SMART_LAWYER_SYSTEM_DRIVE")
    if override is not None:
        return override.strip().upper().rstrip("\\/")
    if sys.platform == "win32":
        return os.environ.get("SystemDrive", "C:").strip().upper().rstrip("\\/")
    return ""


def _extract_drive_letter(path_value: str | Path) -> str:
    raw = str(path_value).strip()
    m = re.match(r"^([A-Za-z]:)", raw)
    if m:
        return m.group(1).upper()
    try:
        resolved = str(Path(raw).resolve())
        m2 = re.match(r"^([A-Za-z]:)", resolved)
        if m2:
            return m2.group(1).upper()
    except OSError:
        pass
    return ""


def is_on_system_drive(path_value: str | Path, system_drive: str | None = None) -> bool:
    sys_drv = (system_drive if system_drive is not None else get_system_drive()).strip().upper().rstrip("\\/")
    if not sys_drv:
        return False
    drv = _extract_drive_letter(path_value)
    return bool(drv and drv == sys_drv)


def get_pointer_config_dir() -> Path:
    """Small metadata directory that stores only the pointer JSON and startup log."""
    env_cfg = os.environ.get("SMART_LAWYER_STORAGE_CONFIG_DIR")
    if env_cfg:
        p = Path(env_cfg)
        p.mkdir(parents=True, exist_ok=True)
        return p
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        p = Path(local_app_data) / "SMART-LAWYER"
    else:
        p = Path.home() / ".smart_lawyer"
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_pointer_config_path() -> Path:
    return get_pointer_config_dir() / CONFIG_FILENAME


def read_configured_data_root() -> str | None:
    cfg_path = get_pointer_config_path()
    if not cfg_path.is_file():
        return None
    try:
        payload = json.loads(cfg_path.read_text(encoding="utf-8"))
        val = str(payload.get("data_root", "")).strip()
        return val or None
    except Exception:
        return None


def write_configured_data_root(data_root: str | Path) -> Path:
    cfg_path = get_pointer_config_path()
    payload = {
        "data_root": str(data_root),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    cfg_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return cfg_path


def list_available_drives(system_drive: str | None = None) -> list[dict[str, Any]]:
    """List local fixed and removable drives on Windows, prioritizing non-OS fixed drives."""
    sys_drv = (system_drive if system_drive is not None else get_system_drive()).strip().upper().rstrip("\\/")
    drives: list[dict[str, Any]] = []

    if sys.platform == "win32":
        try:
            bitmask = ctypes.windll.kernel32.GetLogicalDrives()
            for idx in range(26):
                if not (bitmask & (1 << idx)):
                    continue
                letter = f"{chr(65 + idx)}:"
                root = f"{letter}\\"
                dtype = ctypes.windll.kernel32.GetDriveTypeW(root)
                # 3 = DRIVE_FIXED, 2 = DRIVE_REMOVABLE
                if dtype not in (2, 3):
                    continue
                try:
                    usage = shutil.disk_usage(root)
                    free_gb = round(usage.free / (1024 ** 3), 2)
                    total_gb = round(usage.total / (1024 ** 3), 2)
                except OSError:
                    continue
                drives.append({
                    "letter": letter,
                    "root": root,
                    "drive_type": "FIXED" if dtype == 3 else "REMOVABLE",
                    "is_system_drive": letter == sys_drv,
                    "free_gb": free_gb,
                    "total_gb": total_gb,
                    "recommended_path": f"{root}{DATA_FOLDER_NAME}",
                })
        except Exception:
            pass
    else:
        try:
            usage = shutil.disk_usage(Path.home())
            drives.append({
                "letter": "/",
                "root": "/",
                "drive_type": "FIXED",
                "is_system_drive": False,
                "free_gb": round(usage.free / (1024 ** 3), 2),
                "total_gb": round(usage.total / (1024 ** 3), 2),
                "recommended_path": str(Path.home() / DATA_FOLDER_NAME),
            })
        except OSError:
            pass

    # Sort: non-system FIXED first, then non-system REMOVABLE, then system drive last
    drives.sort(key=lambda d: (d["is_system_drive"], 0 if d["drive_type"] == "FIXED" else 1, d["letter"]))
    return drives


def _is_writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".smart_lawyer_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _copy_tree_safe(src_dir: Path, dst_dir: Path) -> int:
    """Copy files from src_dir to dst_dir without failing on read-only immutable originals."""
    copied = 0
    if not src_dir.is_dir():
        return 0
    dst_dir.mkdir(parents=True, exist_ok=True)
    for root, _dirs, files in os.walk(src_dir):
        rel_root = Path(root).relative_to(src_dir)
        target_parent = dst_dir / rel_root
        target_parent.mkdir(parents=True, exist_ok=True)
        for fname in files:
            src_file = Path(root) / fname
            dst_file = target_parent / fname
            if dst_file.exists():
                try:
                    if dst_file.stat().st_size == src_file.stat().st_size:
                        continue
                    os.chmod(dst_file, 0o666)
                except OSError:
                    pass
            shutil.copy2(src_file, dst_file)
            copied += 1
    return copied


def _copy_sqlite_online(src_db: Path, dst_db: Path) -> None:
    """Safely copy a live SQLite WAL database using the SQLite Online Backup API."""
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    if dst_db.exists():
        try:
            os.chmod(dst_db, 0o666)
        except OSError:
            pass
    src_conn = sqlite3.connect(str(src_db))
    try:
        dst_conn = sqlite3.connect(str(dst_db))
        try:
            src_conn.backup(dst_conn)
            dst_conn.commit()
        finally:
            dst_conn.close()
    finally:
        src_conn.close()


def resolve_and_prepare_data_root() -> dict[str, Any]:
    """Resolve the active data root, prioritizing non-OS drives and auto-migrating legacy C: data."""
    pointer_dir = get_pointer_config_dir()
    sys_drv = get_system_drive()
    migrated_from: str | None = None
    recovered_existing = False
    chosen_root: Path | None = None

    # 1. Explicit environment override
    env_root = os.environ.get("SMART_LAWYER_DATA_ROOT", "").strip()
    if env_root:
        chosen_root = Path(env_root)

    # 2. Existing pointer config
    if chosen_root is None:
        configured = read_configured_data_root()
        if configured:
            cand = Path(configured)
            if _is_writable_dir(cand):
                chosen_root = cand

    # 3. Auto-recovery: scan non-OS fixed drives for an existing SMART-LAWYER-DATA database
    #    (protects data seamlessly even after Windows on C: is formatted and reinstalled)
    drives = list_available_drives(system_drive=sys_drv)
    non_os_fixed = [d for d in drives if not d["is_system_drive"] and d["drive_type"] == "FIXED"]

    if chosen_root is None:
        for drv in non_os_fixed:
            cand = Path(drv["recommended_path"])
            if (cand / "data" / "smart_lawyer.db").is_file():
                chosen_root = cand
                recovered_existing = True
                write_configured_data_root(chosen_root)
                break

    # 4. Fresh install or automatic one-time migration off the Windows C: drive
    if chosen_root is None:
        for drv in non_os_fixed:
            cand = Path(drv["recommended_path"])
            if _is_writable_dir(cand):
                chosen_root = cand
                legacy_db = pointer_dir / "data" / "smart_lawyer.db"
                target_db = chosen_root / "data" / "smart_lawyer.db"
                if legacy_db.is_file() and not target_db.is_file():
                    _copy_sqlite_online(legacy_db, target_db)
                    _copy_tree_safe(pointer_dir / "vault", chosen_root / "vault")
                    _copy_tree_safe(pointer_dir / "backups", chosen_root / "backups")
                    migrated_from = str(pointer_dir)
                    try:
                        (pointer_dir / "MIGRATED_TO.txt").write_text(
                            f"SMART LAWYER data was automatically migrated to: {chosen_root}\n",
                            encoding="utf-8",
                        )
                    except OSError:
                        pass
                write_configured_data_root(chosen_root)
                break

    # 5. Fallback only if PC has a single C: partition with no other fixed drive
    if chosen_root is None:
        chosen_root = pointer_dir

    data_dir = chosen_root / "data"
    vault_dir = chosen_root / "vault"
    backup_dir = chosen_root / "backups"
    log_dir = chosen_root / "logs"
    for d in (data_dir, vault_dir, backup_dir, log_dir):
        d.mkdir(parents=True, exist_ok=True)

    return {
        "data_root": chosen_root,
        "data_dir": data_dir,
        "vault_dir": vault_dir,
        "backup_dir": backup_dir,
        "log_dir": log_dir,
        "on_system_drive": is_on_system_drive(chosen_root, sys_drv),
        "migrated_from": migrated_from,
        "recovered_existing": recovered_existing,
    }


def migrate_data_root(
    *,
    current_db_path: Path,
    current_vault_dir: Path,
    current_backup_dir: Path,
    target_root: str | Path,
    allow_system_drive: bool = False,
) -> dict[str, Any]:
    """Safely copy database, immutable vault, and backups to a new folder and update pointer config."""
    raw_target = str(target_root).strip()
    if not raw_target:
        raise ValueError("يرجى إدخال مسار مجلد صالح لحفظ البيانات.")

    sys_drv = get_system_drive()
    if not allow_system_drive and is_on_system_drive(raw_target, sys_drv):
        raise ValueError(
            f"لا يُسمح بحفظ القضايا والملفات والقوانين على قرص نظام ويندوز ({sys_drv}) لحمايتها من المسح عند الفرمتة. "
            "اختر قرصاً آخر مثل D:\\SMART-LAWYER-DATA أو E:\\SMART-LAWYER-DATA."
        )

    dst_root = Path(raw_target).expanduser()
    if not dst_root.is_absolute():
        raise ValueError("يرجى إدخال مسار كامل (مثل D:\\SMART-LAWYER-DATA).")

    if not _is_writable_dir(dst_root):
        raise ValueError(f"تعذر الكتابة في المسار المحدد ({dst_root}). تأكد من وجود القرص وصلاحيات الكتابة.")

    dst_data = dst_root / "data"
    dst_vault = dst_root / "vault"
    dst_backups = dst_root / "backups"
    dst_logs = dst_root / "logs"
    for d in (dst_data, dst_vault, dst_backups, dst_logs):
        d.mkdir(parents=True, exist_ok=True)

    dst_db = dst_data / "smart_lawyer.db"
    if current_db_path.is_file() and current_db_path.resolve() != dst_db.resolve():
        _copy_sqlite_online(current_db_path, dst_db)

    copied_vault = 0
    if current_vault_dir.is_dir() and current_vault_dir.resolve() != dst_vault.resolve():
        copied_vault = _copy_tree_safe(current_vault_dir, dst_vault)

    copied_backups = 0
    if current_backup_dir.is_dir() and current_backup_dir.resolve() != dst_backups.resolve():
        copied_backups = _copy_tree_safe(current_backup_dir, dst_backups)

    write_configured_data_root(dst_root)

    return {
        "new_root": str(dst_root),
        "db_path": str(dst_db),
        "vault_dir": str(dst_vault),
        "backup_dir": str(dst_backups),
        "copied_vault_files": copied_vault,
        "copied_backup_files": copied_backups,
        "on_system_drive": is_on_system_drive(dst_root, sys_drv),
        "restart_required": True,
        "message": (
            f"تم نقل القضايا والملفات والقوانين والنسخ الاحتياطية بنجاح إلى ({dst_root}). "
            "أعد تشغيل تطبيق المحامي الذكي لتفعيل المسار الجديد فوراً."
        ),
    }


def load_or_create_jwt_secret(data_dir: Path) -> str:
    """Persist a local 256-bit JWT signing secret inside data_dir so LAN sessions survive host restarts."""
    import secrets  # noqa: PLC0415

    data_dir.mkdir(parents=True, exist_ok=True)
    secret_file = data_dir / ".jwt_secret"
    if secret_file.is_file():
        existing = secret_file.read_text(encoding="utf-8").strip()
        if len(existing) >= 32:
            return existing
    token = secrets.token_hex(32)
    secret_file.write_text(token, encoding="utf-8")
    try:
        os.chmod(secret_file, 0o600)
    except OSError:
        pass
    return token


def ensure_local_tls_cert(data_dir: Path, lan_ips: list[str] | None = None) -> tuple[Path, Path]:
    """Generate a local self-signed TLS cert/key for optional Office LAN HTTPS mode."""
    from datetime import timedelta  # noqa: PLC0415
    import ipaddress  # noqa: PLC0415
    from cryptography import x509  # noqa: PLC0415
    from cryptography.hazmat.primitives import hashes, serialization  # noqa: PLC0415
    from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: PLC0415
    from cryptography.x509.oid import NameOID  # noqa: PLC0415

    cert_file = data_dir / "lan_cert.pem"
    key_file = data_dir / "lan_key.pem"
    if cert_file.is_file() and key_file.is_file():
        return cert_file, key_file

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, "SMART-LAWYER Local Office Host"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "SMART LAWYER Offline-First"),
    ])
    san_entries: list[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
    ]
    for ip_str in (lan_ips or []):
        try:
            san_entries.append(x509.IPAddress(ipaddress.ip_address(ip_str)))
        except ValueError:
            pass

    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1825))
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .sign(key, hashes.SHA256())
    )
    key_file.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    try:
        os.chmod(key_file, 0o600)
    except OSError:
        pass
    return cert_file, key_file
