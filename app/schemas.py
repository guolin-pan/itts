"""Pydantic request/response schemas."""
from __future__ import annotations

import re

from pydantic import BaseModel, Field, field_validator

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,32}$")


class RegisterRequest(BaseModel):
    username: str
    password: str

    @field_validator("username")
    @classmethod
    def _check_username(cls, v: str) -> str:
        if not USERNAME_RE.match(v):
            raise ValueError("username must be 3-32 chars of letters/digits/underscore")
        return v

    @field_validator("password")
    @classmethod
    def _check_password(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("password must be at least 8 characters")
        if len(v) > 128:
            raise ValueError("password must be at most 128 characters")
        return v


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _check(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("password must be at least 8 characters")
        if len(v) > 128:
            raise ValueError("password must be at most 128 characters")
        return v


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MeResponse(BaseModel):
    username: str


class ModelInfo(BaseModel):
    id: str
    name: str
    description: str
    available: bool = True
    unavailable_reason: str | None = None
    # True when the backend sends the user's text to a third-party remote
    # service (e.g. Microsoft Edge TTS). The frontend uses this to surface
    # a privacy warning before the user submits content.
    is_online: bool = False


class Voice(BaseModel):
    id: str
    name: str
    description: str
    preview_url: str


class ItemSummary(BaseModel):
    id: str
    text_preview: str
    has_mp3: bool
    created_at: float


class ItemDetail(BaseModel):
    id: str
    text: str
    has_mp3: bool
    created_at: float


class ItemCreateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    model_id: str = Field(..., min_length=1, max_length=64)
    voice_id: str = Field(..., min_length=1, max_length=128)


class ItemUpdateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    model_id: str = Field(..., min_length=1, max_length=64)
    voice_id: str = Field(..., min_length=1, max_length=128)
