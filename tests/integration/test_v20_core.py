from datetime import date, timedelta


def _bootstrap_mgr(client):
    client.post(
        "/api/v1/auth/setup-initial-admin",
        json={"username": "admin_v20", "full_name": "مدير النظام", "password": "StrongPassword!123", "branch_name": "عدن"},
    )
    a_tok = client.post("/api/v1/auth/login", json={"username": "admin_v20", "password": "StrongPassword!123"}).json()["access_token"]
    admin_h = {"Authorization": f"Bearer {a_tok}"}
    mgr = client.post(
        "/api/v1/users",
        headers=admin_h,
        json={"username": "mgr_v20", "full_name": "مدير المكتب", "password": "StrongPassword!123", "role_code": "office_manager"},
    )
    assert mgr.status_code == 201
    m_tok = client.post("/api/v1/auth/login", json={"username": "mgr_v20", "password": "StrongPassword!123"}).json()["access_token"]
    ro = client.post(
        "/api/v1/users",
        headers=admin_h,
        json={"username": "ro_v20", "full_name": "مراقب قراءة فقط", "password": "StrongPassword!123", "role_code": "read_only"},
    )
    assert ro.status_code == 201
    ro_tok = client.post("/api/v1/auth/login", json={"username": "ro_v20", "password": "StrongPassword!123"}).json()["access_token"]
    return {"Authorization": f"Bearer {m_tok}"}, mgr.json()["id"], {"Authorization": f"Bearer {ro_tok}"}


def test_v20_conflicts_outcomes_neglected_readiness_and_finance(client):
    mgr_h, mgr_id, ro_h = _bootstrap_mgr(client)
    today = date.today()

    # Client & Case
    cl = client.post("/api/v1/clients", json={"full_name": "إبراهيم سالم النهدي", "client_type": "INDIVIDUAL"}, headers=mgr_h)
    assert cl.status_code == 201
    cid = cl.json()["id"]

    cs = client.post("/api/v1/cases", json={
        "case_number": "V20-001",
        "title": "نزاع عقاري",
        "case_type": "CIVIL",
        "legal_category": "مدني",
        "lead_lawyer_id": mgr_id,
        "client_id": cid,
        "court_name": "محكمة صيرة الابتدائية",
        "opponent_name": "مؤسسة البناء الحديث",
    }, headers=mgr_h)
    assert cs.status_code == 201
    case_id = cs.json()["id"]

    # Create a session today
    s1 = client.post("/api/v1/sessions", json={
        "case_id": case_id,
        "session_date": today.isoformat(),
        "session_time": "09:30",
        "court_name": "محكمة صيرة الابتدائية",
    }, headers=mgr_h)
    assert s1.status_code == 201
    sess_id = s1.json()["id"]

    # Conflict check should detect duplicate session on same date
    cf = client.get(f"/api/v1/sessions/check-conflict?case_id={case_id}&session_date={today.isoformat()}&session_time=09:30", headers=mgr_h)
    assert cf.status_code == 200
    assert cf.json()["has_conflict"] is True

    # Record outcome & schedule linked next session
    next_d = today + timedelta(days=7)
    out = client.post(f"/api/v1/sessions/{sess_id}/outcome-and-next", json={
        "outcome_status": "POSTPONED",
        "decision_summary": "تأجيل لتقديم الرد",
        "postponement_reason": "طلب مهلة من الخصم",
        "next_session_date": next_d.isoformat(),
    }, headers=mgr_h)
    assert out.status_code == 200
    assert out.json()["new_next_session_id"] is not None

    # Readiness score (0-100)
    rd = client.get(f"/api/v1/cases/{case_id}/readiness", headers=mgr_h)
    assert rd.status_code == 200
    assert 0 <= rd.json()["readiness_score"] <= 100

    # Morning brief & notification center
    br = client.get("/api/v1/briefs/morning", headers=mgr_h)
    assert br.status_code == 200
    assert len(br.json()["today_sessions"]) >= 1

    nc = client.get("/api/v1/notifications/center", headers=mgr_h)
    assert nc.status_code == 200
    assert nc.json()["total"] >= 1

    # Neglected cases endpoint
    ng = client.get("/api/v1/cases-neglected?idle_days=30", headers=mgr_h)
    assert ng.status_code == 200

    # Conflict of Interest Checker (Arabic fuzzy: ابراهيم without hamza)
    coi = client.get("/api/v1/conflicts/check-client?name=ابراهيم النهدي", headers=mgr_h)
    assert coi.status_code == 200
    assert coi.json()["has_potential_conflict"] is True

    # Finance RBAC: read_only MUST be blocked (403)
    assert client.get("/api/v1/finance/ledger", headers=ro_h).status_code == 403

    # Finance Decimal precision + separate trust fund + multi-currency
    e1 = client.post("/api/v1/finance/entries", json={
        "entry_type": "RECEIPT", "description": "دفعة أتعاب", "amount": "1500.10", "currency": "USD", "case_id": case_id
    }, headers=mgr_h)
    assert e1.status_code == 201
    e2 = client.post("/api/v1/finance/entries", json={
        "entry_type": "EXPENSE", "description": "رسوم محكمة", "amount": "250.05", "currency": "USD", "case_id": case_id
    }, headers=mgr_h)
    assert e2.status_code == 201
    e3 = client.post("/api/v1/finance/entries", json={
        "entry_type": "TRUST_DEPOSIT", "description": "أمانة تنفيذ", "amount": "500000.00", "currency": "YER", "case_id": case_id
    }, headers=mgr_h)
    assert e3.status_code == 201

    ld = client.get(f"/api/v1/finance/ledger?case_id={case_id}", headers=mgr_h)
    assert ld.status_code == 200
    summ = ld.json()["summary_by_currency"]
    assert summ["USD"]["net_firm_balance"] == "1250.05"
    assert summ["YER"]["trust_balance"] == "500000.00"
    assert summ["YER"]["net_firm_balance"] == "0.00"

    # Partner share registry
    ps = client.post("/api/v1/finance/partners", json={"partner_name": "الأستاذ محمد", "share_percent": "40.00"}, headers=mgr_h)
    assert ps.status_code == 201
    assert len(client.get("/api/v1/finance/partners", headers=mgr_h).json()["partners"]) >= 1
