from __future__ import annotations

import io
import json
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from docx import Document as DocxDocument
from backend.services.firm_settings_service import resolve_active_data_dir

AVAILABLE_PLACEHOLDERS = [
    "{{client_name}}",
    "{{opponent_name}}",
    "{{case_number}}",
    "{{case_title}}",
    "{{court_name}}",
    "{{judge_name}}",
    "{{firm_name}}",
    "{{date_gregorian}}",
    "{{date_hijri}}",
]


def _templates_dir() -> Path:
    d = resolve_active_data_dir() / "custom_templates"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _manifest_path() -> Path:
    return _templates_dir() / "manifest.json"


def _load_manifest() -> list[dict]:
    p = _manifest_path()
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_manifest(items: list[dict]) -> None:
    _manifest_path().write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def list_custom_templates() -> list[dict]:
    return _load_manifest()


def save_custom_template(name: str, original_filename: str, content: bytes, uploaded_by: str) -> dict:
    if not original_filename.lower().endswith(".docx"):
        raise ValueError("يُقبل فقط ملف Word بصيغة .docx.")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            if "word/document.xml" not in zf.namelist():
                raise ValueError("ملف .docx غير صالح.")
    except zipfile.BadZipFile as exc:
        raise ValueError("ملف .docx تالف أو غير صالح.") from exc

    tid = uuid.uuid4().hex[:12]
    safe_file = f"{tid}.docx"
    (_templates_dir() / safe_file).write_bytes(content)

    item = {
        "id": tid,
        "name": name.strip() or Path(original_filename).stem,
        "original_filename": original_filename,
        "stored_filename": safe_file,
        "size_bytes": len(content),
        "uploaded_by": uploaded_by,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    items = _load_manifest()
    items.append(item)
    _save_manifest(items)
    return item


def delete_custom_template(template_id: str) -> bool:
    items = _load_manifest()
    target = next((x for x in items if x["id"] == template_id), None)
    if not target:
        return False
    f = _templates_dir() / target["stored_filename"]
    if f.exists():
        f.unlink()
    _save_manifest([x for x in items if x["id"] != template_id])
    return True


def _replace_in_paragraph(para, replacements: dict[str, str]) -> None:
    full_text = para.text
    updated = full_text
    for k, v in replacements.items():
        if k in updated:
            updated = updated.replace(k, v)
    if updated != full_text:
        if para.runs:
            para.runs[0].text = updated
            for r in para.runs[1:]:
                r.text = ""
        else:
            para.text = updated


def render_custom_template(template_id: str, replacements: dict[str, str]) -> tuple[bytes, str]:
    items = _load_manifest()
    target = next((x for x in items if x["id"] == template_id), None)
    if not target:
        raise FileNotFoundError("القالب المخصّص غير موجود.")
    f = _templates_dir() / target["stored_filename"]
    if not f.exists():
        raise FileNotFoundError("ملف القالب المخصّص مفقود من القرص.")

    doc = DocxDocument(str(f))
    for p in doc.paragraphs:
        _replace_in_paragraph(p, replacements)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    _replace_in_paragraph(p, replacements)
    for section in doc.sections:
        for p in section.header.paragraphs:
            _replace_in_paragraph(p, replacements)
        for p in section.footer.paragraphs:
            _replace_in_paragraph(p, replacements)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue(), target["name"]
