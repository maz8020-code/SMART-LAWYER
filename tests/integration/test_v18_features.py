from datetime import date, timedelta
import io
from pypdf import PdfReader, PdfWriter


def _make_valid_pdf() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _bootstrap_users(client):
    client.post(
        "/api/v1/auth/setup-initial-admin",
        json={
            "username": "admin_v18",
            "full_name": "مدير النظام",
            "password": "StrongPassword!123",
            "branch_name": "عدن",
        },
    )
    admin_tok = client.post(
        "/api/v1/auth/login",
        json={"username": "admin_v18", "password": "StrongPassword!123"},
    ).json()["access_token"]
    admin_h = {"Authorization": f"Bearer {admin_tok}"}

    mgr = client.post(
        "/api/v1/users",
        headers=admin_h,
        json={
            "username": "mgr_v18",
            "full_name": "مدير المكتب",
            "password": "StrongPassword!123",
            "role_code": "office_manager",
        },
    ).json()
    ro = client.post(
        "/api/v1/users",
        headers=admin_h,
        json={
            "username": "viewer_v18",
            "full_name": "مراقب قراءة فقط",
            "password": "StrongPassword!123",
            "role_code": "read_only",
        },
    ).json()

    mgr_tok = client.post(
        "/api/v1/auth/login",
        json={"username": "mgr_v18", "password": "StrongPassword!123"},
    ).json()["access_token"]
    ro_tok = client.post(
        "/api/v1/auth/login",
        json={"username": "viewer_v18", "password": "StrongPassword!123"},
    ).json()["access_token"]
    return admin_h, {"Authorization": f"Bearer {mgr_tok}"}, {"Authorization": f"Bearer {ro_tok}"}, mgr, ro


def test_v18_calendar_alerts_templates_dossier_watermark_firm_https_and_autobackup(client, tmp_path):
    admin_h, mgr_h, ro_h, mgr, ro = _bootstrap_users(client)

    # 1. Firm Identity + Logo + LAN HTTPS toggle & cert download
    firm_upd = client.put(
        "/api/v1/settings/firm",
        headers=mgr_h,
        json={
            "firm_name": "مكتب العدالة للمحاماة – عدن",
            "managing_lawyer": "المحامي مازن",
            "license_number": "YE-BAR-2026",
            "phone": "777123456",
            "address": "خور مكسر – عدن",
        },
    )
    assert firm_upd.status_code == 200
    assert firm_upd.json()["firm_name"] == "مكتب العدالة للمحاماة – عدن"
    assert client.put("/api/v1/settings/firm", headers=ro_h, json={"firm_name": "hack"}).status_code == 403

    https_on = client.put("/api/v1/settings/lan-https", headers=admin_h, json={"enabled": True})
    assert https_on.status_code == 200
    assert https_on.json()["enabled"] is True
    assert https_on.json()["cert_exists"] is True
    assert len(https_on.json()["cert_sha256"]) == 64

    cert_dl = client.get("/api/v1/settings/lan-https/cert", headers=mgr_h)
    assert cert_dl.status_code == 200
    assert b"BEGIN CERTIFICATE" in cert_dl.content

    # 2. Create client, case, 48h session, legal appeal deadline, expiring PoA, and PDF document
    cl = client.post(
        "/api/v1/clients",
        headers=mgr_h,
        json={"full_name": "سالم عبدالله", "national_id_or_passport": "0101998877", "client_type": "INDIVIDUAL"},
    ).json()
    case = client.post(
        "/api/v1/cases",
        headers=mgr_h,
        json={
            "case_number": "YE-2026-180",
            "title": "نزاع عقاري خور مكسر",
            "case_type": "مدني",
            "legal_category": "عقار",
            "court_name": "محكمة صيرة الابتدائية",
            "opponent_name": "شركة المقاولات",
            "client_id": cl["id"],
            "lead_lawyer_id": mgr["id"],
        },
    ).json()

    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    in_3d = (date.today() + timedelta(days=3)).isoformat()
    in_10d = (date.today() + timedelta(days=10)).isoformat()

    s_res = client.post(
        "/api/v1/sessions",
        headers=mgr_h,
        json={"case_id": case["id"], "session_date": tomorrow, "session_time": "09:30", "court_name": "محكمة صيرة الابتدائية"},
    )
    assert s_res.status_code == 201

    t_res = client.post(
        "/api/v1/tasks",
        headers=mgr_h,
        json={
            "case_id": case["id"],
            "title": "تقديم لائحة الاستئناف",
            "assigned_to_id": mgr["id"],
            "due_date": in_3d,
            "priority": "URGENT",
            "is_legal_deadline": True,
            "legal_basis_text": "المادة 280 مرافعات يمني",
            "deadline_start_event": "تاريخ صدور الحكم الابتدائي",
            "holiday_rules_note": "تُستبعد العطل الرسمية وفق قانون المرافعات اليمني",
        },
    )
    assert t_res.status_code == 201

    poa_res = client.post(
        "/api/v1/contracts",
        headers=mgr_h,
        json={
            "client_id": cl["id"],
            "case_id": case["id"],
            "record_type": "POWER_OF_ATTORNEY",
            "title": "وكالة خاصة بالتقاضي",
            "start_date": date.today().isoformat(),
            "expiry_date": in_10d,
            "alert_days_before_expiry": 30,
        },
    )
    assert poa_res.status_code == 201

    # 3. Verify Court Calendar & Proactive Alerts + Weekly Schedule printout
    cal = client.get(
        f"/api/v1/calendar/events?start_date={date.today().isoformat()}&end_date={(date.today() + timedelta(days=30)).isoformat()}",
        headers=mgr_h,
    )
    assert cal.status_code == 200
    ev_types = {e["event_type"] for e in cal.json()["events"]}
    assert {"SESSION", "LEGAL_DEADLINE", "POA_EXPIRY"}.issubset(ev_types)

    alerts = client.get("/api/v1/calendar/alerts", headers=mgr_h)
    assert alerts.status_code == 200
    al_data = alerts.json()
    assert len(al_data["sessions_48h"]) == 1
    assert len(al_data["upcoming_deadlines"]) == 1
    assert len(al_data["expiring_poas"]) == 1
    assert al_data["total_alerts"] == 3

    weekly = client.get("/api/v1/calendar/weekly-schedule", headers=mgr_h)
    assert weekly.status_code == 200
    assert weekly.json()["count"] >= 1
    assert weekly.json()["firm"]["firm_name"] == "مكتب العدالة للمحاماة – عدن"
    assert client.get("/api/v1/calendar/weekly-schedule", headers=ro_h).status_code == 403

    # 4. Yemeni Legal Templates (.docx)
    tpls = client.get("/api/v1/templates", headers=mgr_h)
    assert tpls.status_code == 200
    assert len(tpls.json()) == 5

    docx_res = client.post(
        "/api/v1/templates/export-docx",
        headers=mgr_h,
        json={"template_key": "appeal_brief", "case_id": case["id"]},
    )
    assert docx_res.status_code == 200
    assert docx_res.content[:2] == b"PK"  # Valid .docx ZIP archive
    assert client.post(
        "/api/v1/templates/export-docx",
        headers=ro_h,
        json={"template_key": "claim_petition", "case_id": case["id"]},
    ).status_code == 403

    # 5. Case Dossier PDF + Server-Side PDF Watermark for read_only
    pdf_res = client.get(f"/api/v1/cases/{case['id']}/dossier/pdf", headers=mgr_h)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-")
    assert len(PdfReader(io.BytesIO(pdf_res.content)).pages) >= 1
    assert client.get(f"/api/v1/cases/{case['id']}/dossier/pdf", headers=ro_h).status_code == 403

    doc_up = client.post(
        "/api/v1/documents/upload",
        headers=mgr_h,
        files={"file": ("deed.pdf", _make_valid_pdf(), "application/pdf")},
        data={"case_id": case["id"], "doc_category": "deed"},
    ).json()

    # Grant view-only access to read_only user and verify server-side PDF watermark
    client.put(
        f"/api/v1/users/{ro['id']}/case-access/{case['id']}",
        headers=mgr_h,
        json={"can_view": True, "can_edit": False, "can_add_documents": False, "can_edit_documents": False, "can_delete_documents": False},
    )
    wm_resp = client.get(f"/api/v1/documents/{doc_up['id']}/file?download=false", headers=ro_h)
    assert wm_resp.status_code == 200
    assert wm_resp.headers.get("X-SmartLawyer-Watermarked") == "server-side"
    assert wm_resp.content.startswith(b"%PDF-")

    # 6. Scheduled Auto-Backup with retention pruning
    bk_dir = tmp_path / "usb_auto_backups"
    sched_upd = client.put(
        "/api/v1/backups/schedule",
        headers=admin_h,
        json={
            "enabled": True,
            "frequency": "DAILY",
            "run_time": "02:30",
            "weekday": 4,
            "destination_dir": str(bk_dir),
            "retention_count": 2,
            "passphrase": "AutoBackupSecret!2026",
        },
    )
    assert sched_upd.status_code == 200
    assert sched_upd.json()["enabled"] is True
    assert sched_upd.json()["has_passphrase"] is True

    run_res = client.post("/api/v1/backups/schedule/run-now", headers=admin_h)
    assert run_res.status_code == 200
    assert run_res.json()["status"] == "COMPLETED"
    assert len(list(bk_dir.glob("smart_lawyer_backup_*"))) == 1
