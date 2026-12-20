"""Passwordless invite and reset token lifecycle (SHA-256 hash only)."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException, status

from app.core.config import Settings
from app.core.repository import PlatformRepository
from app.core.user_messages import catalog as msg
from app.modules.auth.schemas import InviteCreateRequest
from app.modules.email_hub.service import EmailHubService

INVITE_TTL_HOURS = 24
PASSWORD_RESET_TTL_MINUTES = 30

ROLE_DISPLAY_MAP: dict[str, str] = {
    "ADMIN_MASTER": "Diretor da Operação",
    "EDITOR": "Produtor de Conteúdo",
    "APROVADOR_EDITORIAL": "Revisor Editorial",
    "APROVADOR_FINAL": "Aprovador Final",
    "FINANCEIRO": "Gestor Financeiro",
    "CLIENTE_PORTAL": "Cliente",
}


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_and_dispatch_invite(
    *,
    payload: InviteCreateRequest,
    actor_user_id: UUID | None,
    actor_role: str | None,
    repo: PlatformRepository,
    email_hub: EmailHubService,
    settings: Settings,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    if payload.purpose == "PASSWORD_RESET":
        expires_at = now + timedelta(minutes=PASSWORD_RESET_TTL_MINUTES)
        expires_hours = 1
    else:
        expires_at = now + timedelta(hours=INVITE_TTL_HOURS)
        expires_hours = INVITE_TTL_HOURS

    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_token(raw_token)

    invite = repo.create_invite(
        {
            "token_hash": token_hash,
            "email": str(payload.email),
            "purpose": payload.purpose,
            "brand_profile_id": payload.brand_profile_id,
            "target_role": payload.target_role,
            "target_super_admin": payload.target_super_admin,
            "expires_at": expires_at,
            "created_by": actor_user_id,
        }
    )

    is_client_portal = payload.target_role == "CLIENTE_PORTAL"
    audience = "CLIENT_PORTAL" if is_client_portal else "INTERNAL"
    if payload.purpose == "PASSWORD_RESET":
        template_key = "password_reset_client" if is_client_portal else "password_reset_internal"
    else:
        template_key = "client_portal_invite" if is_client_portal else "internal_invite"

    brand_name = "GADAP Studio"
    if payload.brand_profile_id is not None:
        brand = repo.get_brand(payload.brand_profile_id)
        if brand:
            brand_name = str(brand["display_name"])

    role_label = (
        "Administrador da Plataforma"
        if payload.target_super_admin
        else ROLE_DISPLAY_MAP.get(payload.target_role or "", "Equipe Editorial")
    )

    # Fragment (#token=) prevents tokens from hitting HTTP access logs or Referer headers.
    action_url = f"{settings.app_base_url.rstrip('/')}/acesso/convite#token={raw_token}"

    email_hub.send_templated_email(
        template_key=template_key,
        expected_audience=audience,
        intended_recipient=str(payload.email),
        context={
            "brand_name": brand_name,
            "role_label": role_label,
            "expires_hours": expires_hours,
            "action_url": action_url,
        },
        idempotency_key=f"invite-{invite['id']}",
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        brand_profile_id=payload.brand_profile_id,
    )

    # Audit metadata never includes raw tokens or action URLs.
    repo.append_audit_log(
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        brand_profile_id=payload.brand_profile_id,
        action="invite.created",
        resource_type="invite_token",
        resource_id=str(invite["id"]),
        metadata={
            "purpose": payload.purpose,
            "target_role": payload.target_role,
            "target_super_admin": payload.target_super_admin,
            "expires_at": expires_at.isoformat(),
        },
    )
    return invite


def accept_invite_token(
    *,
    raw_token: str,
    full_name: str | None,
    repo: PlatformRepository,
) -> dict[str, Any]:
    token_hash = hash_token(raw_token)
    invite = repo.get_invite_by_hash(token_hash)
    if invite is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.INVITE_INVALID_OR_EXPIRED,
        )
    if invite.get("revoked_at") is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.INVITE_REVOKED,
        )
    if invite.get("used_at") is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.INVITE_ALREADY_USED,
        )
    now = datetime.now(UTC)
    if invite["expires_at"] <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.INVITE_INVALID_OR_EXPIRED,
        )

    repo.mark_invite_used(invite["id"])

    user = repo.get_user_by_email(invite["email"])
    if user is None:
        display_name = (full_name or invite["email"].split("@")[0]).strip()
        user = repo.upsert_user_profile(
            user_id=uuid4(),
            full_name=display_name,
            email=invite["email"],
            is_super_admin=bool(invite.get("target_super_admin", False)),
            status="ACTIVE",
        )
    elif invite.get("target_super_admin"):
        user = repo.set_super_admin(user["id"], True) or user

    if invite.get("brand_profile_id") and invite.get("target_role"):
        repo.upsert_brand_membership(
            brand_profile_id=invite["brand_profile_id"],
            user_id=user["id"],
            role=str(invite["target_role"]),
            invited_by=invite.get("created_by"),
        )

    requires_mfa = bool(
        invite.get("target_super_admin")
        or user.get("is_super_admin")
        or invite.get("target_role") in {"ADMIN_MASTER", "FINANCEIRO"}
    )

    repo.append_audit_log(
        actor_user_id=user["id"],
        actor_role="SUPER_ADMIN" if user.get("is_super_admin") else str(invite.get("target_role")),
        brand_profile_id=invite.get("brand_profile_id"),
        action="invite.accepted",
        resource_type="invite_token",
        resource_id=str(invite["id"]),
        metadata={"purpose": invite["purpose"], "requires_mfa_onboarding": requires_mfa},
    )

    return {
        "accepted": True,
        "purpose": invite["purpose"],
        "requires_mfa_onboarding": requires_mfa,
        "next_path": "/acesso/configurar-mfa" if requires_mfa else "/selecionar-marca",
    }
