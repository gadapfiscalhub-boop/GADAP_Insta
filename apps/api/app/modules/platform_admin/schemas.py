"""Strict schemas for Platform Administration."""

from __future__ import annotations

import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

CNPJ_RE = re.compile(r"^[A-Z0-9]{14}$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")


class OrganizationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    legal_name: str = Field(min_length=2, max_length=200)
    trade_name: str | None = Field(default=None, max_length=200)
    cnpj: str | None = None
    industry_segment: str | None = Field(default=None, max_length=120)
    state_uf: str | None = Field(default=None, min_length=2, max_length=2)
    city_name: str | None = Field(default=None, max_length=120)

    @field_validator("cnpj")
    @classmethod
    def validate_cnpj(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        if not CNPJ_RE.match(cleaned):
            raise ValueError("CNPJ deve ter 14 caracteres alfanuméricos sem pontuação.")
        return cleaned

    @field_validator("state_uf")
    @classmethod
    def normalize_uf(cls, value: str | None) -> str | None:
        return value.strip().upper() if value is not None else None


class OrganizationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    legal_name: str | None = Field(default=None, min_length=2, max_length=200)
    trade_name: str | None = Field(default=None, max_length=200)
    cnpj: str | None = None
    industry_segment: str | None = Field(default=None, max_length=120)
    state_uf: str | None = Field(default=None, min_length=2, max_length=2)
    city_name: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None

    @field_validator("cnpj")
    @classmethod
    def validate_cnpj(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        if not CNPJ_RE.match(cleaned):
            raise ValueError("CNPJ deve ter 14 caracteres alfanuméricos sem pontuação.")
        return cleaned


class BrandCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: UUID
    slug: str = Field(min_length=2, max_length=64)
    display_name: str = Field(min_length=2, max_length=160)
    industry_segment: str | None = Field(default=None, max_length=120)
    timezone: str = Field(default="America/Sao_Paulo", min_length=3, max_length=64)
    strict_four_eyes: bool = True

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not SLUG_RE.match(cleaned):
            raise ValueError(
                "Identificador curto deve usar apenas letras minúsculas, números e hífens."
            )
        return cleaned


class SuperAdminPromoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID | None = None
    invite_email: EmailStr | None = None

    @model_validator(mode="after")
    def validate_target(self) -> SuperAdminPromoteRequest:
        if self.user_id is None and self.invite_email is None:
            raise ValueError("Informe o usuário existente ou o e-mail para enviar convite.")
        return self


class KillSwitchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope: Literal["USER", "BRAND", "GLOBAL"]
    target_user_id: UUID | None = None
    target_brand_profile_id: UUID | None = None
    reason: str = Field(min_length=3, max_length=300)

    @model_validator(mode="after")
    def validate_scope_target(self) -> KillSwitchRequest:
        if self.scope == "USER" and self.target_user_id is None:
            raise ValueError("Informe o usuário alvo para encerramento de sessão.")
        if self.scope == "BRAND" and self.target_brand_profile_id is None:
            raise ValueError("Informe a marca alvo para encerramento de sessões.")
        return self
