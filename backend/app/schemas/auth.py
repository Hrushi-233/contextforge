"""Auth and workspace schemas."""
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

EMAIL_RE = None  # EmailStr requires email-validator (installed via fastapi[standard])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=255)

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if v.lower() == v or v.upper() == v or not any(c.isdigit() for c in v):
            raise ValueError("Password must contain mixed case and at least one digit")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    created_at: datetime

    model_config = {"from_attributes": True}


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=4000)


class WorkspaceOut(BaseModel):
    id: int
    name: str
    description: str
    created_by: int
    created_at: datetime
    role: str = "member"

    model_config = {"from_attributes": True}


class MemberAdd(BaseModel):
    email: EmailStr
    role: str = Field(default="member", pattern="^(owner|member)$")


class MemberOut(BaseModel):
    id: int
    user_id: int
    email: str
    full_name: str
    role: str
    created_at: datetime
