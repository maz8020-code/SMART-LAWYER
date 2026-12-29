from __future__ import annotations

import hashlib
import uuid
from urllib.parse import quote
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.api.v1.cases import _authorized_case_ids
from backend.security.rbac import check_case_access
from backend.services.firm_settings_service import resolve_active_data_dir
from backend.core.database import get_db
from backend.models.core import User, UserSession
from backend.models.documents import Document, DocumentDerivative
from backend.models.legal_ai import EvidenceItem, Witness
from backend.models.office import Case, Client, ContractOrPOA, CourtSession, Task
from backend.security.rbac import get_current_user
from backend.services.audit_service import record_audit_event
from backend.services.case_export_service import build_encrypted_case_bundle
from backend.services.custom_templates_service import (
    AVAILABLE_PLACEHOLDERS,
    delete_custom_template,
    list_custom_templates,
    render_custom_template,
    save_custom_template,
)
from backend.services.firm_settings_service import load_firm_settings
from backend.services.hijri_service import (
    DEADLINE_PRESETS,
    calculate_legal_deadline,
    format_hijri_ar,
    format_hijri_numeric,
)
from backend.services.pdf_dossier_service import build_case_dossier_pdf
from backend.services.pdf_toolkit_service import compress_pdf, merge_pdfs, rotate_pdf, split_pdf


def _can_access_case(db: Session, user: User, case_id: str) -> bool:
    case = db.get(Case, case_id)
    if not case:
        return False
    return case.lead_lawyer_id == user.id or check_case_access(db, user, case_id, "view")

router = APIRouter(tags=["v1.9.0 Court, Templates, PDF Toolkit & Reports"])


class DeadlineCalcRequest(BaseModel):
    notification_date: date
    case_type: Literal[
        "civil_appeal",
        "civil_cassation",
        "commercial_appeal",
        "personal_status_appeal",
        "criminal_appeal",
        "criminal_cassation",
        "custom",
    ] = "civil_appeal"
    custom_days: int | None = Field(default=None, ge=1, le=730)
    skip_weekend: bool = True
    case_id: str | None = None
    add_to_calendar: bool = False
    notes: str | None = None


class CaseExportRequest(BaseModel):
    passphrase: str = Field(min_length=6, max_length=128)


class CustomTemplateRenderRequest(BaseModel):
    case_id: str | None = None
    extra_values: dict[str, str] = Field(default_factory=dict)


# ---------- 1. Hijri Dual Date & Smart Legal Deadline Calculator ----------

@router.get("/deadlines/presets")
def get_deadline_presets(_current: tuple[User, UserSession] = Depends(get_current_user)):
    return {"presets": DEADLINE_PRESETS}


@router.get("/deadlines/hijri")
def convert_to_hijri(
    gregorian_date: date = Query(default_factory=date.today),
    _current: tuple[User, UserSession] = Depends(get_current_user),
):
    return {
        "gregorian_date": gregorian_date.isoformat(),
        "hijri_ar": format_hijri_ar(gregorian_date),
        "hijri_numeric": format_hijri_numeric(gregorian_date),
    }


@router.post("/deadlines/calculate")
def calculate_deadline(
    payload: DeadlineCalcRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    try:
        result = calculate_legal_deadline(
            notification_date=payload.notification_date,
            case_type=payload.case_type,
            custom_days=payload.custom_days,
            skip_weekend=payload.skip_weekend,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    created_task_id = None
    if payload.add_to_calendar:
        if user.role.code == "read_only":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="حساب القراءة فقط لا يمكنه إضافة مواعيد للتقويم.")
        if payload.case_id and not _can_access_case(db, user, payload.case_id):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ليس لديك صلاحية الوصول إلى هذه القضية.")
        due_d = date.fromisoformat(result["final_due_date"])
        title = f"آخر موعد: {result['label_ar']} ({result['final_due_hijri']})"
        desc_parts = [
            f"تاريخ الإعلان: {result['notification_date']} ({result['notification_hijri']})",
            f"المدة المحتسبة: {result['days_counted']} يوماً",
            f"تاريخ الاستحقاق النهائي: {result['final_due_date']} ({result['final_due_hijri']})",
        ]
        if result["weekend_shifted"]:
            desc_parts.append("ملاحظة: تم ترحيل الموعد من عطلة نهاية الأسبوع (الجمعة/السبت) إلى أول يوم عمل.")
        if payload.notes:
            desc_parts.append(f"ملاحظات المحامي: {payload.notes.strip()}")
        task = Task(
            case_id=payload.case_id,
            title=title[:200],
            description="\n".join(desc_parts),
            assigned_to_id=user.id,
            due_date=due_d,
            priority="HIGH",
            status="OPEN",
        )
        db.add(task)
        db.commit()
        db.refresh(task)
        created_task_id = task.id
        record_audit_event(db, actor_user_id=user.id, actor_username=user.username, action_type="DEADLINE_ADDED", target_entity="tasks", target_id=task.id, details={"case_type": payload.case_type, "due": result["final_due_date"]})

    result["created_task_id"] = created_task_id
    return result


# ---------- 2. Visual Case Timeline ----------

@router.get("/cases/{case_id}/timeline-hijri")
def get_case_timeline(
    case_id: str,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if not _can_access_case(db, user, case_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ليس لديك صلاحية الوصول إلى هذه القضية.")
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="القضية غير موجودة.")

    events: list[dict] = []

    if case.created_at:
        d = case.created_at.date()
        events.append({
            "type": "case_created",
            "label_ar": "فتح ملف القضية",
            "title": f"{case.case_number} — {case.title}",
            "detail": f"المحكمة: {case.court_name or 'غير محددة'}",
            "event_date": d.isoformat(),
            "hijri_ar": format_hijri_ar(d),
        })

    for poa in db.execute(select(ContractOrPOA).where(ContractOrPOA.case_id == case_id)).scalars().all():
        d = poa.issue_date or poa.created_at.date()
        events.append({
            "type": "poa",
            "label_ar": "وكالة / عقد",
            "title": poa.title,
            "detail": f"الحالة: {poa.status}" + (f" | الانتهاء: {poa.expiry_date.isoformat()}" if poa.expiry_date else ""),
            "event_date": d.isoformat(),
            "hijri_ar": format_hijri_ar(d),
        })

    for sess in db.execute(select(CourtSession).where(CourtSession.case_id == case_id)).scalars().all():
        events.append({
            "type": "session",
            "label_ar": "جلسة محكمة",
            "title": f"جلسة {sess.court_name or case.court_name or ''} ({sess.status})",
            "detail": sess.decision_summary or sess.follow_up_notes or "",
            "event_date": sess.session_date.isoformat(),
            "hijri_ar": format_hijri_ar(sess.session_date),
        })

    for ev in db.execute(select(EvidenceItem).where(EvidenceItem.case_id == case_id)).scalars().all():
        d = ev.collected_at.date() if getattr(ev, "collected_at", None) else ev.created_at.date()
        events.append({
            "type": "evidence",
            "label_ar": "دليل / مبرز",
            "title": ev.title,
            "detail": ev.description or "",
            "event_date": d.isoformat(),
            "hijri_ar": format_hijri_ar(d),
        })

    for doc in db.execute(select(Document).where(Document.case_id == case_id)).scalars().all():
        d = doc.document_date or doc.uploaded_at.date()
        events.append({
            "type": "document",
            "label_ar": "مستند مؤرشف",
            "title": doc.original_filename,
            "detail": f"التصنيف: {doc.doc_category}",
            "event_date": d.isoformat(),
            "hijri_ar": format_hijri_ar(d),
        })

    for task in db.execute(select(Task).where(Task.case_id == case_id)).scalars().all():
        if task.due_date:
            events.append({
                "type": "deadline",
                "label_ar": "مهمة / موعد طعن",
                "title": task.title,
                "detail": task.description or "",
                "event_date": task.due_date.isoformat(),
                "hijri_ar": format_hijri_ar(task.due_date),
            })

    events.sort(key=lambda e: e["event_date"])
    return {
        "case_id": case.id,
        "case_number": case.case_number,
        "case_title": case.title,
        "total_events": len(events),
        "events": events,
    }


# ---------- 3. Encrypted Single-Case Export (.slcase) ----------

@router.post("/cases/{case_id}/export-encrypted")
def export_case_encrypted(
    case_id: str,
    payload: CaseExportRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="حساب القراءة فقط محظور من تصدير ملفات القضايا.")
    if not _can_access_case(db, user, case_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ليس لديك صلاحية الوصول إلى هذه القضية.")
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="القضية غير موجودة.")

    client = db.get(Client, case.client_id) if case.client_id else None
    sessions = db.execute(select(CourtSession).where(CourtSession.case_id == case_id).order_by(CourtSession.session_date)).scalars().all()
    evidence = db.execute(select(EvidenceItem).where(EvidenceItem.case_id == case_id)).scalars().all()
    witnesses = db.execute(select(Witness).where(Witness.case_id == case_id)).scalars().all()
    docs = db.execute(select(Document).where(Document.case_id == case_id)).scalars().all()

    dossier_pdf = None
    try:
        firm = load_firm_settings()
        dossier_pdf = build_case_dossier_pdf(
            case_data={
                "case_number": case.case_number,
                "title": case.title,
                "case_type": case.case_type,
                "status": case.status,
                "court_name": case.court_name,
                "opponent_name": case.opponent_name,
                "summary": getattr(case, "summary", None),
            },
            client_data={"full_name": client.full_name, "phone": client.phone} if client else {},
            sessions=[{"session_date": s.session_date.isoformat(), "status": s.status, "decision_summary": s.decision_summary} for s in sessions],
            evidence=[{"title": e.title, "evidence_type": getattr(e, "evidence_type", ""), "description": e.description} for e in evidence],
            witnesses=[{"full_name": w.full_name, "role_description": getattr(w, "role_description", "")} for w in witnesses],
            documents=[{"original_filename": d.original_filename, "doc_category": d.doc_category, "sha256_hash": d.sha256_hash} for d in docs],
            firm_settings=firm,
        )
    except Exception:
        dossier_pdf = None

    doc_files: list[tuple[str, bytes]] = []
    for d in docs:
        p = Path(d.immutable_vault_path)
        if p.exists() and p.is_file():
            doc_files.append((f"{d.id[:8]}_{d.original_filename}", p.read_bytes()))

    manifest = {
        "case_id": case.id,
        "case_number": case.case_number,
        "title": case.title,
        "client_name": client.full_name if client else None,
        "court_name": case.court_name,
        "status": case.status,
        "documents_count": len(doc_files),
        "sessions_count": len(sessions),
        "evidence_count": len(evidence),
        "witnesses_count": len(witnesses),
    }

    try:
        blob, sha_hex = build_encrypted_case_bundle(manifest, dossier_pdf, doc_files, payload.passphrase)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    record_audit_event(db, actor_user_id=user.id, actor_username=user.username, action_type="CASE_EXPORT_ENCRYPTED", target_entity="cases", target_id=case.id, details={"sha256": sha_hex, "docs": len(doc_files)})
    safe_case_no = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in (case.case_number or case.id[:8]))
    return Response(
        content=blob,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="case_{safe_case_no}.slcase"',
            "X-SmartLawyer-Bundle-SHA256": sha_hex,
        },
    )


# ---------- 4. Non-Financial Firm & Lawyer Productivity Reports ----------

@router.get("/reports/productivity")
def get_productivity_report(
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    allowed_case_ids = _authorized_case_ids(db, user)
    today = date.today()
    month_start = date(today.year, today.month, 1)

    case_stmt = select(Case)
    if allowed_case_ids is not None:
        case_stmt = case_stmt.where(Case.id.in_(allowed_case_ids)) if allowed_case_ids else case_stmt.where(False)
    cases = db.execute(case_stmt).scalars().all()

    active_cases = sum(1 for c in cases if (c.status or "").upper() in ("ACTIVE", "OPEN", "IN_PROGRESS"))
    closed_cases = sum(1 for c in cases if (c.status or "").upper() in ("CLOSED", "ARCHIVED", "JUDGMENT_ISSUED"))

    sess_stmt = select(CourtSession)
    if allowed_case_ids is not None:
        sess_stmt = sess_stmt.where(CourtSession.case_id.in_(allowed_case_ids)) if allowed_case_ids else sess_stmt.where(False)
    sessions = db.execute(sess_stmt).scalars().all()
    postponed_sessions = sum(1 for s in sessions if (s.status or "").upper() == "POSTPONED")
    upcoming_sessions = sum(1 for s in sessions if s.session_date >= today and (s.status or "").upper() == "SCHEDULED")

    task_rows = db.execute(select(Task)).scalars().all()
    overdue_tasks = sum(1 for t in task_rows if t.due_date and t.due_date < today and (t.status or "").upper() != "DONE")
    completed_tasks = sum(1 for t in task_rows if (t.status or "").upper() == "DONE")

    docs_this_month = db.execute(
        select(func.count(Document.id)).where(Document.uploaded_at >= datetime(month_start.year, month_start.month, 1, tzinfo=timezone.utc))
    ).scalar() or 0

    # Per-lawyer workload (non-financial)
    users_map = {u.id: u.full_name for u in db.execute(select(User)).scalars().all()}
    per_lawyer: dict[str, dict] = {}
    for c in cases:
        uid = c.lead_lawyer_id or "unassigned"
        entry = per_lawyer.setdefault(uid, {
            "lawyer_name": users_map.get(uid, "غير معيّن"),
            "total_cases": 0,
            "active_cases": 0,
            "closed_cases": 0,
        })
        entry["total_cases"] += 1
        if (c.status or "").upper() in ("ACTIVE", "OPEN", "IN_PROGRESS"):
            entry["active_cases"] += 1
        if (c.status or "").upper() in ("CLOSED", "ARCHIVED", "JUDGMENT_ISSUED"):
            entry["closed_cases"] += 1

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generated_hijri": format_hijri_ar(today),
        "firm": load_firm_settings(),
        "totals": {
            "total_cases": len(cases),
            "active_cases": active_cases,
            "closed_cases": closed_cases,
            "postponed_sessions": postponed_sessions,
            "upcoming_sessions": upcoming_sessions,
            "overdue_tasks": overdue_tasks,
            "completed_tasks": completed_tasks,
            "documents_archived_this_month": int(docs_this_month),
        },
        "by_lawyer": sorted(per_lawyer.values(), key=lambda x: x["total_cases"], reverse=True),
    }


# ---------- 5. Custom Firm Word (.docx) Templates ----------

@router.get("/custom-templates")
def api_list_custom_templates(_current: tuple[User, UserSession] = Depends(get_current_user)):
    return {
        "placeholders": AVAILABLE_PLACEHOLDERS,
        "templates": list_custom_templates(),
    }


@router.post("/custom-templates/upload")
async def api_upload_custom_template(
    name: str = Form(...),
    file: UploadFile = File(...),
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="حساب القراءة فقط لا يمكنه رفع قوالب.")
    content = await file.read()
    try:
        item = save_custom_template(name, file.filename or "template.docx", content, user.username)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    record_audit_event(db, actor_user_id=user.id, actor_username=user.username, action_type="CUSTOM_TEMPLATE_UPLOADED", target_entity="custom_templates", target_id=item["id"], details={"name": item["name"]})
    return item


@router.delete("/custom-templates/{template_id}")
def api_delete_custom_template(
    template_id: str,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code not in ("system_admin", "office_manager"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="حذف القوالب متاح لمدير النظام أو مدير المكتب فقط.")
    if not delete_custom_template(template_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="القالب غير موجود.")
    record_audit_event(db, actor_user_id=user.id, actor_username=user.username, action_type="CUSTOM_TEMPLATE_DELETED", target_entity="custom_templates", target_id=template_id)
    return {"deleted": True, "id": template_id}


@router.post("/custom-templates/{template_id}/render")
def api_render_custom_template(
    template_id: str,
    payload: CustomTemplateRenderRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="حساب القراءة فقط لا يمكنه تصدير مستندات Word.")

    today = date.today()
    firm = load_firm_settings()
    replacements = {
        "{{client_name}}": "",
        "{{opponent_name}}": "",
        "{{case_number}}": "",
        "{{case_title}}": "",
        "{{court_name}}": "",
        "{{judge_name}}": "",
        "{{firm_name}}": firm.get("firm_name") or "",
        "{{date_gregorian}}": today.isoformat(),
        "{{date_hijri}}": format_hijri_ar(today),
    }

    if payload.case_id:
        if not _can_access_case(db, user, payload.case_id):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ليس لديك صلاحية الوصول إلى هذه القضية.")
        case = db.get(Case, payload.case_id)
        if case:
            client = db.get(Client, case.client_id) if case.client_id else None
            replacements["{{case_number}}"] = case.case_number or ""
            replacements["{{case_title}}"] = case.title or ""
            replacements["{{court_name}}"] = case.court_name or ""
            replacements["{{opponent_name}}"] = case.opponent_name or ""
            replacements["{{client_name}}"] = client.full_name if client else ""

    for k, v in payload.extra_values.items():
        tag = k if k.startswith("{{") else f"{{{{{k}}}}}"
        replacements[tag] = str(v)

    try:
        docx_bytes, tpl_name = render_custom_template(template_id, replacements)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    safe_name = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in tpl_name) or "document"
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename=\"custom_template.docx\"; filename*=UTF-8''{quote(tpl_name)}.docx"},
    )


# ---------- 6. Local PDF Toolkit (Merge / Split / Rotate / Compress) ----------

@router.post("/pdf-tools/merge")
async def api_pdf_merge(
    files: list[UploadFile] = File(...),
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="حساب القراءة فقط محظور من تعديل ملفات PDF.")
    blobs = [await f.read() for f in files]
    try:
        merged = merge_pdfs(blobs)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return Response(
        content=merged,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="merged_document.pdf"'},
    )


@router.post("/pdf-tools/split")
async def api_pdf_split(
    file: UploadFile = File(...),
    pages: str = Form(...),
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="حساب القراءة فقط محظور من تعديل ملفات PDF.")
    blob = await file.read()
    try:
        result = split_pdf(blob, pages)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return Response(
        content=result,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="extracted_pages.pdf"'},
    )


@router.post("/pdf-tools/rotate")
async def api_pdf_rotate(
    file: UploadFile = File(...),
    angle: int = Form(default=90),
    pages: str = Form(default=""),
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="حساب القراءة فقط محظور من تعديل ملفات PDF.")
    blob = await file.read()
    try:
        result = rotate_pdf(blob, angle=angle, pages_spec=pages)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return Response(
        content=result,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="rotated_document.pdf"'},
    )


@router.post("/pdf-tools/compress")
async def api_pdf_compress(
    file: UploadFile = File(...),
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="حساب القراءة فقط محظور من تعديل ملفات PDF.")
    blob = await file.read()
    try:
        result = compress_pdf(blob)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return Response(
        content=result,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="compressed_document.pdf"',
            "X-Original-Size": str(len(blob)),
            "X-Compressed-Size": str(len(result)),
        },
    )


# ---------- 7. Document Draft Versioning ----------

@router.get("/documents/{doc_id}/versions")
def list_document_versions(
    doc_id: str,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستند غير موجود.")
    if doc.case_id and not _can_access_case(db, user, doc.case_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ليس لديك صلاحية الوصول إلى هذا المستند.")
    rows = db.execute(
        select(DocumentDerivative)
        .where(DocumentDerivative.document_id == doc_id, DocumentDerivative.derivative_type.like("VERSION_%"))
        .order_by(DocumentDerivative.created_at)
    ).scalars().all()
    return {
        "document_id": doc_id,
        "original_filename": doc.original_filename,
        "versions": [
            {
                "id": r.id,
                "version_tag": r.derivative_type.replace("VERSION_", ""),
                "sha256_hash": r.sha256_hash,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.post("/documents/{doc_id}/versions")
async def upload_document_version(
    doc_id: str,
    file: UploadFile = File(...),
    label: str = Form(default=""),
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="حساب القراءة فقط لا يمكنه رفع إصدارات جديدة.")
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستند غير موجود.")
    if doc.case_id and not _can_access_case(db, user, doc.case_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ليس لديك صلاحية تعديل هذا المستند.")

    existing_count = db.execute(
        select(func.count(DocumentDerivative.id)).where(
            DocumentDerivative.document_id == doc_id,
            DocumentDerivative.derivative_type.like("VERSION_%"),
        )
    ).scalar() or 0
    next_num = int(existing_count) + 2  # v1 is the immutable original
    tag = (label.strip() or f"v{next_num}")[:24]
    blob = await file.read()
    sha_hex = hashlib.sha256(blob).hexdigest()

    ver_dir = resolve_active_data_dir() / "document_versions" / doc_id
    ver_dir.mkdir(parents=True, exist_ok=True)
    ext = Path(file.filename or "file.bin").suffix or ".bin"
    stored = ver_dir / f"{uuid.uuid4().hex[:10]}_{tag}{ext}"
    stored.write_bytes(blob)

    deriv = DocumentDerivative(
        document_id=doc_id,
        derivative_type=f"VERSION_{tag}",
        file_path=str(stored),
        sha256_hash=sha_hex,
        created_by_id=user.id,
    )
    db.add(deriv)
    db.commit()
    db.refresh(deriv)
    record_audit_event(db, actor_user_id=user.id, actor_username=user.username, action_type="DOCUMENT_VERSION_ADDED", target_entity="documents", target_id=doc_id, details={"version": tag, "sha256": sha_hex})
    return {"id": deriv.id, "version_tag": tag, "sha256_hash": sha_hex, "size_bytes": len(blob)}


# ---------- 8. LAN Firewall Repair Helper Metadata ----------

@router.get("/settings/firewall-helper")
def firewall_helper_info(_current: tuple[User, UserSession] = Depends(get_current_user)):
    return {
        "script_relative_path": r"scripts\enable_office_lan_firewall.ps1",
        "powershell_command": r'Start-Process powershell -Verb RunAs -ArgumentList "-ExecutionPolicy Bypass -File scripts\enable_office_lan_firewall.ps1"',
        "note_ar": "شغّل هذا الأمر مرة واحدة بصلاحية مسؤول لفتح المنفذ المحلي 8765 في جدار حماية Windows لأجهزة المكتب والهواتف.",
    }
