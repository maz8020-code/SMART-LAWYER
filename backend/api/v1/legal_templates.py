"""Yemeni legal templates listing and branded Word (.docx) export endpoints."""

from __future__ import annotations

from urllib.parse import quote
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.core.database import get_db
from backend.models.core import User, UserSession
from backend.models.office import Case, Client
from backend.security.rbac import check_case_access, get_current_user
from backend.services.audit_service import record_audit_event
from backend.services.templates_docx_service import generate_yemeni_template_docx, list_yemeni_templates

router = APIRouter(prefix="/templates", tags=["Yemeni Legal Templates (.docx)"])


class TemplateExportRequest(BaseModel):
    template_key: str = Field(min_length=2, max_length=64)
    case_id: str | None = None
    client_id: str | None = None
    custom_title: str | None = Field(default=None, max_length=200)
    facts_text: str | None = Field(default=None, max_length=12000)
    requests_text: str | None = Field(default=None, max_length=6000)
    notes_text: str | None = Field(default=None, max_length=4000)


@router.get("")
def get_templates(
    _current: tuple[User, UserSession] = Depends(get_current_user),
):
    return list_yemeni_templates()


@router.post("/export-docx")
def export_template_docx(
    payload: TemplateExportRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="تصدير المذكرات والملفات محظور لحساب القراءة فقط.",
        )

    case_data = None
    client_data = None

    if payload.case_id:
        case = db.execute(
            select(Case).options(joinedload(Case.client)).where(Case.id == payload.case_id)
        ).scalar_one_or_none()
        if not case:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="القضية غير موجودة.")
        if case.lead_lawyer_id != user.id and not check_case_access(db, user, case.id, "view"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ليس لديك صلاحية الوصول إلى هذه القضية.")
        case_data = {
            "case_number": case.case_number,
            "court_case_number": case.court_case_number,
            "title": case.title,
            "court_name": case.court_name,
            "circuit_name": case.circuit_name,
            "judge_name": case.judge_name,
            "opponent_name": case.opponent_name,
            "next_session_date": case.next_session_date.isoformat() if case.next_session_date else None,
        }
        if case.client:
            client_data = {
                "full_name": case.client.full_name,
                "national_id_or_passport": case.client.national_id_or_passport,
                "phone": case.client.phone,
                "address": case.client.address,
            }

    if client_data is None and payload.client_id:
        client = db.execute(select(Client).where(Client.id == payload.client_id)).scalar_one_or_none()
        if client:
            client_data = {
                "full_name": client.full_name,
                "national_id_or_passport": client.national_id_or_passport,
                "phone": client.phone,
                "address": client.address,
            }

    try:
        docx_bytes, filename = generate_yemeni_template_docx(
            template_key=payload.template_key,
            case_data=case_data,
            client_data=client_data,
            custom_title=payload.custom_title,
            facts_text=payload.facts_text,
            requests_text=payload.requests_text,
            notes_text=payload.notes_text,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="TEMPLATE_DOCX_EXPORTED",
        target_entity="template",
        target_id=payload.case_id or payload.client_id or payload.template_key,
        details={"template_key": payload.template_key, "filename": filename},
    )
    db.commit()

    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
        },
    )
