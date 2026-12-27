from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from backend.core.config import get_settings
from backend.core.database import get_db
from backend.models.core import (
    Permission,
    Role,
    RolePermission,
    User,
    UserCaseAccess,
    UserSession,
)
from backend.security.crypto import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)

SYSTEM_PERMISSIONS: list[tuple[str, str]] = [
    ("users:manage", "إنشاء وتعديل وإيقاف المستخدمين وإعادة تعيين كلمات المرور"),
    ("users:read", "عرض قائمة المستخدمين"),
    ("branches:manage", "إدارة فروع المكتب"),
    ("roles:read", "عرض الأدوار والصلاحيات"),
    ("cases:access_all", "الوصول إلى جميع قضايا المكتب أو الفرع"),
    ("cases:read_assigned", "قراءة القضايا المصرح بها فقط"),
    ("cases:write", "إنشاء وتعديل القضايا المصرح بها"),
    ("documents:add", "رفع وأرشفة مستندات جديدة"),
    ("documents:edit_derivative", "إنشاء وتعديل النسخ المشتقة دون تغيير الأصل"),
    ("documents:delete", "حذف المستندات بصلاحية معتمدة"),
    ("ai:use", "استخدام أدوات التحليل القانوني الذكي"),
    ("ai:configure", "تهيئة بوابة الذكاء الاصطناعي ومفاتيح المزودين"),
    ("evidence:manage", "إدارة الأدلة وسلسلة الحيازة"),
    ("audit:read", "الاطلاع على سجل التدقيق والتحقق من سلامته"),
    ("backup:manage", "إنشاء واستعادة النسخ الاحتياطية المحلية المشفرة"),
    ("dashboard:view", "عرض لوحة التحكم والتقارير غير المالية"),
]

SYSTEM_ROLES: list[dict] = [
    {
        "code": "system_admin",
        "name_ar": "مدير النظام",
        "name_en": "System Administrator",
        "description": "إدارة المستخدمين والصلاحيات والأمان وسجل التدقيق والنسخ الاحتياطي وتهيئة النظام",
        "permissions": [
            "users:manage", "users:read", "branches:manage", "roles:read",
            "documents:add", "documents:edit_derivative", "documents:delete",
            "ai:configure", "audit:read", "backup:manage", "dashboard:view",
        ],
    },
    {
        "code": "office_manager",
        "name_ar": "مدير المكتب",
        "name_en": "Office Manager",
        "description": "الإشراف الكامل على القضايا والموكلين وتوزيع العمل ومراجعة سجل التدقيق",
        "permissions": [
            "users:manage", "users:read", "branches:manage", "roles:read",
            "cases:access_all", "cases:read_assigned", "cases:write",
            "documents:add", "documents:edit_derivative", "documents:delete",
            "ai:use", "evidence:manage", "audit:read", "dashboard:view",
        ],
    },
    {
        "code": "lawyer",
        "name_ar": "المحامي",
        "name_en": "Lawyer",
        "description": "إدارة القضايا المسندة إليه والتحليل القانوني وإعداد واعتماد المذكرات",
        "permissions": [
            "roles:read", "cases:read_assigned", "cases:write",
            "documents:add", "documents:edit_derivative",
            "ai:use", "evidence:manage", "dashboard:view",
        ],
    },
    {
        "code": "associate_lawyer",
        "name_ar": "المحامي المساعد",
        "name_en": "Associate Lawyer",
        "description": "العمل على القضايا المسندة إليه وإعداد مسودات تخضع لمراجعة المحامي",
        "permissions": [
            "roles:read", "cases:read_assigned",
            "documents:add", "ai:use", "dashboard:view",
        ],
    },
    {
        "code": "legal_researcher",
        "name_ar": "الباحث القانوني",
        "name_en": "Legal Researcher",
        "description": "البحث في المكتبة القانونية وإعداد أبحاث ومقارنات للقضايا المصرح بها",
        "permissions": [
            "roles:read", "cases:read_assigned", "ai:use", "dashboard:view",
        ],
    },
    {
        "code": "admin_staff",
        "name_ar": "الموظف الإداري",
        "name_en": "Administrative Staff",
        "description": "تنظيم المواعيد والجلسات وبيانات الموكلين والوكالات الإدارية",
        "permissions": [
            "roles:read", "cases:read_assigned", "documents:add", "dashboard:view",
        ],
    },
    {
        "code": "archivist",
        "name_ar": "موظف الأرشيف",
        "name_en": "Archivist",
        "description": "المسح الضوئي والفهرسة وتشغيل OCR وتسليم المستندات للأرشيف",
        "permissions": [
            "roles:read", "cases:read_assigned", "documents:add", "dashboard:view",
        ],
    },
    {
        "code": "read_only",
        "name_ar": "مستخدم للقراءة فقط",
        "name_en": "Read-Only User",
        "description": "الاطلاع المحدود على القضايا المصرح بها فقط دون تعديل أو حذف",
        "permissions": [
            "cases:read_assigned", "dashboard:view",
        ],
    },
]


def seed_roles_and_permissions(db: Session) -> None:
    """Idempotently seed the 8 approved roles and granular permissions."""
    perm_map: dict[str, Permission] = {}
    for code, desc in SYSTEM_PERMISSIONS:
        perm = db.execute(select(Permission).where(Permission.code == code)).scalar_one_or_none()
        if not perm:
            perm = Permission(code=code, description_ar=desc)
            db.add(perm)
            db.flush()
        perm_map[code] = perm

    for role_def in SYSTEM_ROLES:
        role = db.execute(select(Role).where(Role.code == role_def["code"])).scalar_one_or_none()
        if not role:
            role = Role(
                code=role_def["code"],
                name_ar=role_def["name_ar"],
                name_en=role_def["name_en"],
                description=role_def["description"],
            )
            db.add(role)
            db.flush()

        existing_perm_ids = {
            rp.permission_id
            for rp in db.execute(
                select(RolePermission).where(RolePermission.role_id == role.id)
            ).scalars().all()
        }
        for pcode in role_def["permissions"]:
            p = perm_map[pcode]
            if p.id not in existing_perm_ids:
                db.add(RolePermission(role_id=role.id, permission_id=p.id))

    db.commit()


def get_user_permission_codes(user: User) -> set[str]:
    return {rp.permission.code for rp in user.role.permissions}


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> tuple[User, UserSession]:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="مطلوب تسجيل الدخول للوصول إلى هذا المورد.",
        )

    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="انتهت صلاحية الجلسة؛ يرجى إعادة تسجيل الدخول.",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="رمز المصادقة غير صالح.",
        )

    user_id = payload.get("sub")
    jti = payload.get("jti")
    session_row = db.execute(
        select(UserSession).where(UserSession.token_jti == jti, UserSession.user_id == user_id)
    ).scalar_one_or_none()

    now = datetime.now(timezone.utc)
    if not session_row or session_row.is_revoked:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="تم إنهاء الجلسة أو إلغاؤها.",
        )

    settings = get_settings()
    last_act = session_row.last_activity_at
    if last_act.tzinfo is None:
        last_act = last_act.replace(tzinfo=timezone.utc)
    if now - last_act > timedelta(minutes=settings.idle_lock_minutes):
        session_row.is_revoked = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="تم قفل الجلسة تلقائياً بسبب الخمول.",
        )

    user = db.execute(
        select(User)
        .options(joinedload(User.role).joinedload(Role.permissions).joinedload(RolePermission.permission))
        .where(User.id == user_id)
    ).unique().scalar_one_or_none()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="الحساب موقوف أو غير موجود.",
        )

    session_row.last_activity_at = now
    db.commit()
    return user, session_row


def require_permission(perm_code: str):
    def _checker(current: tuple[User, UserSession] = Depends(get_current_user)) -> User:
        user, _ = current
        perms = get_user_permission_codes(user)
        if perm_code not in perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"ليس لديك صلاحية تنفيذ هذا الإجراء ({perm_code}).",
            )
        return user

    return _checker


def check_case_access(db: Session, user: User, case_id: str, action: str = "view") -> bool:
    """Enforce Least Privilege Case-Level ACL."""
    perms = get_user_permission_codes(user)
    if "cases:access_all" in perms:
        return True

    acl = db.execute(
        select(UserCaseAccess).where(
            UserCaseAccess.user_id == user.id,
            UserCaseAccess.case_id == case_id,
        )
    ).scalar_one_or_none()
    if not acl:
        return False

    action_map = {
        "view": acl.can_view,
        "edit": acl.can_edit,
        "add_document": acl.can_add_documents,
        "edit_document": acl.can_edit_documents,
        "delete_document": acl.can_delete_documents,
    }
    return bool(action_map.get(action, False))


def get_allowed_case_ids(db: Session, user: User) -> set[str] | None:
    """Return None if user has unrestricted access to all cases, else the set of permitted case_ids."""
    perms = get_user_permission_codes(user)
    if "cases:access_all" in perms:
        return None
    from backend.models.office import Case  # noqa: PLC0415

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
    return acl_ids | lead_ids


def assert_case_access(db: Session, user: User, case_id: str, action: str = "view") -> None:
    """Enforce Case-Level ACL across all case-linked endpoints to prevent IDOR."""
    from backend.models.office import Case  # noqa: PLC0415

    if action != "view" and user.role.code == "read_only":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="حساب القراءة فقط غير مصرح له بإجراء أي تعديل أو إضافة.",
        )
    case = db.execute(select(Case).where(Case.id == case_id)).scalar_one_or_none()
    if case and case.lead_lawyer_id == user.id:
        return
    if not check_case_access(db, user, case_id, action):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="ليس لديك صلاحية الوصول إلى هذه القضية أو بياناتها المرتبطة.",
        )
