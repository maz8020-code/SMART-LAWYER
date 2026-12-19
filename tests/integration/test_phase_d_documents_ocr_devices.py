import io
import os
from pathlib import Path
from PIL import Image
from backend.ocr_engine.pipeline import extract_legal_entities, preprocess_image_for_ocr


def _setup_mgr(client):
    client.post(
        "/api/v1/auth/setup-initial-admin",
        json={
            "username": "sysadmin",
            "full_name": "مدير النظام",
            "password": "AdminPass#2026",
            "branch_name": "عدن",
        },
    )
    tok = client.post("/api/v1/auth/login", json={"username": "sysadmin", "password": "AdminPass#2026"}).json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}
    cl = client.post("/api/v1/clients", headers=hdr, json={"full_name": "موكل أرشيف", "client_type": "INDIVIDUAL"}).json()
    me = client.get("/api/v1/auth/me", headers=hdr).json()
    mgr = client.post(
        "/api/v1/users",
        headers=hdr,
        json={"username": "mgr_d", "full_name": "مدير مكتب", "password": "MgrPass#2026", "role_code": "office_manager"},
    ).json()
    mgr_tok = client.post("/api/v1/auth/login", json={"username": "mgr_d", "password": "MgrPass#2026"}).json()["access_token"]
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}
    case = client.post(
        "/api/v1/cases",
        headers=mgr_hdr,
        json={
            "case_number": "2026-ARC-01",
            "title": "قضية أرشفة وOCR",
            "case_type": "جنائي",
            "legal_category": "تحقيق",
            "court_name": "المحكمة الجزائية",
            "client_id": cl["id"],
            "lead_lawyer_id": mgr["id"],
        },
    ).json()
    return mgr_hdr, case


def test_spoofed_file_magic_bytes_rejected_and_immutable_original_verified(client):
    mgr_hdr, case = _setup_mgr(client)

    # Spoofed PDF (plain text pretending to be PDF) -> 400
    spoof = client.post(
        "/api/v1/documents/upload",
        headers=mgr_hdr,
        data={"case_id": case["id"], "doc_category": "MINUTES"},
        files={"file": ("fake.pdf", b"not a real pdf header", "application/pdf")},
    )
    assert spoof.status_code == 400

    # Valid PNG upload -> archived immutably with SHA-256
    buf = io.BytesIO()
    Image.new("RGB", (200, 120), color=(240, 240, 240)).save(buf, format="PNG")
    valid = client.post(
        "/api/v1/documents/upload",
        headers=mgr_hdr,
        data={"case_id": case["id"], "doc_category": "SCAN", "keywords": "محضر,جلسة,ختم"},
        files={"file": ("scan_page1.png", buf.getvalue(), "image/png")},
    )
    assert valid.status_code == 201
    doc_id = valid.json()["id"]
    assert len(valid.json()["sha256_hash"]) == 64

    # Integrity verification passes
    v_ok = client.get(f"/api/v1/documents/{doc_id}/verify-integrity", headers=mgr_hdr).json()
    assert v_ok["intact"] is True

    # Run OCR endpoint (handles missing local binary gracefully with manual review flag)
    ocr_res = client.post(f"/api/v1/documents/{doc_id}/ocr", headers=mgr_hdr)
    assert ocr_res.status_code == 200
    assert ocr_res.json()["requires_manual_review"] is True

    # Search by keyword finds archived doc
    found = client.get("/api/v1/documents?q=محضر", headers=mgr_hdr).json()
    assert len(found) == 1 and found[0]["id"] == doc_id


def test_legal_entity_extraction_and_image_preprocessing():
    sample = "محضر جلسة قضية رقم 2026/142 بتاريخ 2026-12-10، المدعي: سالم علي، المدعى عليه: خالد محمد، استناداً إلى المادة 45."
    entities = extract_legal_entities(sample)
    assert "2026/142" in entities["case_numbers"]
    assert "2026-12-10" in entities["dates"]
    assert "45" in entities["legal_articles"]
    assert len(entities["parties"]) >= 2

    buf = io.BytesIO()
    Image.new("RGB", (180, 100), color=(255, 255, 255)).save(buf, format="PNG")
    out_png, meta = preprocess_image_for_ocr(buf.getvalue())
    assert out_png.startswith(b"\x89PNG")
    assert meta["enhanced"] is True


def test_device_discovery_and_scan_profile_validation(client):
    mgr_hdr, case = _setup_mgr(client)
    disc = client.get("/api/v1/devices/discover", headers=mgr_hdr)
    assert disc.status_code == 200
    body = disc.json()
    assert set(body["supported_vendors"]) == {"Canon", "Sharp", "Epson"}

    val = client.post(
        "/api/v1/devices/scan/validate",
        headers=mgr_hdr,
        json={"device_id": "canon-dr-c225", "case_id": case["id"], "dpi": 300, "duplex": True, "multipage_pdf": True},
    )
    assert val.status_code == 200
    assert val.json()["output_format"] == "PDF"
