from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload
from backend.core.config import get_settings
from backend.core.database import get_db
from backend.models.core import Branch, Role, RolePermission, User, UserSession
from backend.schemas.core import (
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
    SetupAdminRequest,
    UserResponse,
)
from backend.security.crypto import create_access_token, hash_password, verify_password
from backend.security.rbac import get_current_user, get_user_permission_codes
from backend.services.audit_service import record_audit_event

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _to_user_response(user: User) -> UserResponse:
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


@router.get("/setup-status")
def get_setup_status(db: Session = Depends(get_db)):
    user_count = db.execute(select(func.count(User.id))).scalar_one()
    return {"initialized": user_count > 0, "offline_only": get_settings().offline_only}


@router.post("/setup-initial-admin", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def setup_initial_admin(payload: SetupAdminRequest, db: Session = Depends(get_db)):
    user_count = db.execute(select(func.count(User.id))).scalar_one()
    if user_count > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="تمت تهيئة مدير النظام مسبقاً.",
        )

    admin_role = db.execute(
        select(Role)
        .options(joinedload(Role.permissions).joinedload(RolePermission.permission))
        .where(Role.code == "system_admin")
    ).unique().scalar_one()

    branch = Branch(name=payload.branch_name, city=payload.branch_city, is_active=True)
    db.add(branch)
    db.flush()

    user = User(
        username=payload.username.strip().lower(),
        full_name=payload.full_name.strip(),
        email=payload.email,
        password_hash=hash_password(payload.password),
        role_id=admin_role.id,
        branch_id=branch.id,
        is_active=True,
    )
    db.add(user)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="SYSTEM_INITIALIZED",
        target_entity="user",
        target_id=user.id,
        details={"role": "system_admin", "branch": branch.name},
    )
    db.commit()
    db.refresh(user)
    user.role = admin_role
    return _to_user_response(user)


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    uname = payload.username.strip().lower()
    user = db.execute(
        select(User)
        .options(joinedload(User.role).joinedload(Role.permissions).joinedload(RolePermission.permission))
        .where(User.username == uname)
    ).unique().scalar_one_or_none()

    now = datetime.now(timezone.utc)
    if not user:
        record_audit_event(
            db,
            actor_user_id=None,
            actor_username=uname,
            action_type="LOGIN_FAILED",
            target_entity="auth",
            details={"reason": "unknown_username"},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="بيانات الدخول غير صحيحة.")

    if not user.is_active:
        record_audit_event(
            db,
            actor_user_id=user.id,
            actor_username=user.username,
            action_type="LOGIN_BLOCKED_INACTIVE",
            target_entity="auth",
            target_id=user.id,
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="تم إيقاف هذا الحساب من قبل المدير.")

    if user.locked_until:
        locked_until = user.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail="الحساب مقفل مؤقتاً بسبب تكرار محاولات الدخول الفاشلة.",
            )

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.max_failed_logins:
            user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
        record_audit_event(
            db,
            actor_user_id=user.id,
            actor_username=user.username,
            action_type="LOGIN_FAILED",
            target_entity="auth",
            target_id=user.id,
            details={"attempts": user.failed_login_attempts},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="بيانات الدخول غير صحيحة.")

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now

    token, jti, expires_at = create_access_token(user.id, user.username, user.role.code)
    db.add(UserSession(user_id=user.id, token_jti=jti, expires_at=expires_at, last_activity_at=now))
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="LOGIN_SUCCESS",
        target_entity="auth",
        target_id=user.id,
    )
    db.commit()

    return LoginResponse(
        access_token=token,
        expires_at=expires_at,
        idle_lock_minutes=settings.idle_lock_minutes,
        user=_to_user_response(user),
    )


@router.post("/logout")
def logout(
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, session_row = current
    session_row.is_revoked = True
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="LOGOUT",
        target_entity="auth",
        target_id=user.id,
    )
    db.commit()
    return {"status": "logged_out"}


@router.get("/me", response_model=UserResponse)
def get_me(current: tuple[User, UserSession] = Depends(get_current_user)):
    user, _ = current
    return _to_user_response(user)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = current
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="كلمة المرور الحالية غير صحيحة.")
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_username=user.username,
        action_type="PASSWORD_CHANGED",
        target_entity="user",
        target_id=user.id,
    )
    db.commit()
    return {"status": "password_updated"}
