"""Strict DTO schemas for auth and passwordless invites (`extra='forbid'`)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

BrandRole = Literal[
    "ADMIN_MASTER",
    "EDITOR",
    "APROVADOR_EDITORIAL",
    "APROVADOR_FINAL",
    "FINANCEIRO",
    "CLIENTE_PORTAL",
]
InvitePurpose = Literal["INITIAL_ACCESS", "PASSWORD_RESET", "BRAND_INVITE"]


class InviteCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    purpose: InvitePurpose = "BRAND_INVITE"
    brand_profile_id: UUID | None = None
    target_role: BrandRole | None = None
    target_super_admin: bool = False

    @model_validator(mode="after")
    def validate_scope(self) -> InviteCreateRequest:
        if self.target_super_admin:
            if self.brand_profile_id is not None:
                raise ValueError(
                    "Convite de Administrador da Plataforma não deve ter marca vinculada."
                )
            return self
        if self.purpose == "PASSWORD_RESET":
            return self
        if self.brand_profile_id is None or self.target_role is None:
            raise ValueError("Informe a marca e o papel de acesso para emitir o convite.")
        return self


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr


class InviteAcceptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=16, max_length=256)
    full_name: str | None = Field(default=None, min_length=2, max_length=120)


class BrandSwitchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_brand_profile_id: UUID
    previous_brand_profile_id: UUID | None = None


class BrandMembershipSummary(BaseModel):
    brand_profile_id: UUID
    organization_id: UUID
    slug: str
    display_name: str
    industry_segment: str | None = None
    timezone: str
    strict_four_eyes: bool
    status: str
    role: str | None = None


class SessionMeResponse(BaseModel):
    user_id: UUID
    email: str
    full_name: str
    is_super_admin: bool
    aal: Literal["aal1", "aal2"]
    requires_mfa_onboarding: bool
    brands: list[BrandMembershipSummary]


class InviteResponse(BaseModel):
    id: UUID
    email: str
    purpose: InvitePurpose
    brand_profile_id: UUID | None = None
    target_role: BrandRole | None = None
    target_super_admin: bool
    expires_at: datetime
    used_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime
