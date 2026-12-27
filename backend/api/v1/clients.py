import re
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from backend.core.database import get_db
from backend.models.core import User, UserSession
from backend.models.office import Client
from backend.schemas.office import ClientCreateRequest, ClientUpdateRequest
from backend.security.rbac import get_current_user, get_user_permission_codes
from backend.services.audit_service import record_audit_event

router = APIRouter(prefix="/clients", tags=["Clients"])


def _normalize_text(value: str) -> str:
    s = re.sub(r"\s+", " ", value.strip().lower())
    # Normalize common Arabic orthographic variants to catch accidental duplicates
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    return s


_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def _normalize_phone(value: str | None) -> str | None:
    if not value:
        return None
    s = value.translate(_ARABIC_DIGITS)
    digits = re.sub(r"\D+", "", s)
    if digits.startswith("00967"):
        digits = digits[5:]
    elif digits.startswith("967") and len(digits) >= 11:
        digits = digits[3:]
    return digits or None


def _serialize_client(c: Client) -> dict:
    return {
        "id": c.id,
        "full_name": c.full_name,
        "national_id_or_passport": c.national_id_or_passport,
        "phone": c.phone,
        "email": c.email,
        "address": c.address,
        "client_type": c.client_type,
        "legal_representative_name": c.legal_representative_name,
        "legal_representative_contact": c.legal_representative_contact,
        "notes": c.notes,
        "file_opened_date": c.file_opened_date,
        "relationship_status": c.relationship_status,
        "created_at": c.created_at,
    }


@router.get("")
def list_clients(
    q: str | None = Query(default=None),
    client_type: str | None = None,
    relationship_status: str | None = None,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code == "legal_researcher":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="الباحث القانوني غير مصرح له بالوصول المباشر لبيانات الموكلين.")

    stmt = select(Client).order_by(Client.created_at.desc())
    if client_type:
        stmt = stmt.where(Client.client_type == client_type)
    if relationship_status:
        stmt = stmt.where(Client.relationship_status == relationship_status)
    if q:
        norm_q = _normalize_text(q)
        like_q = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Client.normalized_name.contains(norm_q),
                Client.full_name.ilike(like_q),
                Client.national_id_or_passport.ilike(like_q),
                Client.phone.ilike(like_q),
            )
        )
    return [_serialize_client(c) for c in db.execute(stmt).scalars().all()]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_client(
    payload: ClientCreateRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code in ("read_only", "legal_researcher", "archivist"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ليس لديك صلاحية إضافة موكل جديد.")

    norm_name = _normalize_text(payload.full_name)
    nat_id = payload.national_id_or_passport.strip() if payload.national_id_or_passport else None
    phone = payload.phone.strip() if payload.phone else None

    # Prevent accidental duplicate by National ID / Passport
    if nat_id:
        dup_id = db.execute(select(Client).where(Client.national_id_or_passport == nat_id)).scalar_one_or_none()
        if dup_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"يوجد موكل مسجل مسبقاً بنفس رقم الهوية أو الجواز ({dup_id.full_name}).",
            )

    # Prevent accidental duplicate by normalized name + normalized phone (or exact normalized phone)
    norm_phone = _normalize_phone(phone)
    if norm_phone:
        candidates = db.execute(select(Client).where(Client.phone.is_not(None))).scalars().all()
        for cand in candidates:
            if _normalize_phone(cand.phone) == norm_phone:
                if cand.normalized_name == norm_name or len(norm_phone) >= 8:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"يوجد سجل مطابق للموكل بنفس رقم الهاتف ({cand.full_name}).",
                    )

    client = Client(
        full_name=payload.full_name.strip(),
        normalized_name=norm_name,
        national_id_or_passport=nat_id,
        phone=phone,
        email=payload.email,
        address=payload.address,
        client_type=payload.client_type,
        legal_representative_name=payload.legal_representative_name,
        legal_representative_contact=payload.legal_representative_contact,
        notes=payload.notes,
        file_opened_date=payload.file_opened_date or None,
        relationship_status=payload.relationship_status,
        created_by_id=user.id,
    )
    if client.file_opened_date is None:
        from datetime import date
        client.file_opened_date = date.today()

    db.add(client)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="CLIENT_CREATED",
        target_entity="client",
        target_id=client.id,
        details={"full_name": client.full_name, "client_type": client.client_type},
    )
    db.commit()
    db.refresh(client)
    return _serialize_client(client)


@router.patch("/{client_id}")
def update_client(
    client_id: str,
    payload: ClientUpdateRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if user.role.code in ("read_only", "legal_researcher", "archivist"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ليس لديك صلاحية تعديل بيانات الموكل.")

    c = db.execute(select(Client).where(Client.id == client_id)).scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ملف الموكل غير موجود.")

    data = payload.model_dump(exclude_unset=True)
    if "full_name" in data and data["full_name"]:
        c.full_name = data["full_name"].strip()
        c.normalized_name = _normalize_text(c.full_name)
    for field in ("phone", "email", "address", "legal_representative_name", "legal_representative_contact", "notes", "relationship_status"):
        if field in data:
            setattr(c, field, data[field])

    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="CLIENT_UPDATED",
        target_entity="client",
        target_id=c.id,
        details=data,
    )
    db.commit()
    db.refresh(c)
    return _serialize_client(c)
