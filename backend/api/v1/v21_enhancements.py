"""SMART LAWYER v2.1.0 API router covering all 3 enhancement tracks:
1. Background Notification Engine, Windows Alerts & Escalation.
2. Financial Vouchers PDF, Fee Installments & Partner Period Reports.
3. Soft-Delete Recycle Bin & Form Auto-Drafts.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.models.core import User, UserSession
from backend.models.office import Case, CourtSession
from backend.security.rbac import get_current_user
from backend.services.audit_service import record_audit_event
from backend.services.finance_v21_service import (
    build_partner_period_report,
    build_voucher_pdf_bytes,
    create_fee_installment,
    list_fee_installments,
    mark_installment_paid,
)
from backend.services.v21_ops_service import (
    acknowledge_notification,
    delete_form_draft,
    evaluate_escalations,
    get_form_draft,
    get_notification_settings,
    list_notification_states,
    list_recycle_bin,
    list_user_drafts,
    purge_recycle_bin_item,
    restore_from_recycle_bin,
    save_form_draft,
    send_to_recycle_bin,
    sync_notification_item,
    update_notification_settings,
)

router = APIRouter(prefix="/v21", tags=["SMART LAWYER 2.1 Enhancements"])
try:
    ADEN_TZ = ZoneInfo("Asia/Aden")
except Exception:
    ADEN_TZ = timezone(timedelta(hours=3))


def _aden_today() -> date:
    return datetime.now(ADEN_TZ).date()


def _is_manager(user: User) -> bool:
    return user.role.code in ("system_admin", "office_manager")


def _can_finance(user: User) -> bool:
    return user.role.code in ("system_admin", "office_manager", "accountant")


# ---------- Pydantic Models ----------

class NotificationSettingsRequest(BaseModel):
    windows_before_minutes: list[int] | None = None
    escalation_timeout_minutes: int | None = Field(default=None, ge=5, le=10080)
    sound_enabled: bool | None = None
    lockscreen_privacy: bool | None = None
    notify_office_manager: bool | None = None
    notify_substitute_lawyer: bool | None = None


class NotificationAckRequest(BaseModel):
    alert_key: str = Field(min_length=2, max_length=200)
    ack_note: str | None = None
    state: Literal["DELIVERED", "READ", "ACKNOWLEDGED", "FAILED"] = "ACKNOWLEDGED"


class InstallmentCreateRequest(BaseModel):
    case_id: str | None = None
    client_name: str = Field(min_length=2, max_length=160)
    title: str = Field(min_length=2, max_length=200)
    amount: str = Field(min_length=1, max_length=32)
    currency: Literal["YER", "SAR", "USD", "AED"] = "YER"
    due_date: date
    notes: str = ""


class InstallmentPayRequest(BaseModel):
    paid_date: date = Field(default_factory=_aden_today)


class RecycleBinCreateRequest(BaseModel):
    entity_type: Literal["CASE", "CLIENT", "SESSION", "TASK", "DOCUMENT", "FINANCE_ENTRY", "NOTE"]
    original_id: str | None = None
    title_ar: str = Field(min_length=2, max_length=240)
    snapshot: dict[str, Any] = Field(default_factory=dict)
    reason: str | None = None


class DraftSaveRequest(BaseModel):
    payload: dict[str, Any] = Field(default_factory=dict)


# ---------- Track 1: Notifications, Privacy-Safe Alerts & Escalation ----------

@router.get("/notifications/settings")
def api_get_notification_settings(current: tuple[User, UserSession] = Depends(get_current_user)):
    return get_notification_settings()


@router.put("/notifications/settings")
def api_update_notification_settings(
    payload: NotificationSettingsRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    user, _ = current
    if not _is_manager(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="تعديل إعدادات التنبيهات متاح للمدير فقط.")
    return update_notification_settings(payload.model_dump(exclude_none=True), user.username)


@router.get("/notifications/due")
def api_get_due_notifications(
    include_private: bool = Query(default=False),
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    today = _aden_today()
    settings = get_notification_settings()
    privacy_on = bool(settings.get("lockscreen_privacy", True)) and not include_private

    due_items: list[dict[str, Any]] = []
    windows = [
        (7, "قبل 7 أيام", "مراجعة الملف وتجهيز المستندات"),
        (3, "قبل 72 ساعة", "مراجعة المذكرات والدفوع"),
        (2, "قبل 48 ساعة", "تأكيد المحامي المكلف"),
        (1, "قبل 24 ساعة", "تأكيد الاستعداد للجلسة"),
        (0, "اليوم", "إشعار الحضور للجلسة"),
    ]
    for days_ahead, label, action_ar in windows:
        target_d = today + timedelta(days=days_ahead)
        rows = db.execute(
            select(CourtSession, Case)
            .join(Case, CourtSession.case_id == Case.id)
            .where(CourtSession.session_date == target_d)
        ).all()
        for s, c in rows:
            akey = f"sess:{s.id}:{days_ahead}d"
            pub_title = f"تذكير جلسة محكمة ({label})" if privacy_on else f"{label}: قضية {c.case_number} — {c.title}"
            state_row = sync_notification_item(
                alert_key=akey,
                case_number=c.case_number,
                session_date=s.session_date.isoformat(),
                window_label=label,
                title_public=pub_title,
                details_private=f"{action_ar} | المحكمة: {s.court_name or c.court_name or 'غير محددة'}",
                assigned_username=user.username,
            )
            due_items.append({
                "alert_key": akey,
                "window_label": label,
                "title": pub_title if privacy_on else f"{label}: {c.case_number} — {c.title}",
                "action_ar": "افتح البرنامج لعرض التفاصيل المحمية." if privacy_on else action_ar,
                "session_date": s.session_date.isoformat(),
                "state": state_row["state"],
                "ack_by": state_row.get("ack_by"),
                "privacy_masked": privacy_on,
                "sound_enabled": bool(settings.get("sound_enabled", True)),
            })

    return {
        "today_aden": today.isoformat(),
        "sound_enabled": bool(settings.get("sound_enabled", True)),
        "lockscreen_privacy": privacy_on,
        "total_due": len(due_items),
        "alerts": due_items,
        "history": list_notification_states(50),
    }


@router.post("/notifications/ack")
def api_ack_notification(
    payload: NotificationAckRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="حساب القراءة فقط لا يمكنه تعديل حالة التنبيهات.")
    try:
        res = acknowledge_notification(payload.alert_key, user.username, payload.ack_note, payload.state)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="NOTIFICATION_ACK",
        target_entity="notification",
        target_id=payload.alert_key,
        details={"state": payload.state},
    )
    return res


@router.post("/notifications/escalate")
def api_run_escalations(
    threshold_minutes: int | None = Query(default=None, ge=1, le=10080),
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="غير مصرح بتشغيل التصعيد.")
    return evaluate_escalations(threshold_minutes)


# ---------- Track 2: Financial Vouchers PDF, Installments & Partner Report ----------

@router.get("/finance/vouchers/{entry_id}/pdf")
def api_download_voucher_pdf(
    entry_id: str,
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    user, _ = current
    if not _can_finance(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="طباعة السندات المالية مخصّصة للمدير أو المحاسب فقط.")
    try:
        pdf_bytes, filename = build_voucher_pdf_bytes(entry_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/finance/installments")
def api_list_installments(
    case_id: str | None = Query(default=None),
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    user, _ = current
    if not _can_finance(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="جدول الدفعات مخصّص للمدير أو المحاسب فقط.")
    return list_fee_installments(case_id=case_id)


@router.post("/finance/installments", status_code=status.HTTP_201_CREATED)
def api_create_installment(
    payload: InstallmentCreateRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    user, _ = current
    if not _can_finance(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="إضافة دفعات الأتعاب مخصّصة للمدير أو المحاسب فقط.")
    try:
        return create_fee_installment(
            case_id=payload.case_id,
            client_name=payload.client_name,
            title=payload.title,
            amount=payload.amount,
            currency=payload.currency,
            due_date=payload.due_date,
            notes=payload.notes,
            created_by=user.username,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/finance/installments/{inst_id}/pay")
def api_pay_installment(
    inst_id: str,
    payload: InstallmentPayRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if not _can_finance(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="تحصيل الدفعات مخصّص للمدير أو المحاسب فقط.")
    try:
        res = mark_installment_paid(inst_id, payload.paid_date, user.username)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="FINANCE_INSTALLMENT_PAID",
        target_entity="fee_installment",
        target_id=inst_id,
        details={"receipt_entry_id": res["receipt_entry_id"]},
    )
    return res


@router.get("/finance/partner-report")
def api_partner_period_report(
    currency: Literal["YER", "SAR", "USD", "AED"] = Query(default="YER"),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    user, _ = current
    if not _can_finance(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="تقرير أرباح الشركاء مخصّص للمدير أو المحاسب فقط.")
    try:
        return build_partner_period_report(currency=currency, from_date=from_date, to_date=to_date)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


# ---------- Track 3: Recycle Bin & Auto-Drafts ----------

@router.get("/recycle-bin")
def api_list_recycle_bin(
    status_filter: str | None = Query(default=None),
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    user, _ = current
    if user.role.code == "read_only":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="سلة المحذوفات غير متاحة لحساب القراءة فقط.")
    return {"items": list_recycle_bin(status_filter)}


@router.post("/recycle-bin", status_code=status.HTTP_201_CREATED)
def api_send_to_recycle_bin(
    payload: RecycleBinCreateRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code in ("read_only", "archivist"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="غير مصرح بنقل السجلات إلى سلة المحذوفات.")
    try:
        item = send_to_recycle_bin(
            entity_type=payload.entity_type,
            original_id=payload.original_id,
            title_ar=payload.title_ar,
            snapshot=payload.snapshot,
            reason=payload.reason,
            deleted_by=user.username,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="RECYCLE_BIN_ARCHIVE",
        target_entity=payload.entity_type.lower(),
        target_id=item["id"],
        details={"title_ar": payload.title_ar},
    )
    return item


@router.post("/recycle-bin/{item_id}/restore")
def api_restore_recycle_bin_item(
    item_id: str,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code not in ("system_admin", "office_manager", "senior_lawyer"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="استعادة السجلات متاحة للمدير أو المحامي الأول فقط.")
    try:
        res = restore_from_recycle_bin(item_id, user.username)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="RECYCLE_BIN_RESTORED",
        target_entity="recycle_bin",
        target_id=item_id,
        details={"title_ar": res["title_ar"]},
    )
    return res


@router.delete("/recycle-bin/{item_id}")
def api_purge_recycle_bin_item(
    item_id: str,
    confirm: bool = Query(default=False),
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    user, _ = current
    if not _is_manager(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="الحذف النهائي متاح لمدير النظام أو المكتب فقط.")
    if not confirm:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="يجب تأكيد الحذف النهائي (confirm=true).")
    try:
        return purge_recycle_bin_item(item_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/drafts")
def api_list_drafts(current: tuple[User, UserSession] = Depends(get_current_user)):
    user, _ = current
    return {"drafts": list_user_drafts(user.id)}


@router.get("/drafts/{form_key}")
def api_get_draft(form_key: str, current: tuple[User, UserSession] = Depends(get_current_user)):
    user, _ = current
    draft = get_form_draft(user.id, form_key)
    return draft or {"form_key": form_key, "payload": None, "updated_at": None}


@router.put("/drafts/{form_key}")
def api_save_draft(
    form_key: str,
    payload: DraftSaveRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    user, _ = current
    try:
        return save_form_draft(user.id, form_key, payload.payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete("/drafts/{form_key}")
def api_delete_draft(form_key: str, current: tuple[User, UserSession] = Depends(get_current_user)):
    user, _ = current
    deleted = delete_form_draft(user.id, form_key)
    return {"form_key": form_key, "deleted": deleted}
