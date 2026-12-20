from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import zipfile
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from backend.core.config import get_settings

BACKUP_MAGIC = b"SLBKP01"  # 7-byte header


def _derive_key(passphrase: str, salt: bytes) -> bytes:
    if len(passphrase) < 8:
        raise ValueError("يجب أن تتكون عبارة تشفير النسخة الاحتياطية من 8 أحرف على الأقل.")
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=200_000)
    return kdf.derive(passphrase.encode("utf-8"))


def _resolve_sqlite_path(db_url: str) -> Path | None:
    if db_url.startswith("sqlite:///"):
        raw = db_url.split(":///", 1)[1]
        if raw and raw != ":memory:":
            return Path(raw).resolve()
    return None


def create_encrypted_backup(
    *,
    passphrase: str,
    destination_dir: str | None = None,
    db_url_override: str | None = None,
    vault_dir_override: str | None = None,
) -> dict:
    settings = get_settings()
    dest = Path(destination_dir or settings.backup_dir).resolve()
    dest.mkdir(parents=True, exist_ok=True)

    db_url = db_url_override or settings.db_url
    sqlite_path = _resolve_sqlite_path(db_url)
    vault_dir = Path(vault_dir_override or settings.vault_dir).resolve()

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    archive_name = f"smart_lawyer_backup_{ts}.slbkp"
    out_file = dest / archive_name

    # Build in-memory ZIP with safe SQLite online snapshot + vault files + manifest
    zip_buf = io.BytesIO()
    vault_files_count = 0
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        if sqlite_path and sqlite_path.exists():
            with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp_db:
                tmp_db_path = Path(tmp_db.name)
            try:
                src_conn = sqlite3.connect(str(sqlite_path))
                dst_conn = sqlite3.connect(str(tmp_db_path))
                src_conn.backup(dst_conn)
                dst_conn.close()
                src_conn.close()
                zf.write(tmp_db_path, "database/smart_lawyer.db")
            finally:
                if tmp_db_path.exists():
                    tmp_db_path.unlink()

        if vault_dir.exists():
            for root, _dirs, files in os.walk(vault_dir):
                for f in files:
                    full = Path(root) / f
                    rel = full.relative_to(vault_dir)
                    zf.write(full, str(Path("vault") / rel))
                    vault_files_count += 1

        manifest = {
            "app": settings.app_name,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "has_sqlite_db": bool(sqlite_path and sqlite_path.exists()),
            "vault_files_count": vault_files_count,
            "encryption": "AES-256-GCM",
        }
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))

    plaintext_zip = zip_buf.getvalue()
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = _derive_key(passphrase, salt)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext_zip, BACKUP_MAGIC)

    blob = BACKUP_MAGIC + salt + nonce + ciphertext
    out_file.write_bytes(blob)
    sha256_hex = hashlib.sha256(blob).hexdigest()

    return {
        "destination_path": str(out_file),
        "archive_filename": archive_name,
        "size_bytes": len(blob),
        "sha256_hash": sha256_hex,
        "vault_files_count": vault_files_count,
    }


def decrypt_and_verify_backup(backup_file: str, passphrase: str, expected_sha256: str | None = None) -> tuple[bytes, dict]:
    p = Path(backup_file)
    if not p.exists():
        raise FileNotFoundError("ملف النسخة الاحتياطية غير موجود.")

    blob = p.read_bytes()
    actual_sha = hashlib.sha256(blob).hexdigest()
    if expected_sha256 and actual_sha != expected_sha256:
        raise ValueError("فشل فحص سلامة النسخة الاحتياطية: البصمة الرقمية SHA-256 غير مطابقة.")

    if not blob.startswith(BACKUP_MAGIC):
        raise ValueError("تنسيق ملف النسخة الاحتياطية غير صالح.")

    offset = len(BACKUP_MAGIC)
    salt = blob[offset : offset + 16]
    nonce = blob[offset + 16 : offset + 28]
    ciphertext = blob[offset + 28 :]

    key = _derive_key(passphrase, salt)
    try:
        plaintext_zip = AESGCM(key).decrypt(nonce, ciphertext, BACKUP_MAGIC)
    except Exception as exc:
        raise ValueError("فشل فك تشفير النسخة الاحتياطية: عبارة المرور غير صحيحة أو الملف تالف.") from exc

    with zipfile.ZipFile(io.BytesIO(plaintext_zip), "r") as zf:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
    return plaintext_zip, manifest


def restore_encrypted_backup(
    *,
    backup_file: str,
    passphrase: str,
    target_dir: str,
    expected_sha256: str | None = None,
) -> dict:
    plaintext_zip, manifest = decrypt_and_verify_backup(backup_file, passphrase, expected_sha256)
    target = Path(target_dir).resolve()
    target.mkdir(parents=True, exist_ok=True)

    restored_files = []
    with zipfile.ZipFile(io.BytesIO(plaintext_zip), "r") as zf:
        for member in zf.namelist():
            if member == "manifest.json":
                continue
            # Prevent path traversal
            dest_path = (target / member).resolve()
            if not str(dest_path).startswith(str(target)):
                raise ValueError("تم رصد مسار غير آمن داخل النسخة الاحتياطية.")
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            dest_path.write_bytes(zf.read(member))
            restored_files.append(member)

    return {
        "restored": True,
        "target_dir": str(target),
        "restored_files_count": len(restored_files),
        "manifest": manifest,
    }
