from datetime import date


def _bootstrap_case(client):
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
        json={"username": "mgr_e", "full_name": "مدير المكتب", "password": "MgrPass#2026", "role_code": "office_manager"},
    ).json()
    mgr_hdr = {
        "Authorization": "Bearer "
        + client.post("/api/v1/auth/login", json={"username": "mgr_e", "password": "MgrPass#2026"}).json()["access_token"]
    }
    cl = client.post("/api/v1/clients", headers=mgr_hdr, json={"full_name": "موكل تحليل", "client_type": "INDIVIDUAL"}).json()
    case = client.post(
        "/api/v1/cases",
        headers=mgr_hdr,
        json={
            "case_number": "2026-PEN-77",
            "title": "قضية تحليل قانوني شامل",
            "case_type": "جنائي",
            "legal_category": "جرائم أموال",
            "court_name": "المحكمة الجزائية - عدن",
            "client_id": cl["id"],
            "lead_lawyer_id": mgr["id"],
            "filing_date": str(date.today()),
        },
    ).json()
    return admin_hdr, mgr_hdr, case


def test_yemeni_legal_library_never_marks_unsourced_law_in_force(client):
    _admin_hdr, mgr_hdr, _case = _bootstrap_case(client)

    # Attempt to add IN_FORCE without official_source -> downgraded automatically to UNVERIFIED
    unverified = client.post(
        "/api/v1/legal-library/articles",
        headers=mgr_hdr,
        json={
            "jurisdiction_code": "YE",
            "legislation_name": "قانون الجرائم والعقوبات اليمني",
            "article_number": "12",
            "article_text": "نص تجريبي بدون مصدر رسمي مرفق",
            "legal_status": "IN_FORCE",
        },
    )
    assert unverified.status_code == 201
    assert unverified.json()["legal_status"] == "UNVERIFIED"
    assert unverified.json()["needs_verification"] is True

    # Sourced article retains IN_FORCE
    verified = client.post(
        "/api/v1/legal-library/articles",
        headers=mgr_hdr,
        json={
            "jurisdiction_code": "YE",
            "legislation_name": "قانون المرافعات والتنفيذ المدني اليمني",
            "article_number": "45",
            "article_text": "تحدد الاختصاصات وفق القواعد الإجرائية المقررة.",
            "official_source": "الجريدة الرسمية للجمهورية اليمنية",
            "legal_status": "IN_FORCE",
        },
    )
    assert verified.status_code == 201
    assert verified.json()["legal_status"] == "IN_FORCE"
    assert len(client.get("/api/v1/legal-library/search?jurisdiction_code=YE&article_number=45", headers=mgr_hdr).json()) == 1


def test_multi_ai_kill_switch_and_consent_enforcement(client):
    admin_hdr, mgr_hdr, _case = _bootstrap_case(client)

    # External provider blocked by default kill-switch
    blocked = client.post(
        "/api/v1/ai/check-authorization",
        headers=mgr_hdr,
        json={"provider_id": "external_gemini", "explicit_client_data_consent": True, "prompt_summary": "test"},
    )
    assert blocked.status_code == 403

    # Admin disables kill-switch, but call WITHOUT explicit consent still blocked!
    assert client.post("/api/v1/ai/kill-switch?blocked=false", headers=admin_hdr).status_code == 200
    no_consent = client.post(
        "/api/v1/ai/check-authorization",
        headers=mgr_hdr,
        json={"provider_id": "external_gemini", "explicit_client_data_consent": False, "prompt_summary": "test"},
    )
    assert no_consent.status_code == 403

    # Re-enable kill-switch for safety
    assert client.post("/api/v1/ai/kill-switch?blocked=true", headers=admin_hdr).status_code == 200


def test_evidence_witnesses_contradictions_caselab_second_opinion_and_drafts(client):
    _admin_hdr, mgr_hdr, case = _bootstrap_case(client)

    # Register evidence + custody transfer
    ev = client.post(
        "/api/v1/evidence",
        headers=mgr_hdr,
        json={
            "case_id": case["id"],
            "evidence_code": "EV-2026-01",
            "evidence_type": "مستند رسمي",
            "source": "ملف النيابة",
            "received_date": str(date.today()),
            "received_by": "أمين الأرشيف",
            "storage_location": "خزانة الأدلة A1",
            "description": "أصل محضر الضبط",
        },
    ).json()
    assert "لا تثبت بمفردها" in ev["hash_disclaimer"]
    assert client.post(
        f"/api/v1/evidence/{ev['id']}/transfer",
        headers=mgr_hdr,
        json={"from_person": "أمين الأرشيف", "to_person": "المحامي المسؤول", "purpose": "مراجعة للجلسة", "location_after": "مكتب المحامي"},
    ).status_code == 201

    # Witness + two contradictory statements (temporal + negation)
    w = client.post(
        "/api/v1/witnesses",
        headers=mgr_hdr,
        json={"case_id": case["id"], "full_name": "الشاهد الأول", "relation_to_case": "شاهد واقعة"},
    ).json()
    s1 = client.post(
        "/api/v1/statements",
        headers=mgr_hdr,
        json={
            "case_id": case["id"], "witness_id": w["id"], "speaker_name": "الشاهد الأول",
            "source_label": "محضر التحقيق", "page_number": 3, "paragraph_ref": "2",
            "statement_date": "2026-12-01", "statement_text": "حضر المتهم بتاريخ 2026-11-10 إلى الموقع.",
        },
    ).json()
    s2 = client.post(
        "/api/v1/statements",
        headers=mgr_hdr,
        json={
            "case_id": case["id"], "witness_id": w["id"], "speaker_name": "الشاهد الأول",
            "source_label": "محضر الجلسة", "page_number": 7, "paragraph_ref": "1",
            "statement_date": "2026-12-10", "statement_text": "لم يحضر المتهم بتاريخ 2026-11-15 إلى الموقع.",
        },
    ).json()

    cmp_res = client.post(
        "/api/v1/analysis/compare-statements",
        headers=mgr_hdr,
        json={"statement_a_id": s1["id"], "statement_b_id": s2["id"]},
    ).json()
    cats = {f["category"] for f in cmp_res["findings"]}
    assert "TEMPORAL_DIFF" in cats
    assert "POTENTIAL_MATERIAL_CONTRADICTION" in cats

    # Session minutes parser + Indictment + CASE LAB + Timeline + Second Opinion + Moot Court + Draft
    min_res = client.post(
        "/api/v1/analysis/session-minutes",
        headers=mgr_hdr,
        json={"case_id": case["id"], "source_label": "محضر جلسة 1", "minutes_text": "بتاريخ 2026-12-10 طلب المدعي أجلاً.\nقررت المحكمة تأجيل الجلسة لتقديم المستندات."},
    ).json()
    assert len(min_res["court_decisions"]) == 1

    ind = client.post(
        "/api/v1/analysis/indictment",
        headers=mgr_hdr,
        json={"case_id": case["id"], "accused_name": "فلان", "legal_text_cited": "المادة 12", "items": [{"fact": "واقعة 1", "legal_element": "الركن المادي"}]},
    ).json()
    assert "لا يُصدر حكماً" in ind["non_verdict_disclaimer"]

    lab = client.post(f"/api/v1/analysis/case-lab/{case['id']}", headers=mgr_hdr).json()
    assert lab["counts"]["evidences"] == 1 and lab["counts"]["witnesses"] == 1

    tl = client.get(f"/api/v1/cases/{case['id']}/timeline", headers=mgr_hdr).json()
    assert tl["events_count"] >= 3

    sec_op = client.post(
        "/api/v1/analysis/second-opinion",
        headers=mgr_hdr,
        json={"case_id": case["id"], "draft_text": "نرى قطعاً براءة حتمية للمتهم دون ذكر مواد."},
    ).json()
    assert sec_op["requires_lawyer_revision"] is True

    moot = client.post(
        "/api/v1/analysis/moot-court",
        headers=mgr_hdr,
        json={"case_id": case["id"], "defense_argument": "الدفع ببطلان الإجراءات لنقص الأدلة."},
    ).json()
    assert "محاكاة تدريبية" in moot["training_disclaimer"]

    draft = client.post(
        "/api/v1/drafts",
        headers=mgr_hdr,
        json={"case_id": case["id"], "title": "مذكرة دفاع أولية", "original_text": "مذكرة دفاعية أولية مستندة إلى محضر الجلسة."},
    ).json()
    assert draft["review_status"] == "PENDING_LAWYER_REVIEW"
