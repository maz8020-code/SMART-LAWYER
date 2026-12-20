"""Tests for non-OS drive storage enforcement, vault path portability, and safe data migration."""

from pathlib import Path
from backend.core.config import get_settings
from backend.core.storage_paths import (
    is_on_system_drive,
    read_configured_data_root,
)
from backend.document_processing.vault import resolve_vault_file


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _bootstrap_admin(client) -> str:
    client.post(
        "/api/v1/auth/setup-initial-admin",
        json={
            "username": "sysadmin_storage",
            "full_name": "مدير النظام",
            "password": "StrongAdminPassword123!",
            "branch_name": "الفرع الرئيسي - عدن",
        },
    )
    res = client.post(
        "/api/v1/auth/login",
        json={"username": "sysadmin_storage", "password": "StrongAdminPassword123!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


def test_system_drive_detection():
    assert is_on_system_drive(r"C:\Users\Mazen\AppData\Local\SMART-LAWYER", "C:") is True
    assert is_on_system_drive(r"c:\SMART-LAWYER-DATA", "C:") is True
    assert is_on_system_drive(r"D:\SMART-LAWYER-DATA", "C:") is False
    assert is_on_system_drive(r"F:\OfficeData\SMART-LAWYER-DATA", "C:") is False


def test_storage_info_and_migration_blocks_os_drive(client, tmp_path, monkeypatch):
    token = _bootstrap_admin(client)
    monkeypatch.setenv("SMART_LAWYER_SYSTEM_DRIVE", "C:")
    monkeypatch.setenv("SMART_LAWYER_STORAGE_CONFIG_DIR", str(tmp_path / "cfg"))

    info_res = client.get("/api/v1/storage/info", headers=_auth_header(token))
    assert info_res.status_code == 200
    body = info_res.json()
    assert body["system_drive"] == "C:"
    assert "data_root" in body
    assert isinstance(body["available_drives"], list)

    # Attempt to migrate onto Windows C: drive must be blocked (400)
    blocked = client.post(
        "/api/v1/storage/migrate",
        headers=_auth_header(token),
        json={"target_root": r"C:\SMART-LAWYER-DATA", "allow_system_drive": False},
    )
    assert blocked.status_code == 400
    assert "قرص نظام ويندوز" in blocked.json()["detail"]

    # Create a real file in current vault and migrate to a clean non-OS folder
    settings = get_settings()
    vault_orig = Path(settings.vault_dir) / "originals" / "2026" / "12"
    vault_orig.mkdir(parents=True, exist_ok=True)
    sample_pdf = vault_orig / "sample_case_doc.pdf"
    sample_pdf.write_bytes(b"%PDF-1.4\n%test\n")

    # On Windows CI runners tmp_path is on C:, so simulate OS drive Z: for the valid non-OS migration step
    monkeypatch.setenv("SMART_LAWYER_SYSTEM_DRIVE", "Z:")
    new_root = tmp_path / "D_DRIVE_SMART_LAWYER_DATA"
    ok = client.post(
        "/api/v1/storage/migrate",
        headers=_auth_header(token),
        json={"target_root": str(new_root), "allow_system_drive": False},
    )
    assert ok.status_code == 200, ok.text
    res_data = ok.json()
    assert res_data["restart_required"] is True
    assert (new_root / "data" / "smart_lawyer.db").is_file()
    assert (new_root / "vault" / "originals" / "2026" / "12" / "sample_case_doc.pdf").is_file()
    assert read_configured_data_root() == str(new_root)


def test_resolve_vault_file_after_drive_relocation(tmp_path, monkeypatch):
    new_vault = tmp_path / "relocated_vault"
    target = new_vault / "originals" / "2026" / "12" / "law_123.pdf"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"%PDF-1.4\n%law\n")

    monkeypatch.setattr(get_settings(), "vault_dir", str(new_vault))
    legacy_windows_path = r"C:\Users\Admin\AppData\Local\SMART-LAWYER\vault\originals\2026\12\law_123.pdf"
    resolved = resolve_vault_file(legacy_windows_path)
    assert resolved == target
    assert resolved.is_file()


def test_read_only_user_cannot_migrate_storage(client, tmp_path):
    admin_token = _bootstrap_admin(client)
    create_u = client.post(
        "/api/v1/users",
        headers=_auth_header(admin_token),
        json={
            "username": "ro_storage_check",
            "full_name": "مستخدم قراءة فقط",
            "password": "ReadOnlyPass123!",
            "role_code": "read_only",
        },
    )
    assert create_u.status_code == 201
    ro_login = client.post(
        "/api/v1/auth/login",
        json={"username": "ro_storage_check", "password": "ReadOnlyPass123!"},
    )
    ro_token = ro_login.json()["access_token"]

    denied = client.post(
        "/api/v1/storage/migrate",
        headers=_auth_header(ro_token),
        json={"target_root": str(tmp_path / "denied_root"), "allow_system_drive": False},
    )
    assert denied.status_code == 403
