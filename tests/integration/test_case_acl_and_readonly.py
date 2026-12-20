def _make_pdf() -> bytes:
    return (
        b"%PDF-1.4\n1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n"
        b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n"
        b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] >>endobj\n"
        b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n"
        b"trailer<< /Size 4 /Root 1 0 R >>\nstartxref\n190\n%%EOF\n"
    )


def test_case_and_document_acl_and_readonly_download_blocked(client):
    client.post(
        "/api/v1/auth/setup-initial-admin",
        json={"username": "admin_acl", "full_name": "مدير النظام", "password": "StrongPassword!123", "branch_name": "عدن"},
    )
    admin_tok = client.post("/api/v1/auth/login", json={"username": "admin_acl", "password": "StrongPassword!123"}).json()["access_token"]
    admin_h = {"Authorization": f"Bearer {admin_tok}"}

    mgr = client.post(
        "/api/v1/users", headers=admin_h,
        json={"username": "mgr_acl", "full_name": "مدير المكتب", "password": "StrongPassword!123", "role_code": "office_manager"},
    ).json()
    ro = client.post(
        "/api/v1/users", headers=admin_h,
        json={"username": "osama_ro", "full_name": "أسامة مازن", "password": "StrongPassword!123", "role_code": "read_only"},
    ).json()

    mgr_tok = client.post("/api/v1/auth/login", json={"username": "mgr_acl", "password": "StrongPassword!123"}).json()["access_token"]
    mgr_h = {"Authorization": f"Bearer {mgr_tok}"}
    ro_tok = client.post("/api/v1/auth/login", json={"username": "osama_ro", "password": "StrongPassword!123"}).json()["access_token"]
    ro_h = {"Authorization": f"Bearer {ro_tok}"}

    cl = client.post("/api/v1/clients", headers=mgr_h, json={"full_name": "أحمد صالح", "client_type": "INDIVIDUAL"}).json()
    c_ahmed = client.post(
        "/api/v1/cases", headers=mgr_h,
        json={"case_number": "YE-AHM-1", "title": "قضية أحمد", "case_type": "مدني", "legal_category": "عقار", "court_name": "محكمة عدن", "client_id": cl["id"], "lead_lawyer_id": mgr["id"]},
    ).json()
    c_secret = client.post(
        "/api/v1/cases", headers=mgr_h,
        json={"case_number": "YE-SEC-2", "title": "قضية سرية أخرى", "case_type": "جنائي", "legal_category": "جنائي", "court_name": "محكمة عدن", "client_id": cl["id"], "lead_lawyer_id": mgr["id"]},
    ).json()

    d_ahmed = client.post(
        "/api/v1/documents/upload", headers=mgr_h,
        files={"file": ("ahmed_deed.pdf", _make_pdf(), "application/pdf")},
        data={"case_id": c_ahmed["id"], "doc_category": "deed"},
    ).json()
    d_secret = client.post(
        "/api/v1/documents/upload", headers=mgr_h,
        files={"file": ("secret_file.pdf", _make_pdf(), "application/pdf")},
        data={"case_id": c_secret["id"], "doc_category": "evidence"},
    ).json()

    # Before ACL grant: read_only sees 0 cases and 0 case documents
    assert len(client.get("/api/v1/cases", headers=ro_h).json()) == 0
    assert len(client.get("/api/v1/documents", headers=ro_h).json()) == 0

    # Grant read_only access ONLY to "قضية أحمد" (backend enforces view-only cap for read_only!)
    grant = client.put(
        f"/api/v1/users/{ro['id']}/case-access/{c_ahmed['id']}",
        headers=mgr_h,
        json={"can_view": True, "can_edit": True, "can_add_documents": True, "can_edit_documents": False, "can_delete_documents": False},
    )
    assert grant.status_code == 200
    assert grant.json()["can_view"] is True
    assert grant.json()["can_edit"] is False
    assert grant.json()["can_add_documents"] is False

    # Now read_only sees ONLY "قضية أحمد" and its document
    ro_cases = client.get("/api/v1/cases", headers=ro_h).json()
    assert [c["id"] for c in ro_cases] == [c_ahmed["id"]]
    ro_docs = client.get("/api/v1/documents", headers=ro_h).json()
    assert [d["id"] for d in ro_docs] == [d_ahmed["id"]]

    # read_only can view inline, CANNOT download (403), and CANNOT access secret case's file (403)
    assert client.get(f"/api/v1/documents/{d_ahmed['id']}/file?download=false", headers=ro_h).status_code == 200
    assert client.get(f"/api/v1/documents/{d_ahmed['id']}/file?download=true", headers=ro_h).status_code == 403
    assert client.get(f"/api/v1/documents/{d_secret['id']}/file?download=false", headers=ro_h).status_code == 403

    # Verify list & revoke Case ACL
    grants = client.get("/api/v1/case-access", headers=mgr_h).json()
    ro_grants = [g for g in grants if g["user_id"] == ro["id"]]
    assert len(ro_grants) == 1
    assert ro_grants[0]["case_title"] == "قضية أحمد"

    rev = client.delete(f"/api/v1/users/{ro['id']}/case-access/{c_ahmed['id']}", headers=mgr_h)
    assert rev.status_code == 200
    assert len(client.get("/api/v1/cases", headers=ro_h).json()) == 0
