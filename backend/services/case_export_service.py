from __future__ import annotations

import hashlib
import io
import json
import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt


def _derive_key(passphrase: str, salt: bytes) -> bytes:
    kdf = Scrypt(salt=salt, length=32, n=2**14, r=8, p=1)
    return kdf.derive(passphrase.encode("utf-8"))


def build_encrypted_case_bundle(
    case_manifest: dict,
    dossier_pdf_bytes: bytes | None,
    document_files: list[tuple[str, bytes]],
    passphrase: str,
) -> tuple[bytes, str]:
    """Pack a single case (manifest + dossier PDF + original docs) into an AES-256-GCM .slcase file."""
    if len(passphrase.strip()) < 6:
        raise ValueError("كلمة مرور التشفير يجب أن تكون 6 أحرف على الأقل.")

    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "case_manifest.json",
            json.dumps(
                {
                    **case_manifest,
                    "exported_at": datetime.now(timezone.utc).isoformat(),
                    "format": "SMART_LAWYER_CASE_BUNDLE_V1",
                },
                ensure_ascii=False,
                indent=2,
            ),
        )
        if dossier_pdf_bytes:
            zf.writestr("Case_Dossier.pdf", dossier_pdf_bytes)
        for fname, blob in document_files:
            safe_name = Path(fname).name
            zf.writestr(f"documents/{safe_name}", blob)

    plain_zip = zbuf.getvalue()
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = _derive_key(passphrase.strip(), salt)
    ciphertext = AESGCM(key).encrypt(nonce, plain_zip, None)
    header = b"SLCASE1\x00" + salt + nonce
    payload = header + ciphertext
    sha256_hex = hashlib.sha256(payload).hexdigest()
    return payload, sha256_hex
