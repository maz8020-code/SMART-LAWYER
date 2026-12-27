"""Security hardening regression suite for SMART LAWYER v1.6.0."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path

from backend.core.config import get_settings
from backend.core.storage_paths import ensure_local_tls_cert, load_or_create_jwt_secret
from backend.document_processing.vault import resolve_vault_file


def _make_pdf(body: bytes = b"%v16-test") -> bytes:
    return (
        b"%PDF-1.4\n1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n"
        + body
        + b"\n%%EOF\n"
    )


def _setup_admin_and_users(client):
    client.post(
        "/api/v1/auth/setup-initial-admin",
        json={"username": "admin_v16", "full_name": "مدير النظام", "password": "StrongPassword!123", "branch_name": "عدن"},
    )
    admin_tok = client.post("/api/v1/auth/login", json={"username": "admin_v16", "password": "StrongPassword!123"}).json()["access_token"]
    admin_h = {"Authorization": f"Bearer {admin_tok}"}

    mgr = client.post(
        "/api/v1/users",
        headers=admin_h,
        json={"username": "mgr_v16", "full_name": "مدير المكتب", "password": "StrongPassword!123", "role_code": "office_manager"},
    ).json()
    lawyer = client.post(
        "/api/v1/users",
        headers=admin_h,
        json={"username": "lawyer_v16", "full_name": "محامي مقيد", "password": "StrongPassword!123", "role_code": "lawyer"},
    ).json()
    ro = client.post(
        "/api/v1/users",
        headers=admin_h,
        json={"username": "ro_v16", "full_name": "قراءة فقط", "password": "StrongPassword!123", "role_code": "read_only"},
    ).json()

    mgr_h = {"Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'username': 'mgr_v16', 'password': 'StrongPassword!123'}).json()['access_token']}"}
    law_h = {"Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'username': 'lawyer_v16', 'password': 'StrongPassword!123'}).json()['access_token']}"}
    ro_h = {"Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'username': 'ro_v16', 'password': 'StrongPassword!123'}).json()['access_token']}"}
    return admin_h, mgr, mgr_h, law_h, ro_h, lawyer, ro


def test_idor_blocked_on_timeline_caselab_contracts_evidence_and_drafts(client):
    admin_h, mgr, mgr_h, law_h, ro_h, lawyer, ro = _setup_admin_and_users(client)

    cl = client.post(
        "/api/v1/clients",
        headers=mgr_h,
        json={"full_name": "أحمد علي سالم", "client_type": "INDIVIDUAL", "phone": "777111222"},
    ).json()
    case_a = client.post(
        "/api/v1/cases",
        headers=mgr_h,
        json={"case_number": "A-2026-01", "title": "قضية أحمد", "case_type": "مدني", "legal_category": "عقارات", "court_name": "محكمة صيرة", "client_id": cl["id"], "lead_lawyer_id": mgr["id"]},
    ).json()
    case_b = client.post(
        "/api/v1/cases",
        headers=mgr_h,
        json={"case_number": "B-2026-02", "title": "قضية سرية", "case_type": "جنائي", "legal_category": "جنائي", "court_name": "محكمة عدن", "client_id": cl["id"], "lead_lawyer_id": mgr["id"]},
    ).json()

    # Manager creates a contract linked to Case B
    c_res = client.post(
        "/api/v1/contracts",
        headers=mgr_h,
        json={"client_id": cl["id"], "case_id": case_b["id"], "record_type": "POWER_OF_ATTORNEY", "title": "توكيل قضية سرية", "start_date": "2026-12-01"},
    )
    assert c_res.status_code == 201

    # Grant lawyer & read_only access ONLY to Case A
    for u in (lawyer, ro):
        g = client.put(
            f"/api/v1/users/{u['id']}/case-access/{case_a['id']}",
            headers=admin_h,
            json={"can_view": True, "can_edit": True, "can_add_documents": True},
        )
        assert g.status_code == 200

    # IDOR attempts on Case B MUST return 403 for both lawyer and read_only
    for hdr in (law_h, ro_h):
        assert client.get(f"/api/v1/cases/{case_b['id']}/timeline", headers=hdr).status_code == 403
        assert client.post(f"/api/v1/analysis/case-lab/{case_b['id']}", headers=hdr).status_code == 403
        assert client.post(
            "/api/v1/evidence",
            headers=hdr,
            json={
                "case_id": case_b["id"],
                "evidence_code": "EV-99",
                "evidence_type": "مستند",
                "source": "المحكمة",
                "received_date": "2026-12-20",
                "received_by": "أحمد",
                "storage_location": "خزنة 1",
                "description": "دليل اختبار",
            },
        ).status_code == 403
        assert client.post(
            "/api/v1/witnesses",
            headers=hdr,
            json={"case_id": case_b["id"], "full_name": "شاهد", "relation_to_case": "جار"},
        ).status_code == 403
        assert client.post(
            "/api/v1/drafts",
            headers=hdr,
            json={"case_id": case_b["id"], "draft_type": "DEFENSE_MEMO", "title": "مذكرة", "original_text": "محتوى اختباري لمذكرة دفاع قانونية"},
        ).status_code == 403

        # Contracts list MUST NOT expose Case B's contract
        contracts = client.get("/api/v1/contracts", headers=hdr).json()
        assert all(c["case_id"] != case_b["id"] for c in contracts)

    # Read-only user CANNOT write evidence/drafts even on Case A
    assert client.post(
        "/api/v1/drafts",
        headers=ro_h,
        json={"case_id": case_a["id"], "draft_type": "DEFENSE_MEMO", "title": "مذكرة", "original_text": "محتوى اختباري لمذكرة دفاع قانونية"},
    ).status_code == 403

    # Authorized Case A timeline & case-lab succeed
    assert client.get(f"/api/v1/cases/{case_a['id']}/timeline", headers=law_h).status_code == 200
    assert client.post(f"/api/v1/analysis/case-lab/{case_a['id']}", headers=law_h).status_code == 200


def test_automatic_sha256_tamper_detection_on_document_open(client):
    admin_h, mgr, mgr_h, _law_h, _ro_h, _lawyer, _ro = _setup_admin_and_users(client)

    cl = client.post(
        "/api/v1/clients",
        headers=mgr_h,
        json={"full_name": "سالم محمد", "client_type": "INDIVIDUAL", "phone": "777222333"},
    ).json()
    case = client.post(
        "/api/v1/cases",
        headers=mgr_h,
        json={"case_number": "T-2026-01", "title": "قضية سلامة الملف", "case_type": "مدني", "legal_category": "عقارات", "court_name": "محكمة صيرة", "client_id": cl["id"], "lead_lawyer_id": mgr["id"]},
    ).json()

    up = client.post(
        "/api/v1/documents/upload",
        headers=mgr_h,
        data={"case_id": case["id"], "doc_category": "مذكرة"},
        files={"file": ("original.pdf", _make_pdf(b"%original-bytes"), "application/pdf")},
    )
    assert up.status_code == 201
    doc = up.json()

    # Intact file opens normally (200)
    ok = client.get(f"/api/v1/documents/{doc['id']}/file", headers=mgr_h)
    assert ok.status_code == 200

    # Tamper with 1 byte on disk after removing read-only flag
    matches = list(Path(get_settings().vault_dir).rglob(f"{doc['sha256_hash']}*"))
    assert matches
    for vault_file in matches:
        os.chmod(vault_file, 0o666)
        vault_file.write_bytes(_make_pdf(b"%TAMPERED-bytes"))

    # Opening tampered file MUST fail with 409 Conflict and log TAMPER_DETECTED
    blocked = client.get(f"/api/v1/documents/{doc['id']}/file", headers=mgr_h)
    assert blocked.status_code == 409
    assert "SHA-256" in blocked.json()["detail"]

    logs = client.get("/api/v1/audit-logs?limit=20", headers=admin_h).json()
    assert any(l["action_type"] == "TAMPER_DETECTED" and l["target_id"] == doc["id"] for l in logs)


def test_optimistic_locking_and_arabic_phone_deduplication(client):
    _admin_h, mgr, mgr_h, _law_h, _ro_h, _lawyer, _ro = _setup_admin_and_users(client)

    # 1. Arabic phone deduplication (+967 / spaces / Arabic-Indic digits)
    c1 = client.post(
        "/api/v1/clients",
        headers=mgr_h,
        json={"full_name": "فهد سعيد", "client_type": "INDIVIDUAL", "phone": "777 555 444"},
    )
    assert c1.status_code == 201
    c2 = client.post(
        "/api/v1/clients",
        headers=mgr_h,
        json={"full_name": "فهد سعيد ناصر", "client_type": "INDIVIDUAL", "phone": "+967-٧٧٧٥٥٥٤٤٤"},
    )
    assert c2.status_code == 409

    # 2. Optimistic locking conflict on stale expected_updated_at
    case = client.post(
        "/api/v1/cases",
        headers=mgr_h,
        json={"case_number": "LCK-2026-01", "title": "قضية تزامن", "case_type": "تجاري", "legal_category": "تجاري", "court_name": "المحكمة التجارية", "client_id": c1.json()["id"], "lead_lawyer_id": mgr["id"]},
    ).json()
    stale_ts = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    conflict = client.patch(
        f"/api/v1/cases/{case['id']}",
        headers=mgr_h,
        json={"summary": "تعديل متعارض", "expected_updated_at": stale_ts},
    )
    assert conflict.status_code == 409


def test_persistent_jwt_secret_and_local_tls_cert_generation(tmp_path):
    s1 = load_or_create_jwt_secret(tmp_path)
    s2 = load_or_create_jwt_secret(tmp_path)
    assert len(s1) >= 64
    assert s1 == s2

    cert_p, key_p = ensure_local_tls_cert(tmp_path, ["192.168.1.50"])
    assert cert_p.is_file() and key_p.is_file()
    assert b"BEGIN CERTIFICATE" in cert_p.read_bytes()
