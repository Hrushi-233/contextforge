"""Shared schemas: pagination, errors, generic responses."""
from pydantic import BaseModel, Field


class Page(BaseModel):
    items: list = []
    total: int = 0
    page: int = 1
    page_size: int = 20


class ErrorBody(BaseModel):
    detail: str
    code: str | None = None


class OkResponse(BaseModel):
    ok: bool = True
    message: str = ""


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str = "0.1.0"
    llm_provider: str = "mock"
    embedding_model: str = ""
    database: str = "ok"


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Seconds until token expiry")
