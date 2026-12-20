from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
from backend.core.config import get_settings

ALLOWED_EXTENSIONS: dict[str, tuple[str, tuple[bytes, ...]]] = {
    ".pdf": ("application/pdf", (b"%PDF-",)),
    ".png": ("image/png", (b"\x89PNG\r\n\x1a\n",)),
    ".jpg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".jpeg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".tif": ("image/tiff", (b"II*\x00", b"MM\x00*")),
    ".tiff": ("image/tiff", (b"II*\x00", b"MM\x00*")),
    ".docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", (b"PK\x03\x04",)),
    ".xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", (b"PK\x03\x04",)),
    ".doc": ("application/msword", (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",)),
    ".wav": ("audio/wav", (b"RIFF",)),
    ".mp3": ("audio/mpeg", (b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")),
    ".mp4": ("video/mp4", (b"\x00\x00\x00",)),
}


def compute_bytes_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_file_sha256(file_path: str | Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_file_magic(filename: str, data: bytes) -> tuple[str, str]:
    """Validate allowed extension and file header magic bytes to prevent spoofing."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"نوع الملف غير مدعوم ({ext}).")
    if len(data) == 0:
        raise ValueError("الملف فارغ ولا يمكن أرشفته.")

    mime_type, signatures = ALLOWED_EXTENSIONS[ext]
    if not any(data.startswith(sig) for sig in signatures):
        raise ValueError(f"محتوى الملف لا يطابق الامتداد المعلن ({ext}) — تم رفضه أمنياً.")
    return ext, mime_type


def store_immutable_original(filename: str, data: bytes) -> tuple[str, str, str, str]:
    """Write original file once under vault/originals/YYYY/MM/<sha256>_<uniq><ext> as read-only."""
    ext, mime_type = validate_file_magic(filename, data)
    sha256_hex = compute_bytes_sha256(data)
    now = datetime.now(timezone.utc)
    vault_root = Path(get_settings().vault_dir) / "originals" / f"{now.year:04d}" / f"{now.month:02d}"
    vault_root.mkdir(parents=True, exist_ok=True)

    target = vault_root / f"{sha256_hex}{ext}"
    if not target.exists():
        with open(target, "wb") as f:
            f.write(data)
        try:
            os.chmod(target, 0o444)  # Read-only immutable original
        except OSError:
            pass
    else:
        # Ensure unique path per document record while preserving immutable copy
        idx = 1
        while (vault_root / f"{sha256_hex}_{idx}{ext}").exists():
            idx += 1
        target = vault_root / f"{sha256_hex}_{idx}{ext}"
        with open(target, "wb") as f:
            f.write(data)
        try:
            os.chmod(target, 0o444)
        except OSError:
            pass

    return str(target.resolve()), sha256_hex, ext, mime_type


def store_derivative_file(document_id: str, derivative_type: str, ext: str, data: bytes) -> tuple[str, str]:
    """Store derived artifact cleanly outside vault/originals/."""
    sha256_hex = compute_bytes_sha256(data)
    deriv_dir = Path(get_settings().vault_dir) / "derivatives" / document_id
    deriv_dir.mkdir(parents=True, exist_ok=True)
    target = deriv_dir / f"{derivative_type}_{sha256_hex[:12]}{ext}"
    with open(target, "wb") as f:
        f.write(data)
    return str(target.resolve()), sha256_hex


def resolve_vault_file(stored_path: str) -> Path:
    """Resolve a stored vault file path seamlessly even after moving SMART-LAWYER-DATA to another drive."""
    direct = Path(stored_path)
    if direct.is_file():
        return direct

    normalized = stored_path.replace("\\", "/")
    vault_root = Path(get_settings().vault_dir)
    for marker in ("/originals/", "/derivatives/", "originals/", "derivatives/"):
        idx = normalized.lower().find(marker)
        if idx != -1:
            rel = normalized[idx:].lstrip("/")
            candidate = vault_root / Path(rel)
            if candidate.is_file():
                return candidate

    # Fallback: match by filename inside current vault_dir/originals
    fname = Path(normalized).name
    if fname and vault_root.is_dir():
        for match in vault_root.rglob(fname):
            if match.is_file():
                return match
    return direct
