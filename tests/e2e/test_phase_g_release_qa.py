"""Phase G – Release QA, Security Hardening, Scope Compliance & Full E2E Verification."""

from pathlib import Path
import time
import pytest
from backend.core.config import Settings
from sqlalchemy import select
from backend.core.database import Base
from backend.models.documents import Document


FORBIDDEN_FINANCIAL_TERMS = (
    "fee", "fees", "expense", "expenses", "revenue", "revenues",
    "invoice", "billing", "accounting", "payment", "payments",
    "أتعاب", "مصروفات", "إيرادات",
)


def _setup_roles(client):
    r = client.post(
        "/api/v1/auth/setup-initial-admin",
        json={
            "username": "qa_admin",
            "full_name": "مدير النظام والجودة",
            "password": "QaAdmin!2026#Secure",
            "branch_name": "عدن",
        },
    )
    assert r.status_code == 201, r.text
    admin_hdr = {
        "Authorization": "Bearer "
        + client.post("/api/v1/auth/login", json={"username": "qa_admin", "password": "QaAdmin!2026#Secure"}).json()["access_token"]
    }
    mgr = client.post(
        "/api/v1/users",
        headers=admin_hdr,
        json={
            "username": "qa_manager",
            "full_name": "مدير المكتب القانوني",
            "password": "QaManager!2026#Secure",
            "role_code": "office_manager",
        },
    )
    assert mgr.status_code == 201, mgr.text
    mgr_hdr = {
        "Authorization": "Bearer "
        + client.post("/api/v1/auth/login", json={"username": "qa_manager", "password": "QaManager!2026#Secure"}).json()["access_token"]
    }
    return admin_hdr, mgr.json(), mgr_hdr


def test_phase_g_strict_v1_scope_no_financial_or_cloud_modules(client):
    """Verify v1.0 strictly excludes Fees, Expenses, Revenues, and Cloud DBs."""
    h = client.get("/api/v1/health")
    assert h.status_code == 200
    body = h.json()
    assert body["version"].startswith(("1.", "2."))
    assert body["offline_only"] is True

    schema = client.get("/openapi.json").json()
    paths = list(schema.get("paths", {}).keys())
    assert len(paths) >= 40
    for path in paths:
        lowered = path.lower()
        for term in FORBIDDEN_FINANCIAL_TERMS:
            assert term not in lowered, f"Forbidden financial route detected in v1.0: {path}"

    table_names = list(Base.metadata.tables.keys())
    assert len(table_names) >= 15
    for tbl in table_names:
        lowered = tbl.lower()
        for term in FORBIDDEN_FINANCIAL_TERMS:
            assert term not in lowered, f"Forbidden financial table detected in v1.0: {tbl}"

    for bad_url in (
        "postgresql://user:pass@db.supabase.co:5432/postgres",
        "postgresql://user:pass@ep-cool.neon.tech/neondb",
        "postgresql://user:pass@rds.amazonaws.com/law",
    ):
        s = Settings(db_url=bad_url, offline_only=True)
        with pytest.raises(ValueError):
            s.validate_local_only()


def test_phase_g_security_hardening_auth_rbac_sqli_and_path_traversal(client, db_session):
    """Verify 401/403 enforcement, separation of duties, forged JWT rejection, SQLi safety & path traversal defense."""
    admin_hdr, mgr, mgr_hdr = _setup_roles(client)

    # 1. Unauthenticated requests blocked (401)
    for ep in ("/api/v1/users", "/api/v1/cases", "/api/v1/audit-logs", "/api/v1/backups", "/api/v1/search/unified?q=test"):
        resp = client.get(ep)
        assert resp.status_code == 401, f"Expected 401 on {ep}, got {resp.status_code}"

    # 2. Tampered / forged JWT rejected (401)
    bad_hdr = {"Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiI5OTkifQ.forgedsignature"}
    assert client.get("/api/v1/cases", headers=bad_hdr).status_code == 401

    # 3. Least-privilege: lawyer blocked from admin/audit/backup routes (403)
    create_u = client.post(
        "/api/v1/users",
        headers=admin_hdr,
        json={
            "username": "qa_lawyer",
            "full_name": "محامٍ اختباري",
            "password": "QaUser!2026#Secure",
            "role_code": "lawyer",
        },
    )
    assert create_u.status_code == 201, create_u.text
    u_login = client.post(
        "/api/v1/auth/login",
        json={"username": "qa_lawyer", "password": "QaUser!2026#Secure"},
    )
    u_hdr = {"Authorization": f"Bearer {u_login.json()['access_token']}"}
    assert client.get("/api/v1/users", headers=u_hdr).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=u_hdr).status_code == 403
    assert client.get("/api/v1/backups", headers=u_hdr).status_code == 403

    # 4. SQL injection payload in unified search returns 200 safely without leaking unauthorized cases
    cl = client.post(
        "/api/v1/clients",
        headers=mgr_hdr,
        json={"full_name": "شركة عدن التجارية", "client_type": "COMPANY", "national_id": "YE-99887766"},
    ).json()
    case_r = client.post(
        "/api/v1/cases",
        headers=mgr_hdr,
        json={
            "case_number": "2026/QA-01",
            "title": "نزاع تجاري سري للغاية",
            "case_type": "تجاري",
            "legal_category": "شركات",
            "client_id": cl["id"],
            "court_name": "المحكمة التجارية الابتدائية - عدن",
            "lead_lawyer_id": mgr["id"],
        },
    )
    assert case_r.status_code == 201, case_r.text
    sqli = client.get("/api/v1/search/unified?q=%27%20OR%201=1%20--", headers=u_hdr)
    assert sqli.status_code == 200
    assert sqli.json()["total_hits"] == 0

    # 5. Path traversal filename on document upload cannot escape vault directory
    pdf_bytes = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
    case_id = case_r.json()["id"]
    up = client.post(
        "/api/v1/documents/upload",
        headers=mgr_hdr,
        data={"case_id": str(case_id), "title": "مستند اختبار أمني", "category": "evidence"},
        files={"file": ("../../outside_escape.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 201, up.text
    doc_row = db_session.execute(select(Document).where(Document.id == up.json()["id"])).scalar_one()
    stored_path = Path(doc_row.immutable_vault_path).resolve()
    assert "outside_escape" not in str(stored_path)
    assert "originals" in stored_path.parts


def test_phase_g_full_e2e_workflow_and_audit_chain_integrity(client, tmp_path):
    """Full end-to-end law firm journey across Phases B -> F with hash-chain audit verification."""
    admin_hdr, mgr, mgr_hdr = _setup_roles(client)

    # 1. Client + Case + Court Session
    cl = client.post(
        "/api/v1/clients",
        headers=mgr_hdr,
        json={"full_name": "عبدالله صالح المعمري", "client_type": "INDIVIDUAL", "national_id": "0102030405"},
    ).json()
    case_r = client.post(
        "/api/v1/cases",
        headers=mgr_hdr,
        json={
            "case_number": "2026/E2E-100",
            "title": "دعوى إثبات ملكية عقار - خور مكسر",
            "case_type": "مدني",
            "legal_category": "عقاري",
            "client_id": cl["id"],
            "court_name": "محكمة صيرة الابتدائية - عدن",
            "lead_lawyer_id": mgr["id"],
        },
    )
    assert case_r.status_code == 201, case_r.text
    case = case_r.json()

    sess = client.post(
        "/api/v1/sessions",
        headers=mgr_hdr,
        json={
            "case_id": case["id"],
            "session_date": "2026-12-28",
            "session_time": "09:30",
            "court_name": "محكمة صيرة الابتدائية - عدن",
            "purpose": "تقديم المستندات والرد على الدعوى",
        },
    )
    assert sess.status_code == 201, sess.text

    # 2. Immutable Document Upload + SHA-256 Integrity Check
    pdf_bytes = b"%PDF-1.4\n% Smart Lawyer E2E\n%%EOF\n"
    doc_r = client.post(
        "/api/v1/documents/upload",
        headers=mgr_hdr,
        data={"case_id": str(case["id"]), "title": "بصيرة ملكية أصلية", "category": "deed"},
        files={"file": ("deed.pdf", pdf_bytes, "application/pdf")},
    )
    assert doc_r.status_code == 201, doc_r.text
    doc = doc_r.json()
    integrity = client.get(f"/api/v1/documents/{doc['id']}/verify-integrity", headers=mgr_hdr)
    assert integrity.status_code == 200
    assert integrity.json()["intact"] is True

    # 3. Yemeni Legal Library guardrail (unsourced IN_FORCE downgraded to UNVERIFIED)
    art = client.post(
        "/api/v1/legal-library/articles",
        headers=mgr_hdr,
        json={
            "jurisdiction_code": "YE",
            "legislation_name": "القانون المدني اليمني",
            "article_number": "1150",
            "article_text": "نص تجريبي بدون مصدر رسمي",
            "legal_status": "IN_FORCE",
        },
    )
    assert art.status_code == 201, art.text
    assert art.json()["legal_status"] == "UNVERIFIED"

    # 4. External AI Kill-Switch Enforcement
    ai_block = client.post(
        "/api/v1/ai/check-authorization",
        headers=mgr_hdr,
        json={"provider_id": "external_gemini", "explicit_client_data_consent": True, "prompt_summary": "اختبار مفتاح الإيقاف المحلي"},
    )
    assert ai_block.status_code == 403

    # 5. Unified Search performance (<300ms) & Exportable Non-Financial Reports
    t0 = time.perf_counter()
    sr = client.get("/api/v1/search/unified?q=%D8%AE%D9%88%D8%B1", headers=mgr_hdr)
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert sr.status_code == 200
    assert sr.json()["total_hits"] >= 1
    assert elapsed_ms < 300.0, f"Unified search exceeded 300ms target: {elapsed_ms:.1f}ms"

    for fmt in ("json", "csv", "html"):
        rep = client.get(f"/api/v1/reports/cases?format={fmt}", headers=mgr_hdr)
        assert rep.status_code == 200

    # 6. Encrypted Local Backup (AES-256-GCM) + Actual Restore Verification
    bkp = client.post(
        "/api/v1/backups",
        headers=admin_hdr,
        json={"passphrase": "E2E-Release-Passphrase#2026", "notes": "اختبار إطلاق الإصدار 1.0.0"},
    )
    assert bkp.status_code == 201, bkp.text
    bkp_id = bkp.json()["id"]
    restore_dir = tmp_path / "e2e_restored"
    res = client.post(
        f"/api/v1/backups/{bkp_id}/restore",
        headers=admin_hdr,
        json={"passphrase": "E2E-Release-Passphrase#2026", "target_dir": str(restore_dir)},
    )
    assert res.status_code == 200, res.text
    assert res.json()["restored_files_count"] >= 1
    assert len(list(restore_dir.rglob("*.db"))) >= 1

    # 7. Append-Only SHA-256 Hash-Chained Audit Log Integrity
    audit_verify = client.get("/api/v1/audit-logs/verify", headers=admin_hdr)
    assert audit_verify.status_code == 200
    assert audit_verify.json()["valid"] is True
    assert audit_verify.json()["total_entries"] >= 5
