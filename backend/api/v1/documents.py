from datetime import date
import json
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, Response
from backend.services.pdf_dossier_service import watermark_pdf_bytes
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from backend.core.database import get_db
from backend.document_processing.vault import (
    compute_file_sha256,
    store_derivative_file,
    resolve_vault_file,
    store_immutable_original,
)
from backend.models.core import User, UserCaseAccess, UserSession
from backend.models.documents import Document, DocumentDerivative
from backend.models.office import Case
from backend.ocr_engine.pipeline import OCR_WARNING_AR, run_local_ocr_or_extract
from backend.security.rbac import check_case_access, get_current_user, get_user_permission_codes
from backend.services.audit_service import record_audit_event

router = APIRouter(prefix="/documents", tags=["Smart Archiving & OCR"])


def _serialize_doc(d: Document) -> dict:
    return {
        "id": d.id,
        "case_id": d.case_id,
        "client_id": d.client_id,
        "doc_category": d.doc_category,
        "document_date": d.document_date,
        "original_filename": d.original_filename,
        "mime_type": d.mime_type,
        "file_extension": d.file_extension,
        "file_size_bytes": d.file_size_bytes,
        "sha256_hash": d.sha256_hash,
        "keywords": d.keywords,
        "notes": d.notes,
        "ocr_status": d.ocr_status,
        "ocr_confidence_score": d.ocr_confidence_score,
        "requires_manual_review": d.requires_manual_review,
        "ocr_warning": OCR_WARNING_AR,
        "extracted_entities": json.loads(d.extracted_entities_json) if d.extracted_entities_json else {},
        "source_device": d.source_device,
        "uploaded_by_id": d.uploaded_by_id,
        "uploaded_at": d.uploaded_at,
    }


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    doc_category: str = Form("GENERAL"),
    case_id: str | None = Form(None),
    client_id: str | None = Form(None),
    document_date: date | None = Form(None),
    keywords: str | None = Form(None),
    notes: str | None = Form(None),
    source_device: str | None = Form(None),
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="مستخدم القراءة فقط لا يمكنه رفع المستندات.")

    if case_id:
        case = db.execute(select(Case).where(Case.id == case_id)).scalar_one_or_none()
        if not case:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="القضية غير موجودة.")
        if case.lead_lawyer_id != user.id and not check_case_access(db, user, case.id, "add_document"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ليس لديك صلاحية إضافة مستندات لهذه القضية.")
        if not client_id:
            client_id = case.client_id

    data = await file.read()
    try:
        vault_path, sha256_hex, ext, mime_type = store_immutable_original(file.filename or "upload.bin", data)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    doc = Document(
        case_id=case_id,
        client_id=client_id,
        doc_category=doc_category.strip(),
        document_date=document_date,
        original_filename=file.filename or f"document{ext}",
        immutable_vault_path=vault_path,
        mime_type=mime_type,
        file_extension=ext,
        file_size_bytes=len(data),
        sha256_hash=sha256_hex,
        keywords=keywords,
        notes=notes,
        source_device=source_device,
        uploaded_by_id=user.id,
    )
    db.add(doc)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="DOCUMENT_ARCHIVED",
        target_entity="document",
        target_id=doc.id,
        details={"filename": doc.original_filename, "sha256": sha256_hex, "case_id": case_id},
    )
    db.commit()
    db.refresh(doc)
    return _serialize_doc(doc)


@router.post("/{document_id}/ocr")
def run_document_ocr(
    document_id: str,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستند غير موجود.")

    result = run_local_ocr_or_extract(str(resolve_vault_file(doc.immutable_vault_path)), doc.file_extension)
    doc.ocr_status = result["status"]
    doc.ocr_text = result["text"]
    doc.ocr_confidence_score = result["confidence_score"]
    doc.requires_manual_review = result["requires_manual_review"]
    doc.extracted_entities_json = json.dumps(result["entities"], ensure_ascii=False)

    # Save OCR text as a separate derivative copy (original file untouched!)
    if result["text"]:
        deriv_path, deriv_hash = store_derivative_file(
            doc.id, "ocr_text", ".txt", result["text"].encode("utf-8")
        )
        db.add(
            DocumentDerivative(
                document_id=doc.id,
                derivative_type="OCR_TEXT",
                file_path=deriv_path,
                sha256_hash=deriv_hash,
                notes=f"engine={result['engine']}, confidence={result['confidence_score']}",
                created_by_id=user.id,
            )
        )

    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="DOCUMENT_OCR_EXECUTED",
        target_entity="document",
        target_id=doc.id,
        details={"status": doc.ocr_status, "confidence": doc.ocr_confidence_score},
    )
    db.commit()
    return {**_serialize_doc(doc), "ocr_result": result}


@router.get("/{document_id}/verify-integrity")
def verify_document_integrity(
    document_id: str,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _user, _ = current
    doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستند غير موجود.")

    p = resolve_vault_file(doc.immutable_vault_path)
    if not p.exists():
        return {"document_id": doc.id, "intact": False, "reason": "file_missing"}

    current_hash = compute_file_sha256(p)
    intact = current_hash == doc.sha256_hash
    return {
        "document_id": doc.id,
        "intact": intact,
        "recorded_sha256": doc.sha256_hash,
        "current_sha256": current_hash,
        "note": "البصمة الرقمية تتحقق من عدم تغير الملف منذ تسجيله، ولا تثبت بمفردها صحة مضمون الدليل.",
    }


@router.get("/{document_id}/file")
def view_or_download_document(
    document_id: str,
    download: bool = Query(default=False),
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if download and user.role.code == "read_only":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="التحميل والطباعة محظوران لحساب القراءة فقط.",
        )
    doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستند غير موجود.")
    if doc.case_id:
        case = db.execute(select(Case).where(Case.id == doc.case_id)).scalar_one_or_none()
        if case and case.lead_lawyer_id != user.id and not check_case_access(db, user, doc.case_id, "view"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ليس لديك صلاحية الاطلاع على ملفات هذه القضية.")
    p = resolve_vault_file(doc.immutable_vault_path)
    if not p.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="الملف الأصلي غير موجود في الخزينة.")
    if doc.sha256_hash:
        actual_hash = compute_file_sha256(p)
        if actual_hash != doc.sha256_hash:
            record_audit_event(
                db,
                actor_user_id=user.id,
                actor_username=user.username,
                action_type="TAMPER_DETECTED",
                target_entity="document",
                target_id=doc.id,
                details={
                    "filename": doc.original_filename,
                    "expected_sha256": doc.sha256_hash,
                    "actual_sha256": actual_hash,
                },
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="تحذير أمني: تم رصد تلاعب أو تلف في الملف الأصلي داخل الخزنة (بصمة SHA-256 غير مطابقة). تم حظر فتح الملف وتسجيل الحادثة.",
            )
    if user.role.code == "read_only" and (
        (doc.mime_type or "").lower() == "application/pdf" or p.suffix.lower() == ".pdf"
    ):
        wm_bytes = watermark_pdf_bytes(p.read_bytes(), user.username)
        return Response(
            content=wm_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": "inline",
                "Cache-Control": "no-store, no-cache, must-revalidate",
                "X-SmartLawyer-Watermarked": "server-side",
            },
        )
    return FileResponse(
        path=str(p),
        media_type=doc.mime_type,
        filename=doc.original_filename,
        content_disposition_type="attachment" if download else "inline",
    )


@router.get("")
def search_documents(
    q: str | None = Query(default=None),
    case_id: str | None = None,
    client_id: str | None = None,
    doc_category: str | None = None,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    perms = get_user_permission_codes(user)
    stmt = select(Document).order_by(Document.uploaded_at.desc())
    if "cases:access_all" not in perms:
        acl_ids = set(
            db.execute(
                select(UserCaseAccess.case_id).where(
                    UserCaseAccess.user_id == user.id,
                    UserCaseAccess.can_view.is_(True),
                )
            ).scalars().all()
        )
        lead_ids = set(
            db.execute(select(Case.id).where(Case.lead_lawyer_id == user.id)).scalars().all()
        )
        allowed_case_ids = acl_ids | lead_ids
        if allowed_case_ids:
            stmt = stmt.where(or_(Document.case_id.is_(None), Document.case_id.in_(allowed_case_ids)))
        else:
            stmt = stmt.where(Document.case_id.is_(None))
    if case_id:
        stmt = stmt.where(Document.case_id == case_id)
    if client_id:
        stmt = stmt.where(Document.client_id == client_id)
    if doc_category:
        stmt = stmt.where(Document.doc_category == doc_category)
    if q:
        like_q = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Document.original_filename.ilike(like_q),
                Document.keywords.ilike(like_q),
                Document.ocr_text.ilike(like_q),
                Document.notes.ilike(like_q),
            )
        )
    return [_serialize_doc(d) for d in db.execute(stmt).scalars().all()]
