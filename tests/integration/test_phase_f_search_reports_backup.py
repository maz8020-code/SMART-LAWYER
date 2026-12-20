from datetime import date
from pathlib import Path
import sqlite3
import tempfile
import time


def _setup_admin_and_lawyer(client):
    client.post(
        "/api/v1/auth/setup-initial-admin",
        json={"username": "sysadmin", "full_name": "مدير النظام", "password": "AdminPass#2026", "branch_name": "عدن"},
    )
    admin_hdr = {
        "Authorization": "Bearer "
        + client.post("/api/v1/auth/login", json={"username": "sysadmin", "password": "AdminPass#2026"}).json()["access_token"]
    }
    mgr = client.post(
        "/api/v1/users",
        headers=admin_hdr,
        json={"username": "mgr_f", "full_name": "مدير المكتب", "password": "MgrPass#2026", "role_code": "office_manager"},
    ).json()
    l_other = client.post(
        "/api/v1/users",
        headers=admin_hdr,
        json={"username": "lawyer_other", "full_name": "محامٍ آخر", "password": "LawPass#2026", "role_code": "lawyer"},
    ).json()
    mgr_hdr = {
        "Authorization": "Bearer "
        + client.post("/api/v1/auth/login", json={"username": "mgr_f", "password": "MgrPass#2026"}).json()["access_token"]
    }
    other_hdr = {
        "Authorization": "Bearer "
        + client.post("/api/v1/auth/login", json={"username": "lawyer_other", "password": "LawPass#2026"}).json()["access_token"]
    }
    return admin_hdr, mgr, mgr_hdr, other_hdr


def test_unified_search_acl_and_exportable_non_financial_reports(client):
    admin_hdr, mgr, mgr_hdr, other_hdr = _setup_admin_and_lawyer(client)

    cl = client.post("/api/v1/clients", headers=mgr_hdr, json={"full_name": "شركة الميناء الذهبي", "client_type": "COMPANY"}).json()
    case = client.post(
        "/api/v1/cases",
        headers=mgr_hdr,
        json={
            "case_number": "2026-UNI-88",
            "title": "نزاع الميناء البحري",
            "case_type": "تجاري",
            "legal_category": "بحري",
            "court_name": "المحكمة التجارية - عدن",
            "client_id": cl["id"],
            "lead_lawyer_id": mgr["id"],
        },
    ).json()
    client.post(
        "/api/v1/legal-library/articles",
        headers=mgr_hdr,
        json={
            "jurisdiction_code": "YE",
            "legislation_name": "القانون البحري اليمني",
            "article_number": "99",
            "article_text": "أحكام الميناء والنقل البحري.",
            "official_source": "الجريدة الرسمية",
            "legal_status": "IN_FORCE",
        },
    )

    # Manager finds case, client, and legal article via unified search
    t0 = time.perf_counter()
    res_mgr = client.get("/api/v1/search/unified?q=الميناء", headers=mgr_hdr)
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert res_mgr.status_code == 200
    assert elapsed_ms < 300.0
    body_mgr = res_mgr.json()
    assert len(body_mgr["results"]["cases"]) == 1
    assert len(body_mgr["results"]["clients"]) == 1
    assert len(body_mgr["results"]["legal_articles"]) == 1

    # Unauthorized lawyer MUST NOT see the restricted case in unified search
    res_other = client.get("/api/v1/search/unified?q=الميناء", headers=other_hdr).json()
    assert res_other["results"]["cases"] == []

    # Exportable reports (JSON, CSV with UTF-8 BOM, printable RTL HTML) — zero financial fields
    r_json = client.get("/api/v1/reports/cases?export_format=json", headers=mgr_hdr)
    assert r_json.status_code == 200 and r_json.json()["financial_data_excluded"] is True
    r_csv = client.get("/api/v1/reports/cases?export_format=csv", headers=mgr_hdr)
    assert r_csv.status_code == 200 and "2026-UNI-88" in r_csv.text
    r_html = client.get("/api/v1/reports/cases?export_format=html", headers=mgr_hdr)
    assert r_html.status_code == 200 and "dir='rtl'" in r_html.text


def test_encrypted_local_backup_verification_and_actual_restore(client):
    admin_hdr, _mgr, mgr_hdr, _other_hdr = _setup_admin_and_lawyer(client)
    client.post("/api/v1/clients", headers=mgr_hdr, json={"full_name": "موكل النسخ الاحتياطي", "client_type": "INDIVIDUAL"})

    with tempfile.TemporaryDirectory(prefix="sl_bkp_") as bkp_dir, tempfile.TemporaryDirectory(prefix="sl_restore_") as restore_dir:
        # Create encrypted AES-256-GCM backup
        bkp = client.post(
            "/api/v1/backups",
            headers=admin_hdr,
            json={"passphrase": "SuperStrongBackupPass#2026", "destination_dir": bkp_dir, "backup_type": "MANUAL"},
        )
        assert bkp.status_code == 201
        bkp_id = bkp.json()["id"]
        assert bkp.json()["encryption_algorithm"] == "AES-256-GCM"
        assert Path(bkp.json()["destination_path"]).exists()

        # Wrong passphrase MUST fail verification
        bad_v = client.post(f"/api/v1/backups/{bkp_id}/verify", headers=admin_hdr, json={"passphrase": "WrongPass#2026"})
        assert bad_v.status_code == 400

        # Correct passphrase verifies integrity
        ok_v = client.post(f"/api/v1/backups/{bkp_id}/verify", headers=admin_hdr, json={"passphrase": "SuperStrongBackupPass#2026"})
        assert ok_v.status_code == 200 and ok_v.json()["integrity_valid"] is True

        # Actual restore to clean directory and verify SQLite contents directly!
        rest = client.post(
            f"/api/v1/backups/{bkp_id}/restore",
            headers=admin_hdr,
            json={"passphrase": "SuperStrongBackupPass#2026", "target_dir": restore_dir},
        )
        assert rest.status_code == 200 and rest.json()["restored"] is True
        restored_db = Path(restore_dir) / "database" / "smart_lawyer.db"
        assert restored_db.exists()

        conn = sqlite3.connect(str(restored_db))
        names = [row[0] for row in conn.execute("SELECT full_name FROM clients").fetchall()]
        conn.close()
        assert "موكل النسخ الاحتياطي" in names
