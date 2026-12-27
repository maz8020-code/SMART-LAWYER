from datetime import date
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from backend.core.database import get_db
from backend.document_processing.vault import compute_file_sha256, resolve_vault_file, store_immutable_original
from backend.models.core import User, UserSession
from backend.models.legal_ai import LegalArticle, LegalLibraryDocument
from backend.ocr_engine.pipeline import OCR_WARNING_AR, run_local_ocr_or_extract
from backend.security.rbac import get_current_user
from backend.services.audit_service import record_audit_event

router = APIRouter(prefix="/legal-library", tags=["Yemeni Legal Library & Search"])


YEMENI_LAW_PRESETS: list[dict] = [
    {
        "code": "PENAL_CODE",
        "title_ar": "قانون الجرائم والعقوبات اليمني",
        "legislation_type": "REPUBLICAN_DECREE",
        "default_law_number": "12",
        "default_issue_year": 1994,
    },
    {
        "code": "CRIMINAL_PROCEDURE",
        "title_ar": "قانون الإجراءات الجزائية اليمني",
        "legislation_type": "REPUBLICAN_DECREE",
        "default_law_number": "13",
        "default_issue_year": 1994,
    },
    {
        "code": "CIVIL_CODE",
        "title_ar": "القانون المدني اليمني",
        "legislation_type": "LAW",
        "default_law_number": "14",
        "default_issue_year": 2002,
    },
    {
        "code": "CIVIL_PROCEDURE",
        "title_ar": "قانون المرافعات والتنفيذ المدني",
        "legislation_type": "LAW",
        "default_law_number": "40",
        "default_issue_year": 2002,
    },
    {
        "code": "LABOR_CODE",
        "title_ar": "قانون العمل اليمني",
        "legislation_type": "LAW",
        "default_law_number": "5",
        "default_issue_year": 1995,
    },
    {
        "code": "PERSONAL_STATUS",
        "title_ar": "قانون الأحوال الشخصية اليمني",
        "legislation_type": "REPUBLICAN_DECREE",
        "default_law_number": "20",
        "default_issue_year": 1992,
    },
    {
        "code": "EVIDENCE_LAW",
        "title_ar": "قانون الإثبات اليمني",
        "legislation_type": "REPUBLICAN_DECREE",
        "default_law_number": "21",
        "default_issue_year": 1992,
    },
    {
        "code": "COMMERCIAL_CODE",
        "title_ar": "القانون التجاري اليمني",
        "legislation_type": "REPUBLICAN_DECREE",
        "default_law_number": "32",
        "default_issue_year": 1991,
    },
    {
        "code": "ARBITRATION_LAW",
        "title_ar": "قانون التحكيم اليمني",
        "legislation_type": "REPUBLICAN_DECREE",
        "default_law_number": "22",
        "default_issue_year": 1992,
    },
    {
        "code": "CONSTITUTION",
        "title_ar": "دستور الجمهورية اليمنية",
        "legislation_type": "LAW",
        "default_law_number": None,
        "default_issue_year": 1991,
    },
    {
        "code": "ADMINISTRATIVE",
        "title_ar": "القوانين الإدارية والخدمة المدنية",
        "legislation_type": "LAW",
        "default_law_number": None,
        "default_issue_year": None,
    },
    {
        "code": "JUDICIAL_PRINCIPLES",
        "title_ar": "مبادئ وأحكام المحكمة العليا",
        "legislation_type": "JUDICIAL_PRINCIPLE",
        "default_law_number": None,
        "default_issue_year": None,
    },
    {
        "code": "CUSTOM",
        "title_ar": "تشريع / قانون آخر (مخصص)",
        "legislation_type": "LAW",
        "default_law_number": None,
        "default_issue_year": None,
    },
]

_PRESET_MAP = {p["code"]: p for p in YEMENI_LAW_PRESETS}


class LegalArticleCreate(BaseModel):
    jurisdiction_code: str = Field(default="YE", min_length=2, max_length=8)
    legislation_name: str = Field(min_length=2, max_length=255)
    legislation_type: Literal[
        "LAW", "REPUBLICAN_DECREE", "EXECUTIVE_REGULATION",
        "MINISTERIAL_DECISION", "JUDICIAL_PRINCIPLE", "VERIFIED_RULING", "PROCEDURAL_TEXT"
    ] = "LAW"
    law_number: str | None = None
    issue_year: int | None = None
    publication_date: date | None = None
    effective_date: date | None = None
    official_source: str | None = None
    article_number: str = Field(min_length=1, max_length=32)
    article_text: str = Field(min_length=5)
    consolidated_text: str | None = None
    amendments_note: str | None = None
    legal_status: Literal["IN_FORCE", "AMENDED", "REPEALED", "UNVERIFIED"] = "UNVERIFIED"
    case_type_tags: str | None = None


def _serialize_article(a: LegalArticle) -> dict:
    needs_verification = a.legal_status == "UNVERIFIED" or not a.official_source
    return {
        "id": a.id,
        "jurisdiction_code": a.jurisdiction_code,
        "legislation_name": a.legislation_name,
        "legislation_type": a.legislation_type,
        "law_number": a.law_number,
        "issue_year": a.issue_year,
        "publication_date": a.publication_date,
        "effective_date": a.effective_date,
        "official_source": a.official_source,
        "article_number": a.article_number,
        "article_text": a.article_text,
        "amendments_note": a.amendments_note,
        "legal_status": a.legal_status,
        "needs_verification": needs_verification,
        "verification_alert": "تنبيه: النص يحتاج إلى تحقق من المصدر الرسمي قبل الاستناد إليه كنص نافذ." if needs_verification else None,
    }


def _serialize_library_doc(d: LegalLibraryDocument) -> dict:
    needs_verification = d.legal_status == "UNVERIFIED" or not d.official_source
    preset = _PRESET_MAP.get(d.law_category)
    return {
        "id": d.id,
        "jurisdiction_code": d.jurisdiction_code,
        "law_category": d.law_category,
        "law_category_label": preset["title_ar"] if preset else d.law_category,
        "legislation_name": d.legislation_name,
        "law_number": d.law_number,
        "issue_year": d.issue_year,
        "official_source": d.official_source,
        "legal_status": d.legal_status,
        "needs_verification": needs_verification,
        "original_filename": d.original_filename,
        "mime_type": d.mime_type,
        "file_extension": d.file_extension,
        "file_size_bytes": d.file_size_bytes,
        "sha256_hash": d.sha256_hash,
        "ocr_status": d.ocr_status,
        "ocr_confidence_score": d.ocr_confidence_score,
        "requires_manual_review": d.requires_manual_review,
        "ocr_warning": OCR_WARNING_AR,
        "has_extracted_text": bool(d.extracted_text and d.extracted_text.strip()),
        "extracted_preview": (d.extracted_text[:240] + "...") if d.extracted_text and len(d.extracted_text) > 240 else d.extracted_text,
        "notes": d.notes,
        "uploaded_at": d.uploaded_at,
    }


@router.get("/presets")
def list_law_presets(
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    _user, _ = current
    return YEMENI_LAW_PRESETS


@router.post("/articles", status_code=status.HTTP_201_CREATED)
def add_legal_article(
    payload: LegalArticleCreate,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="غير مصرح بإضافة نصوص للمكتبة القانونية.")

    # Rule Section 15: Never mark a law IN_FORCE without an official source!
    effective_status = payload.legal_status
    if effective_status == "IN_FORCE" and not (payload.official_source and payload.official_source.strip()):
        effective_status = "UNVERIFIED"

    art = LegalArticle(
        jurisdiction_code=payload.jurisdiction_code.upper(),
        legislation_name=payload.legislation_name.strip(),
        legislation_type=payload.legislation_type,
        law_number=payload.law_number,
        issue_year=payload.issue_year,
        publication_date=payload.publication_date,
        effective_date=payload.effective_date,
        official_source=payload.official_source,
        article_number=payload.article_number.strip(),
        article_text=payload.article_text.strip(),
        consolidated_text=payload.consolidated_text,
        amendments_note=payload.amendments_note,
        legal_status=effective_status,
        case_type_tags=payload.case_type_tags,
        created_by_id=user.id,
    )
    db.add(art)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="LEGAL_ARTICLE_ADDED",
        target_entity="legal_article",
        target_id=art.id,
        details={"jurisdiction": art.jurisdiction_code, "article": art.article_number, "status": art.legal_status},
    )
    db.commit()
    db.refresh(art)
    return _serialize_article(art)


@router.get("/search")
def search_legal_library(
    q: str | None = Query(default=None),
    jurisdiction_code: str = "YE",
    article_number: str | None = None,
    legislation_name: str | None = None,
    case_type: str | None = None,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _user, _ = current
    stmt = select(LegalArticle).where(LegalArticle.jurisdiction_code == jurisdiction_code.upper())
    if article_number:
        stmt = stmt.where(LegalArticle.article_number == article_number.strip())
    if legislation_name:
        stmt = stmt.where(LegalArticle.legislation_name.ilike(f"%{legislation_name.strip()}%"))
    if case_type:
        stmt = stmt.where(LegalArticle.case_type_tags.ilike(f"%{case_type.strip()}%"))
    if q:
        like_q = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                LegalArticle.article_text.ilike(like_q),
                LegalArticle.legislation_name.ilike(like_q),
                LegalArticle.article_number.ilike(like_q),
            )
        )
    rows = db.execute(stmt.order_by(LegalArticle.legislation_name.asc(), LegalArticle.article_number.asc())).scalars().all()
    return [_serialize_article(r) for r in rows]


@router.post("/documents/upload", status_code=status.HTTP_201_CREATED)
async def upload_legal_library_documents(
    files: list[UploadFile] = File(...),
    law_category: str = Form("CUSTOM"),
    legislation_name: str = Form(""),
    law_number: str | None = Form(None),
    issue_year: int | None = Form(None),
    official_source: str | None = Form(None),
    legal_status: str = Form("UNVERIFIED"),
    notes: str | None = Form(None),
    jurisdiction_code: str = Form("YE"),
    auto_extract_text: bool = Form(True),
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="غير مصرح برفع ملفات إلى المكتبة القانونية.")
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="يرجى اختيار ملف واحد على الأقل.")

    preset = _PRESET_MAP.get(law_category, _PRESET_MAP["CUSTOM"])
    resolved_name = legislation_name.strip() or preset["title_ar"]
    resolved_law_number = (law_number.strip() if law_number else None) or preset["default_law_number"]
    resolved_year = issue_year if issue_year is not None else preset["default_issue_year"]

    # Rule Section 15: Never mark a law IN_FORCE without an official source!
    effective_status = legal_status if legal_status in ("IN_FORCE", "AMENDED", "REPEALED", "UNVERIFIED") else "UNVERIFIED"
    if effective_status == "IN_FORCE" and not (official_source and official_source.strip()):
        effective_status = "UNVERIFIED"

    created_docs: list[LegalLibraryDocument] = []
    for upload in files:
        raw = await upload.read()
        try:
            vault_path, sha256_hex, ext, mime_type = store_immutable_original(upload.filename or "law_file.pdf", raw)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"الملف '{upload.filename}': {exc}",
            )

        extracted_text = None
        ocr_status = "PENDING"
        ocr_conf = None
        requires_review = True
        if auto_extract_text and ext in (".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"):
            res = run_local_ocr_or_extract(vault_path, ext)
            ocr_status = res.get("status", "PENDING")
            extracted_text = res.get("text") or None
            ocr_conf = res.get("confidence_score")
            requires_review = bool(res.get("requires_manual_review", True))

        doc = LegalLibraryDocument(
            jurisdiction_code=jurisdiction_code.upper(),
            law_category=law_category if law_category in _PRESET_MAP else "CUSTOM",
            legislation_name=resolved_name,
            law_number=resolved_law_number,
            issue_year=resolved_year,
            official_source=official_source.strip() if official_source and official_source.strip() else None,
            legal_status=effective_status,
            original_filename=upload.filename or f"law{ext}",
            immutable_vault_path=vault_path,
            mime_type=mime_type,
            file_extension=ext,
            file_size_bytes=len(raw),
            sha256_hash=sha256_hex,
            extracted_text=extracted_text,
            ocr_status=ocr_status,
            ocr_confidence_score=ocr_conf,
            requires_manual_review=requires_review,
            notes=notes.strip() if notes and notes.strip() else None,
            uploaded_by_id=user.id,
        )
        db.add(doc)
        created_docs.append(doc)

    db.flush()
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="LEGAL_LIBRARY_FILES_UPLOADED",
        target_entity="legal_library_document",
        target_id=created_docs[0].id,
        details={
            "count": len(created_docs),
            "law_category": law_category,
            "legislation_name": resolved_name,
            "status": effective_status,
            "filenames": [d.original_filename for d in created_docs],
        },
    )
    db.commit()
    for d in created_docs:
        db.refresh(d)
    return {
        "uploaded_count": len(created_docs),
        "legal_status": effective_status,
        "documents": [_serialize_library_doc(d) for d in created_docs],
    }


@router.get("/documents")
def list_legal_library_documents(
    q: str | None = Query(default=None),
    law_category: str | None = Query(default=None),
    jurisdiction_code: str = "YE",
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _user, _ = current
    stmt = select(LegalLibraryDocument).where(
        LegalLibraryDocument.jurisdiction_code == jurisdiction_code.upper()
    )
    if law_category and law_category != "ALL":
        stmt = stmt.where(LegalLibraryDocument.law_category == law_category)
    if q:
        like_q = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                LegalLibraryDocument.legislation_name.ilike(like_q),
                LegalLibraryDocument.original_filename.ilike(like_q),
                LegalLibraryDocument.notes.ilike(like_q),
                LegalLibraryDocument.extracted_text.ilike(like_q),
            )
        )
    rows = db.execute(stmt.order_by(LegalLibraryDocument.uploaded_at.desc())).scalars().all()
    return [_serialize_library_doc(r) for r in rows]


@router.get("/documents/{doc_id}/file")
def download_or_view_legal_library_document(
    doc_id: str,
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
    doc = db.execute(select(LegalLibraryDocument).where(LegalLibraryDocument.id == doc_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ملف القانون غير موجود.")
    file_path = resolve_vault_file(doc.immutable_vault_path)
    if not file_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="الملف الأصلي غير موجود في الخزينة.")
    if doc.sha256_hash:
        actual_hash = compute_file_sha256(file_path)
        if actual_hash != doc.sha256_hash:
            record_audit_event(
                db,
                actor_user_id=user.id,
                actor_username=user.username,
                action_type="TAMPER_DETECTED",
                target_entity="legal_library_document",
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
                detail="تحذير أمني: تم رصد تلاعب أو تلف في ملف القانون داخل الخزنة (بصمة SHA-256 غير مطابقة). تم حظر الفتح وتسجيل الحادثة.",
            )
    disposition = "attachment" if download else "inline"
    return FileResponse(
        path=str(file_path),
        media_type=doc.mime_type,
        filename=doc.original_filename,
        content_disposition_type=disposition,
    )


@router.delete("/documents/{doc_id}", status_code=status.HTTP_200_OK)
def delete_legal_library_document(
    doc_id: str,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code not in ("system_admin", "office_manager"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="الحذف متاح لمدير النظام أو مدير المكتب فقط.")
    doc = db.execute(select(LegalLibraryDocument).where(LegalLibraryDocument.id == doc_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ملف القانون غير موجود.")
    filename = doc.original_filename
    db.delete(doc)
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="LEGAL_LIBRARY_FILE_DELETED",
        target_entity="legal_library_document",
        target_id=doc_id,
        details={"filename": filename},
    )
    db.commit()
    return {"deleted": True, "id": doc_id}
