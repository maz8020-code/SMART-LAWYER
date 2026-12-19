from datetime import datetime, timedelta, timezone
import hashlib
import json
import uuid
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError, VerificationError
import jwt
from backend.core.config import get_settings

_argon2 = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


def hash_password(plain_password: str) -> str:
    if len(plain_password) < 8:
        raise ValueError("يجب أن تتكون كلمة المرور من 8 أحرف على الأقل.")
    return _argon2.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return _argon2.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError):
        return False


def create_access_token(user_id: str, username: str, role_code: str) -> tuple[str, str, datetime]:
    settings = get_settings()
    jti = uuid.uuid4().hex
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.access_token_minutes)
    payload = {
        "sub": user_id,
        "username": username,
        "role": role_code,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, jti, expires_at


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def compute_audit_hash(
    prev_hash: str,
    actor_user_id: str | None,
    actor_username: str,
    action_type: str,
    target_entity: str,
    target_id: str | None,
    details_json: str | None,
    created_at_iso: str,
) -> str:
    canonical = json.dumps(
        {
            "prev_hash": prev_hash,
            "actor_user_id": actor_user_id or "",
            "actor_username": actor_username,
            "action_type": action_type,
            "target_entity": target_entity,
            "target_id": target_id or "",
            "details_json": details_json or "",
            "created_at": created_at_iso,
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
