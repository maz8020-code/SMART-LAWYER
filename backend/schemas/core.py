from datetime import datetime
from pydantic import BaseModel, Field


class SetupAdminRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    email: str | None = None
    branch_name: str = Field(default="المقر الرئيسي", min_length=2, max_length=120)
    branch_city: str | None = "عدن"


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    role_code: str
    email: str | None = None
    phone: str | None = None
    branch_id: str | None = None


class UserUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    email: str | None = None
    phone: str | None = None
    role_code: str | None = None
    branch_id: str | None = None
    is_active: bool | None = None


class CaseAccessRequest(BaseModel):
    can_view: bool = True
    can_edit: bool = False
    can_add_documents: bool = False
    can_edit_documents: bool = False
    can_delete_documents: bool = False


class BranchCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    city: str | None = None


class UserResponse(BaseModel):
    id: str
    username: str
    full_name: str
    email: str | None
    phone: str | None
    role_code: str
    role_name_ar: str
    branch_id: str | None
    is_active: bool
    must_change_password: bool
    last_login_at: datetime | None
    permissions: list[str] = []


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    idle_lock_minutes: int
    user: UserResponse
