import io
from PIL import Image


def _setup_and_login(client):
    r = client.post(
        "/api/v1/auth/setup-initial-admin",
        json={
            "username": "sysadmin_lib",
            "full_name": "مدير النظام",
            "password": "StrongPassword!123",
            "branch_name": "المقر الرئيسي - عدن",
        },
    )
    assert r.status_code == 201
    tok = client.post(
        "/api/v1/auth/login",
        json={"username": "sysadmin_lib", "password": "StrongPassword!123"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def _make_minimal_pdf_bytes() -> bytes:
    return (
        b"%PDF-1.4\n"
        b"1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n"
        b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n"
        b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>endobj\n"
        b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n"
        b"trailer<< /Size 4 /Root 1 0 R >>\nstartxref\n190\n%%EOF\n"
    )


def test_legal_library_presets_and_batch_file_upload(client):
    headers = _setup_and_login(client)

    # 1. Verify Yemeni law presets endpoint
    presets_res = client.get("/api/v1/legal-library/presets", headers=headers)
    assert presets_res.status_code == 200
    presets = presets_res.json()
    codes = {p["code"] for p in presets}
    assert "PENAL_CODE" in codes
    assert "LABOR_CODE" in codes
    assert "CIVIL_CODE" in codes

    # 2. Batch upload: 1 PDF + 1 PNG for Penal Code without official source -> auto-downgraded to UNVERIFIED
    files = [
        ("files", ("penal_code_1994.pdf", _make_minimal_pdf_bytes(), "application/pdf")),
        ("files", ("penal_page_1.png", _make_png_bytes(), "image/png")),
    ]
    up = client.post(
        "/api/v1/legal-library/documents/upload",
        headers=headers,
        files=files,
        data={
            "law_category": "PENAL_CODE",
            "legislation_name": "قانون الجرائم والعقوبات اليمني",
            "legal_status": "IN_FORCE",
            "notes": "نسخة المكتب الممسوحة ضوئياً",
            "auto_extract_text": "true",
        },
    )
    assert up.status_code == 201, up.text
    body = up.json()
    assert body["uploaded_count"] == 2
    assert body["legal_status"] == "UNVERIFIED"
    doc_id = body["documents"][0]["id"]
    assert len(body["documents"][0]["sha256_hash"]) == 64

    # 3. Upload Labor Code WITH official source -> stays IN_FORCE
    up2 = client.post(
        "/api/v1/legal-library/documents/upload",
        headers=headers,
        files=[("files", ("labor_law.pdf", _make_minimal_pdf_bytes(), "application/pdf"))],
        data={
            "law_category": "LABOR_CODE",
            "legislation_name": "قانون العمل اليمني",
            "official_source": "الجريدة الرسمية للجمهورية اليمنية - العدد 5 لسنة 1995م",
            "legal_status": "IN_FORCE",
        },
    )
    assert up2.status_code == 201
    assert up2.json()["legal_status"] == "IN_FORCE"

    # 4. Filter by law_category
    penal_list = client.get("/api/v1/legal-library/documents?law_category=PENAL_CODE", headers=headers)
    assert penal_list.status_code == 200
    assert len(penal_list.json()) == 2

    labor_list = client.get("/api/v1/legal-library/documents?law_category=LABOR_CODE", headers=headers)
    assert labor_list.status_code == 200
    assert len(labor_list.json()) == 1

    # 5. View / download original file with auth
    view_res = client.get(f"/api/v1/legal-library/documents/{doc_id}/file", headers=headers)
    assert view_res.status_code == 200
    assert view_res.content.startswith(b"%PDF-")

    # 6. Delete document as system_admin
    del_res = client.delete(f"/api/v1/legal-library/documents/{doc_id}", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True
