from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload
from backend.core.database import get_db
from backend.models.office import Case
from backend.models.core import (
    Branch,
    Role,
    RolePermission,
    User,
    UserCaseAccess,
    UserSession,
)
from backend.schemas.core import (
    BranchCreateRequest,
    CaseAccessRequest,
    ResetPasswordRequest,
    UserCreateRequest,
    UserResponse,
    UserUpdateRequest,
)
from backend.security.crypto import hash_password
from backend.security.rbac import (
    check_case_access,
    get_current_user,
    get_user_permission_codes,
    require_permission,
)
from backend.services.audit_service import record_audit_event

router = APIRouter(tags=["Users, Roles & Case ACL"])


def _serialize_user(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        role_code=user.role.code,
        role_name_ar=user.role.name_ar,
        branch_id=user.branch_id,
        is_active=user.is_active,
        must_change_password=user.must_change_password,
        last_login_at=user.last_login_at,
        permissions=sorted(get_user_permission_codes(user)),
    )


@router.get("/roles")
def list_roles(
    _user: User = Depends(require_permission("roles:read")),
    db: Session = Depends(get_db),
):
    roles = db.execute(
        select(Role).options(joinedload(Role.permissions).joinedload(RolePermission.permission))
    ).unique().scalars().all()
    return [
        {
            "id": r.id,
            "code": r.code,
            "name_ar": r.name_ar,
            "name_en": r.name_en,
            "description": r.description,
            "permissions": sorted([rp.permission.code for rp in r.permissions]),
        }
        for r in roles
    ]


@router.get("/branches")
def list_branches(
    _current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    branches = db.execute(select(Branch).order_by(Branch.name.asc())).scalars().all()
    return [
        {"id": b.id, "name": b.name, "city": b.city, "is_active": b.is_active}
        for b in branches
    ]


@router.post("/branches", status_code=status.HTTP_201_CREATED)
def create_branch(
    payload: BranchCreateRequest,
    actor: User = Depends(require_permission("branches:manage")),
    db: Session = Depends(get_db),
):
    exists = db.execute(select(Branch).where(Branch.name == payload.name.strip())).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="اسم الفرع مسجل مسبقاً.")
    branch = Branch(name=payload.name.strip(), city=payload.city)
    db.add(branch)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=actor.id,
        actor_username=actor.username,
        action_type="BRANCH_CREATED",
        target_entity="branch",
        target_id=branch.id,
        details={"name": branch.name},
    )
    db.commit()
    return {"id": branch.id, "name": branch.name, "city": branch.city, "is_active": branch.is_active}


@router.get("/users", response_model=list[UserResponse])
def list_users(
    _actor: User = Depends(require_permission("users:read")),
    db: Session = Depends(get_db),
):
    users = db.execute(
        select(User)
        .options(joinedload(User.role).joinedload(Role.permissions).joinedload(RolePermission.permission))
        .order_by(User.created_at.desc())
    ).unique().scalars().all()
    return [_serialize_user(u) for u in users]


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    actor: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    uname = payload.username.strip().lower()
    if db.execute(select(User).where(User.username == uname)).scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="اسم المستخدم مستخدم مسبقاً.")

    role = db.execute(
        select(Role)
        .options(joinedload(Role.permissions).joinedload(RolePermission.permission))
        .where(Role.code == payload.role_code)
    ).unique().scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="الدور الوظيفي غير صالح.")

    user = User(
        username=uname,
        full_name=payload.full_name.strip(),
        email=payload.email,
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        branch_id=payload.branch_id,
        is_active=True,
        must_change_password=True,
    )
    db.add(user)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=actor.id,
        actor_username=actor.username,
        action_type="USER_CREATED",
        target_entity="user",
        target_id=user.id,
        details={"username": user.username, "role": role.code},
    )
    db.commit()
    user.role = role
    return _serialize_user(user)


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user(
    user_id: str,
    payload: UserUpdateRequest,
    actor: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    user = db.execute(
        select(User)
        .options(joinedload(User.role).joinedload(Role.permissions).joinedload(RolePermission.permission))
        .where(User.id == user_id)
    ).unique().scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستخدم غير موجود.")

    changes = {}
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
        changes["full_name"] = user.full_name
    if payload.email is not None:
        user.email = payload.email
        changes["email"] = payload.email
    if payload.phone is not None:
        user.phone = payload.phone
        changes["phone"] = payload.phone
    if payload.branch_id is not None:
        user.branch_id = payload.branch_id
        changes["branch_id"] = payload.branch_id
    if payload.role_code is not None:
        role = db.execute(
            select(Role)
            .options(joinedload(Role.permissions).joinedload(RolePermission.permission))
            .where(Role.code == payload.role_code)
        ).unique().scalar_one_or_none()
        if not role:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="الدور الوظيفي غير صالح.")
        user.role_id = role.id
        user.role = role
        changes["role_code"] = role.code
    if payload.is_active is not None:
        if user.id == actor.id and not payload.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="لا يمكن للمدير إيقاف حسابه الشخصي.")
        user.is_active = payload.is_active
        changes["is_active"] = payload.is_active
        if not payload.is_active:
            db.execute(
                update(UserSession).where(UserSession.user_id == user.id).values(is_revoked=True)
            )

    record_audit_event(
        db,
        actor_user_id=actor.id,
        actor_username=actor.username,
        action_type="USER_UPDATED",
        target_entity="user",
        target_id=user.id,
        details=changes,
    )
    db.commit()
    return _serialize_user(user)


@router.post("/users/{user_id}/reset-password")
def reset_user_password(
    user_id: str,
    payload: ResetPasswordRequest,
    actor: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستخدم غير موجود.")

    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = True
    user.failed_login_attempts = 0
    user.locked_until = None
    db.execute(update(UserSession).where(UserSession.user_id == user.id).values(is_revoked=True))

    record_audit_event(
        db,
        actor_user_id=actor.id,
        actor_username=actor.username,
        action_type="PASSWORD_RESET_BY_ADMIN",
        target_entity="user",
        target_id=user.id,
    )
    db.commit()
    return {"status": "password_reset"}




@router.delete("/users/{user_id}")
def delete_user(
    user_id: str,
    actor: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    user = db.execute(
        select(User).options(joinedload(User.role)).where(User.id == user_id)
    ).unique().scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستخدم غير موجود.")
    if user.id == actor.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="لا يمكن للمدير حذف حسابه الشخصي.")
    if user.role.code == "system_admin":
        admin_count = db.execute(
            select(User).join(Role).where(Role.code == "system_admin")
        ).scalars().all()
        if len(admin_count) <= 1:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="لا يمكن حذف آخر حساب مدير نظام.")

    uname = user.username
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    db.execute(delete(UserCaseAccess).where(UserCaseAccess.user_id == user.id))
    db.delete(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="لا يمكن حذف هذا المستخدم نهائياً لارتباطه بسجلات قضايا أو مستندات قائمة؛ استخدم خيار (إيقاف) بدلاً من الحذف.",
        )

    record_audit_event(
        db,
        actor_user_id=actor.id,
        actor_username=actor.username,
        action_type="USER_DELETED",
        target_entity="user",
        target_id=user_id,
        details={"username": uname},
    )
    db.commit()
    return {"deleted": True, "id": user_id, "username": uname}


@router.put("/users/{user_id}/case-access/{case_id}")
def set_user_case_access(
    user_id: str,
    case_id: str,
    payload: CaseAccessRequest,
    actor: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    user = db.execute(
        select(User).options(joinedload(User.role)).where(User.id == user_id)
    ).unique().scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="المستخدم غير موجود.")
    if user.role and user.role.code == "read_only":
        payload = CaseAccessRequest(
            can_view=payload.can_view,
            can_edit=False,
            can_add_documents=False,
            can_edit_documents=False,
            can_delete_documents=False,
        )

    acl = db.execute(
        select(UserCaseAccess).where(
            UserCaseAccess.user_id == user_id,
            UserCaseAccess.case_id == case_id,
        )
    ).scalar_one_or_none()
    if not acl:
        acl = UserCaseAccess(user_id=user_id, case_id=case_id, granted_by_id=actor.id)
        db.add(acl)

    acl.can_view = payload.can_view
    acl.can_edit = payload.can_edit
    acl.can_add_documents = payload.can_add_documents
    acl.can_edit_documents = payload.can_edit_documents
    acl.can_delete_documents = payload.can_delete_documents
    acl.granted_by_id = actor.id

    record_audit_event(
        db,
        actor_user_id=actor.id,
        actor_username=actor.username,
        action_type="CASE_ACL_UPDATED",
        target_entity="user_case_access",
        target_id=f"{user_id}:{case_id}",
        details=payload.model_dump(),
    )
    db.commit()
    return {"user_id": user_id, "case_id": case_id, **payload.model_dump()}


@router.get("/cases/{case_id}/access-check")
def check_my_case_access(
    case_id: str,
    action: str = "view",
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    allowed = check_case_access(db, user, case_id, action)
    if not allowed:
        record_audit_event(
            db,
            actor_user_id=user.id,
            actor_username=user.username,
            action_type="UNAUTHORIZED_CASE_ACCESS_DENIED",
            target_entity="case",
            target_id=case_id,
            details={"action": action},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="غير مصرح لك بالوصول إلى بيانات هذه القضية.",
        )
    return {"case_id": case_id, "action": action, "allowed": True}


@router.get("/case-access/cases-catalog")
def list_cases_for_acl_assignment(
    _actor: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    rows = db.execute(select(Case.id, Case.case_number, Case.title).order_by(Case.created_at.desc())).all()
    return [{"id": r.id, "case_number": r.case_number, "title": r.title} for r in rows]


@router.get("/case-access")
def list_all_case_access(
    _actor: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    rows = db.execute(select(UserCaseAccess).order_by(UserCaseAccess.id.desc())).scalars().all()
    users_map = {
        u.id: u
        for u in db.execute(select(User).options(joinedload(User.role))).unique().scalars().all()
    }
    cases_map = {c.id: c for c in db.execute(select(Case)).scalars().all()}
    result = []
    for a in rows:
        u = users_map.get(a.user_id)
        c = cases_map.get(a.case_id)
        result.append({
            "id": a.id,
            "user_id": a.user_id,
            "username": u.username if u else a.user_id,
            "full_name": u.full_name if u else "",
            "role_code": u.role.code if (u and u.role) else "",
            "role_name_ar": u.role.name_ar if (u and u.role) else "",
            "case_id": a.case_id,
            "case_number": c.case_number if c else a.case_id,
            "case_title": c.title if c else "",
            "can_view": a.can_view,
            "can_edit": a.can_edit,
            "can_add_documents": a.can_add_documents,
            "can_edit_documents": a.can_edit_documents,
            "can_delete_documents": a.can_delete_documents,
        })
    return result


@router.delete("/users/{user_id}/case-access/{case_id}")
def revoke_user_case_access(
    user_id: str,
    case_id: str,
    actor: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    acl = db.execute(
        select(UserCaseAccess).where(
            UserCaseAccess.user_id == user_id,
            UserCaseAccess.case_id == case_id,
        )
    ).scalar_one_or_none()
    if not acl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="لا توجد صلاحية مسجلة لهذا المستخدم على هذه القضية.")
    db.delete(acl)
    record_audit_event(
        db,
        actor_user_id=actor.id,
        actor_username=actor.username,
        action_type="CASE_ACL_REVOKED",
        target_entity="user_case_access",
        target_id=f"{user_id}:{case_id}",
    )
    db.commit()
    return {"revoked": True, "user_id": user_id, "case_id": case_id}
