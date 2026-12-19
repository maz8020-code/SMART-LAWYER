from datetime import date, timedelta


def _bootstrap_office(client):
    client.post(
        "/api/v1/auth/setup-initial-admin",
        json={
            "username": "sysadmin",
            "full_name": "مدير النظام",
            "password": "AdminPass#2026",
            "branch_name": "المقر الرئيسي - عدن",
            "branch_city": "عدن",
        },
    )
    admin_tok = client.post(
        "/api/v1/auth/login",
        json={"username": "sysadmin", "password": "AdminPass#2026"},
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    # Create Office Manager + two Lawyers
    mgr = client.post(
        "/api/v1/users",
        headers=admin_hdr,
        json={"username": "mgr1", "full_name": "مدير المكتب", "password": "MgrPass#2026", "role_code": "office_manager"},
    ).json()
    l1 = client.post(
        "/api/v1/users",
        headers=admin_hdr,
        json={"username": "lawyer_a", "full_name": "المحامي أ", "password": "LawAPass#2026", "role_code": "lawyer"},
    ).json()
    l2 = client.post(
        "/api/v1/users",
        headers=admin_hdr,
        json={"username": "lawyer_b", "full_name": "المحامي ب", "password": "LawBPass#2026", "role_code": "lawyer"},
    ).json()

    mgr_hdr = {
        "Authorization": "Bearer "
        + client.post("/api/v1/auth/login", json={"username": "mgr1", "password": "MgrPass#2026"}).json()["access_token"]
    }
    l1_hdr = {
        "Authorization": "Bearer "
        + client.post("/api/v1/auth/login", json={"username": "lawyer_a", "password": "LawAPass#2026"}).json()["access_token"]
    }
    l2_hdr = {
        "Authorization": "Bearer "
        + client.post("/api/v1/auth/login", json={"username": "lawyer_b", "password": "LawBPass#2026"}).json()["access_token"]
    }
    return admin_hdr, mgr_hdr, l1, l1_hdr, l2, l2_hdr


def test_client_duplicate_prevention_by_id_and_normalized_arabic_name(client):
    _admin_hdr, mgr_hdr, _l1, _l1_hdr, _l2, _l2_hdr = _bootstrap_office(client)

    r1 = client.post(
        "/api/v1/clients",
        headers=mgr_hdr,
        json={
            "full_name": "أحمد صالح باعامر",
            "national_id_or_passport": "YE-01020304",
            "phone": "777123456",
            "client_type": "INDIVIDUAL",
        },
    )
    assert r1.status_code == 201

    # Duplicate National ID -> 409
    r_dup_id = client.post(
        "/api/v1/clients",
        headers=mgr_hdr,
        json={
            "full_name": "اسم مختلف",
            "national_id_or_passport": "YE-01020304",
            "phone": "770000000",
            "client_type": "INDIVIDUAL",
        },
    )
    assert r_dup_id.status_code == 409

    # Duplicate normalized Arabic name (احمد vs أحمد) + same phone -> 409
    r_dup_np = client.post(
        "/api/v1/clients",
        headers=mgr_hdr,
        json={
            "full_name": "احمد صالح باعامر",
            "phone": "777123456",
            "client_type": "INDIVIDUAL",
        },
    )
    assert r_dup_np.status_code == 409


def test_cases_filtering_and_strict_case_level_acl_isolation(client):
    _admin_hdr, mgr_hdr, l1, l1_hdr, l2, l2_hdr = _bootstrap_office(client)

    cl = client.post(
        "/api/v1/clients",
        headers=mgr_hdr,
        json={"full_name": "شركة الأفق التجارية", "client_type": "COMPANY", "legal_representative_name": "سالم علي"},
    ).json()

    case_a = client.post(
        "/api/v1/cases",
        headers=mgr_hdr,
        json={
            "case_number": "2026-COM-01",
            "title": "نزاع توريد تجاري",
            "case_type": "تجاري",
            "legal_category": "عقود تجارية",
            "court_name": "المحكمة التجارية - عدن",
            "client_id": cl["id"],
            "lead_lawyer_id": l1["id"],
            "opponent_name": "شركة الميناء",
            "status": "IN_PLEADING",
            "confidentiality_level": "CONFIDENTIAL",
            "parties": ["شركة الأفق التجارية", "شركة الميناء"],
        },
    )
    assert case_a.status_code == 201
    case_id = case_a.json()["id"]

    # Lawyer A sees and opens the case
    assert len(client.get("/api/v1/cases?court_name=التجارية&status=IN_PLEADING", headers=l1_hdr).json()) == 1
    assert client.get(f"/api/v1/cases/{case_id}", headers=l1_hdr).status_code == 200

    # Lawyer B must NOT see it in list and must get 403 on direct open
    assert client.get("/api/v1/cases", headers=l2_hdr).json() == []
    assert client.get(f"/api/v1/cases/{case_id}", headers=l2_hdr).status_code == 403


def test_sessions_legal_deadlines_contracts_team_and_live_dashboard(client):
    admin_hdr, mgr_hdr, l1, l1_hdr, _l2, _l2_hdr = _bootstrap_office(client)

    cl = client.post(
        "/api/v1/clients",
        headers=mgr_hdr,
        json={"full_name": "مؤسسة البناء", "client_type": "INSTITUTION"},
    ).json()
    case = client.post(
        "/api/v1/cases",
        headers=mgr_hdr,
        json={
            "case_number": "2026-CIV-09",
            "title": "دعوى إثبات ملكية",
            "case_type": "مدني",
            "legal_category": "عقارات",
            "court_name": "محكمة صيرة الابتدائية",
            "client_id": cl["id"],
            "lead_lawyer_id": l1["id"],
            "status": "UNDER_STUDY",
        },
    ).json()

    # Create a held session with next_session_date -> updates parent case
    next_dt = date.today() + timedelta(days=10)
    s_res = client.post(
        "/api/v1/sessions",
        headers=l1_hdr,
        json={
            "case_id": case["id"],
            "session_date": str(date.today()),
            "status": "HELD",
            "decision_summary": "تأجيل لتقديم المستندات",
            "next_session_date": str(next_dt),
        },
    )
    assert s_res.status_code == 201
    updated_case = client.get(f"/api/v1/cases/{case['id']}", headers=l1_hdr).json()
    assert updated_case["next_session_date"] == str(next_dt)

    # Legal deadline WITHOUT legal basis MUST be rejected (422)
    bad_deadline = client.post(
        "/api/v1/tasks",
        headers=l1_hdr,
        json={
            "case_id": case["id"],
            "title": "موعد طعن بالاستئناف",
            "assigned_to_id": l1["id"],
            "due_date": str(date.today() + timedelta(days=5)),
            "is_legal_deadline": True,
        },
    )
    assert bad_deadline.status_code == 422

    # Legal deadline WITH full basis, start trigger, and holiday rules succeeds + carries disclaimer
    good_deadline = client.post(
        "/api/v1/tasks",
        headers=l1_hdr,
        json={
            "case_id": case["id"],
            "title": "موعد طعن بالاستئناف",
            "assigned_to_id": l1["id"],
            "due_date": str(date.today() - timedelta(days=1)),  # overdue
            "is_legal_deadline": True,
            "legal_basis_text": "قانون المرافعات اليمني (يحتاج تحقق من المادة)",
            "deadline_start_event": "تاريخ استلام صورة الحكم",
            "holiday_rules_note": "تمدد المدة إذا صادف آخر يوم إجازة رسمية",
        },
    )
    assert good_deadline.status_code == 201
    assert good_deadline.json()["is_overdue"] is True
    assert "يخضع لمراجعة المحامي" in good_deadline.json()["legal_deadline_disclaimer"]

    # Contract / POA expiring within 15 days -> detected by expiring_only=true & content search
    c_res = client.post(
        "/api/v1/contracts",
        headers=mgr_hdr,
        json={
            "client_id": cl["id"],
            "case_id": case["id"],
            "record_type": "POWER_OF_ATTORNEY",
            "title": "وكالة قضائية خاصة",
            "start_date": str(date.today() - timedelta(days=350)),
            "expiry_date": str(date.today() + timedelta(days=12)),
            "obligations_text": "تمثيل الموكل أمام المحاكم الابتدائية والاستئنافية",
            "alert_days_before_expiry": 30,
        },
    )
    assert c_res.status_code == 201
    assert c_res.json()["expiring_soon"] is True
    assert len(client.get("/api/v1/contracts?q=الابتدائية&expiring_only=true", headers=mgr_hdr).json()) == 1

    # Team profile & non-financial performance report
    assert client.put(
        f"/api/v1/team/{l1['id']}/profile",
        headers=admin_hdr,
        json={"job_title": "محامٍ أول", "specialization": "قضايا مدنية وتجارية", "max_active_cases": 25},
    ).status_code == 200
    perf = client.get("/api/v1/team/performance", headers=mgr_hdr).json()
    assert perf["financial_data_excluded"] is True

    # Live dashboard metrics & audit chain integrity
    dash = client.get("/api/v1/dashboard/summary", headers=mgr_hdr).json()
    assert dash["metrics"]["total_clients"] == 1
    assert dash["metrics"]["cases_active"] == 1
    assert dash["metrics"]["overdue_tasks"] == 1
    assert dash["metrics"]["expiring_contracts_30d"] == 1
    assert dash["security"]["audit_chain_valid"] is True
