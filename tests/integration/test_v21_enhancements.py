from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient


def _auth(client: TestClient, username: str, password: str) -> dict:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_v21_all_three_tracks_and_rbac(client: TestClient):
    # Bootstrap system admin
    client.post(
        "/api/v1/auth/setup-initial-admin",
        json={"username": "admin21", "full_name": "مدير 2.1", "password": "StrongPassword!123", "branch_name": "عدن"},
    )
    admin_h = _auth(client, "admin21", "StrongPassword!123")

    # Create read-only user to verify RBAC enforcement
    client.post(
        "/api/v1/users",
        headers=admin_h,
        json={"username": "ro21", "full_name": "قارئ 2.1", "password": "StrongPassword!123", "role_code": "read_only"},
    )
    ro_h = _auth(client, "ro21", "StrongPassword!123")

    # --- Track 1: Notification Settings, Due Alerts, Ack & Escalation ---
    r = client.get("/api/v1/v21/notifications/settings", headers=admin_h)
    assert r.status_code == 200
    r = client.put(
        "/api/v1/v21/notifications/settings",
        headers=admin_h,
        json={"sound_enabled": False, "lockscreen_privacy": True, "escalation_timeout_minutes": 45},
    )
    assert r.status_code == 200
    assert r.json()["escalation_timeout_minutes"] == 45

    assert client.put("/api/v1/v21/notifications/settings", headers=ro_h, json={"sound_enabled": True}).status_code == 403
    assert client.get("/api/v1/v21/v21/notifications/due", headers=admin_h).status_code == 404  # sanity
    assert client.get("/api/v1/v21/notifications/due", headers=admin_h).status_code == 200

    ack_r = client.post(
        "/api/v1/v21/notifications/ack",
        headers=admin_h,
        json={"alert_key": "sess:test-1:1d", "ack_note": "تم التأكيد", "state": "ACKNOWLEDGED"},
    )
    assert ack_r.status_code == 200
    assert ack_r.json()["state"] == "ACKNOWLEDGED"
    assert client.post("/api/v1/v21/notifications/ack", headers=ro_h, json={"alert_key": "sess:test-1:1d"}).status_code == 403
    assert client.post("/api/v1/v21/notifications/escalate", headers=admin_h).status_code == 200

    # --- Track 2: Financial Vouchers PDF, Fee Installments & Partner Report ---
    # Add partner share and trust deposit (must be excluded from profit!)
    pr_add = client.post(
        "/api/v1/finance/partners",
        headers=admin_h,
        json={"partner_name": "أحمد علي", "share_percent": "50.00", "effective_date": date.today().isoformat(), "notes": ""},
    )
    assert pr_add.status_code == 201
    trust_r = client.post(
        "/api/v1/finance/entries",
        headers=admin_h,
        json={"entry_type": "TRUST_DEPOSIT", "description": "أمانة تنفيذ", "amount": "90000.00", "currency": "AED", "entry_date": date.today().isoformat(), "is_trust_fund": True},
    )
    assert trust_r.status_code == 201

    # Create overdue installment and pay it
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    inst_r = client.post(
        "/api/v1/v21/finance/installments",
        headers=admin_h,
        json={"client_name": "شركة النور", "title": "دفعة أولى", "amount": "100000.00", "currency": "AED", "due_date": yesterday},
    )
    assert inst_r.status_code == 201
    inst_id = inst_r.json()["id"]
    assert inst_r.json()["status"] == "OVERDUE"

    pay_r = client.post(f"/api/v1/v21/finance/installments/{inst_id}/pay", headers=admin_h, json={"paid_date": date.today().isoformat()})
    assert pay_r.status_code == 200
    receipt_id = pay_r.json()["receipt_entry_id"]

    # Download Arabic RTL voucher PDF
    pdf_r = client.get(f"/api/v1/v21/finance/vouchers/{receipt_id}/pdf", headers=admin_h)
    assert pdf_r.status_code == 200
    assert pdf_r.headers["content-type"] == "application/pdf"
    assert pdf_r.content.startswith(b"%PDF-")

    assert client.get(f"/api/v1/v21/finance/vouchers/{receipt_id}/pdf", headers=ro_h).status_code == 403

    # Verify partner report excludes trust deposit
    rep_r = client.get("/api/v1/v21/finance/partner-report?currency=AED", headers=admin_h)
    assert rep_r.status_code == 200
    rep = rep_r.json()
    assert rep["firm_receipts"] == "100000.00"
    assert float(rep["trust_deposits_excluded"]) >= 90000.00
    assert any(p["partner_name"] == "أحمد علي" and p["allocated_profit"] == "50000.00" for p in rep["partner_distribution"])

    # --- Track 3: Recycle Bin & Auto-Drafts ---
    rb_create = client.post(
        "/api/v1/v21/recycle-bin",
        headers=admin_h,
        json={"entity_type": "TASK", "original_id": "t-123", "title_ar": "مهمة تجريبية", "snapshot": {"title": "مراجعة ملف"}, "reason": "إعادة تنظيم"},
    )
    assert rb_create.status_code == 201
    item_id = rb_create.json()["id"]

    assert client.get("/api/v1/v21/recycle-bin", headers=ro_h).status_code == 403
    rb_list = client.get("/api/v1/v21/recycle-bin", headers=admin_h)
    assert any(x["id"] == item_id for x in rb_list.json()["items"])

    rb_rest = client.post(f"/api/v1/v21/recycle-bin/{item_id}/restore", headers=admin_h)
    assert rb_rest.status_code == 200
    assert rb_rest.json()["status"] == "RESTORED"

    assert client.delete(f"/api/v1/v21/recycle-bin/{item_id}", headers=admin_h).status_code == 400
    rb_purge = client.delete(f"/api/v1/v21/recycle-bin/{item_id}?confirm=true", headers=admin_h)
    assert rb_purge.status_code == 200
    assert rb_purge.json()["status"] == "PURGED"

    # Auto-Drafts
    d_save = client.put("/api/v1/v21/drafts/new_case", headers=admin_h, json={"payload": {"title": "قضية عقارية"}})
    assert d_save.status_code == 200
    d_get = client.get("/api/v1/v21/drafts/new_case", headers=admin_h)
    assert d_get.json()["payload"]["title"] == "قضية عقارية"
    assert client.delete("/api/v1/v21/drafts/new_case", headers=admin_h).json()["deleted"] is True
