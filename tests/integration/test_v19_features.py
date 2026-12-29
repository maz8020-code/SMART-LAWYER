import io
from docx import Document as DocxDocument
from pypdf import PdfReader, PdfWriter


def _bootstrap_admin(client):
    client.post(
        "/api/v1/auth/setup-initial-admin",
        json={
            "username": "admin_v19",
            "full_name": "مدير النظام",
            "password": "StrongPassword!123",
            "branch_name": "عدن",
        },
    )
    tok = client.post(
        "/api/v1/auth/login",
        json={"username": "admin_v19", "password": "StrongPassword!123"},
    ).json()["access_token"]
    admin_h = {"Authorization": f"Bearer {tok}"}
    mgr = client.post(
        "/api/v1/users",
        headers=admin_h,
        json={
            "username": "mgr_v19",
            "full_name": "مدير المكتب",
            "password": "StrongPassword!123",
            "role_code": "office_manager",
        },
    )
    assert mgr.status_code == 201
    mgr_tok = client.post(
        "/api/v1/auth/login",
        json={"username": "mgr_v19", "password": "StrongPassword!123"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {mgr_tok}"}, mgr.json()["id"]


def _make_pdf_bytes(num_pages: int = 2) -> bytes:
    w = PdfWriter()
    for _ in range(num_pages):
        w.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def _make_docx_bytes(text: str) -> bytes:
    d = DocxDocument()
    d.add_paragraph(text)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_hijri_conversion_and_deadline_calculator(client):
    admin_headers, mgr_id = _bootstrap_admin(client)
    r = client.get("/api/v1/deadlines/hijri?gregorian_date=2026-12-29", headers=admin_headers)
    assert r.status_code == 200
    assert "هـ" in r.json()["hijri_ar"]

    cl = client.post("/api/v1/clients", json={"full_name": "أحمد محمد الصالح", "client_type": "INDIVIDUAL"}, headers=admin_headers)
    assert cl.status_code == 201
    cid = cl.json()["id"]

    cs = client.post("/api/v1/cases", json={
        "case_number": "C-190-1",
        "title": "دعوى تجارية هامة",
        "case_type": "COMMERCIAL",
        "legal_category": "تجاري",
        "lead_lawyer_id": mgr_id,
        "client_id": cid,
        "court_name": "محكمة استئناف عدن",
        "opponent_name": "شركة الأمل",
    }, headers=admin_headers)
    assert cs.status_code == 201
    case_id = cs.json()["id"]

    dc = client.post("/api/v1/deadlines/calculate", json={
        "notification_date": "2026-12-01",
        "case_type": "commercial_appeal",
        "skip_weekend": True,
        "case_id": case_id,
        "add_to_calendar": True,
    }, headers=admin_headers)
    assert dc.status_code == 200
    d_body = dc.json()
    assert d_body["days_counted"] == 30
    assert d_body["created_task_id"] is not None
    assert d_body["final_due_date"] == "2026-12-31"

    # Fuzzy Arabic search: hamza & ta-marbuta tolerance
    sr = client.get("/api/v1/search/unified?q=احمد صالح", headers=admin_headers)
    assert sr.status_code == 200
    assert any("أحمد" in c["title"] for c in sr.json()["results"]["clients"])

    sr2 = client.get("/api/v1/search/unified?q=محكمه عدن", headers=admin_headers)
    assert sr2.status_code == 200
    assert any("C-190-1" in c["title"] for c in sr2.json()["results"]["cases"])

    tl = client.get(f"/api/v1/cases/{case_id}/timeline-hijri", headers=admin_headers)
    assert tl.status_code == 200
    assert tl.json()["total_events"] >= 2

    pr = client.get("/api/v1/reports/productivity", headers=admin_headers)
    assert pr.status_code == 200
    assert pr.json()["totals"]["total_cases"] >= 1

    ex = client.post(f"/api/v1/cases/{case_id}/export-encrypted", json={"passphrase": "StrongPassword123"}, headers=admin_headers)
    assert ex.status_code == 200
    assert ex.content.startswith(b"SLCASE1\x00")
    assert ex.headers.get("X-SmartLawyer-Bundle-SHA256")


def test_custom_docx_templates_and_pdf_toolkit(client):
    admin_headers, mgr_id = _bootstrap_admin(client)
    tpl_bytes = _make_docx_bytes("العميل: {{client_name}} | التاريخ الهجري: {{date_hijri}}")
    up = client.post(
        "/api/v1/custom-templates/upload",
        data={"name": "نموذج إنذار مخصّص"},
        files={"file": ("notice.docx", tpl_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        headers=admin_headers,
    )
    assert up.status_code == 200
    tid = up.json()["id"]

    ren = client.post(
        f"/api/v1/custom-templates/{tid}/render",
        json={"extra_values": {"client_name": "سالم العولقي"}},
        headers=admin_headers,
    )
    assert ren.status_code == 200
    rendered_doc = DocxDocument(io.BytesIO(ren.content))
    full_txt = "\n".join(p.text for p in rendered_doc.paragraphs)
    assert "سالم العولقي" in full_txt
    assert "هـ" in full_txt

    dl = client.delete(f"/api/v1/custom-templates/{tid}", headers=admin_headers)
    assert dl.status_code == 200

    p1 = _make_pdf_bytes(2)
    p2 = _make_pdf_bytes(3)
    mg = client.post(
        "/api/v1/pdf-tools/merge",
        files=[("files", ("a.pdf", p1, "application/pdf")), ("files", ("b.pdf", p2, "application/pdf"))],
        headers=admin_headers,
    )
    assert mg.status_code == 200
    assert len(PdfReader(io.BytesIO(mg.content)).pages) == 5

    sp = client.post(
        "/api/v1/pdf-tools/split",
        data={"pages": "1,3-4"},
        files={"file": ("m.pdf", mg.content, "application/pdf")},
        headers=admin_headers,
    )
    assert sp.status_code == 200
    assert len(PdfReader(io.BytesIO(sp.content)).pages) == 3

    rt = client.post(
        "/api/v1/pdf-tools/rotate",
        data={"angle": "90", "pages": "1"},
        files={"file": ("m.pdf", p1, "application/pdf")},
        headers=admin_headers,
    )
    assert rt.status_code == 200
    assert PdfReader(io.BytesIO(rt.content)).pages[0].rotation == 90

    cp = client.post(
        "/api/v1/pdf-tools/compress",
        files={"file": ("m.pdf", p1, "application/pdf")},
        headers=admin_headers,
    )
    assert cp.status_code == 200
    assert len(PdfReader(io.BytesIO(cp.content)).pages) == 2

    fw = client.get("/api/v1/settings/firewall-helper", headers=admin_headers)
    assert fw.status_code == 200
    assert "enable_office_lan_firewall.ps1" in fw.json()["script_relative_path"]
