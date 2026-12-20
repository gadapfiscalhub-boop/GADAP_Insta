"""Authentication, MFA onboarding, brand switch and invite routes."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.core.config import Settings
from app.core.repository import PlatformRepository
from app.core.security import (
    AuthPrincipal,
    BrandContext,
    get_current_principal,
    get_repository,
    get_settings,
    record_forbidden_audit,
    require_aal2,
    require_brand_context,
)
from app.core.user_messages import catalog as msg
from app.modules.auth.schemas import (
    BrandMembershipSummary,
    BrandSwitchRequest,
    InviteAcceptRequest,
    InviteCreateRequest,
    InviteResponse,
    PasswordResetRequest,
    SessionMeResponse,
)
from app.modules.auth.service import accept_invite_token, create_and_dispatch_invite
from app.modules.email_hub.router import get_email_hub
from app.modules.email_hub.service import EmailHubService

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _to_invite_response(raw: dict[str, Any]) -> InviteResponse:
    return InviteResponse(
        id=raw["id"],
        email=raw["email"],
        purpose=raw["purpose"],
        brand_profile_id=raw.get("brand_profile_id"),
        target_role=raw.get("target_role"),
        target_super_admin=bool(raw.get("target_super_admin", False)),
        expires_at=raw["expires_at"],
        used_at=raw.get("used_at"),
        revoked_at=raw.get("revoked_at"),
        created_at=raw["created_at"],
    )


@router.get("/me", response_model=SessionMeResponse)
def get_me(
    principal: AuthPrincipal = Depends(get_current_principal),
    repo: PlatformRepository = Depends(get_repository),
) -> SessionMeResponse:
    """Returns current session snapshot (allowed at aal1 so UI redirects to MFA setup)."""
    brands: list[BrandMembershipSummary] = []
    if principal.is_super_admin:
        for b in repo.list_brands():
            role = principal.memberships.get(b["id"])
            brands.append(
                BrandMembershipSummary(
                    brand_profile_id=b["id"],
                    organization_id=b["organization_id"],
                    slug=b["slug"],
                    display_name=b["display_name"],
                    industry_segment=b.get("industry_segment"),
                    timezone=b["timezone"],
                    strict_four_eyes=bool(b["strict_four_eyes"]),
                    status=b["status"],
                    role=role,
                )
            )
    else:
        for mem in repo.list_user_memberships(principal.user_id):
            b = mem["brand"]
            brands.append(
                BrandMembershipSummary(
                    brand_profile_id=b["id"],
                    organization_id=b["organization_id"],
                    slug=b["slug"],
                    display_name=b["display_name"],
                    industry_segment=b.get("industry_segment"),
                    timezone=b["timezone"],
                    strict_four_eyes=bool(b["strict_four_eyes"]),
                    status=b["status"],
                    role=mem["role"],
                )
            )

    return SessionMeResponse(
        user_id=principal.user_id,
        email=principal.email,
        full_name=principal.full_name,
        is_super_admin=principal.is_super_admin,
        aal=principal.aal,
        requires_mfa_onboarding=principal.requires_mfa_onboarding,
        brands=brands,
    )


@router.post("/mfa/enrolled")
def record_mfa_enrolled(
    principal: AuthPrincipal = Depends(get_current_principal),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    repo.mark_mfa_enrolled(principal.user_id)
    repo.append_audit_log(
        actor_user_id=principal.user_id,
        actor_role=principal.primary_role_label,
        brand_profile_id=None,
        action="mfa.enrolled",
        resource_type="user_profile",
        resource_id=str(principal.user_id),
    )
    return {"enrolled": True}


@router.post("/brand-switch")
def log_brand_switch(
    payload: BrandSwitchRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    brand_ctx.assert_resource_brand(payload.target_brand_profile_id, resource_type="brand_switch")
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_ctx.brand_profile_id,
        action="brand.switched",
        resource_type="brand_profile",
        resource_id=str(brand_ctx.brand_profile_id),
        metadata={
            "previous_brand_profile_id": (
                str(payload.previous_brand_profile_id)
                if payload.previous_brand_profile_id
                else None
            ),
        },
    )
    return {"switched": True, "brand_profile_id": str(brand_ctx.brand_profile_id)}


@router.post("/invites", response_model=InviteResponse, status_code=status.HTTP_201_CREATED)
def create_invite(
    payload: InviteCreateRequest,
    request: Request,
    principal: AuthPrincipal = Depends(require_aal2),
    repo: PlatformRepository = Depends(get_repository),
    email_hub: EmailHubService = Depends(get_email_hub),
    settings: Settings = Depends(get_settings),
) -> InviteResponse:
    if not principal.is_super_admin:
        if payload.target_super_admin or payload.brand_profile_id is None:
            record_forbidden_audit(
                repo,
                request,
                principal,
                action="invite.create_denied",
                resource_type="invite_token",
                reason="non_super_admin_platform_invite",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=msg.PLATFORM_ADMIN_REQUIRED,
            )
        role = principal.memberships.get(payload.brand_profile_id)
        if role != "ADMIN_MASTER":
            record_forbidden_audit(
                repo,
                request,
                principal,
                action="invite.create_denied",
                resource_type="invite_token",
                brand_profile_id=payload.brand_profile_id,
                reason="requires_admin_master",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=msg.ADMIN_ROLE_REQUIRED,
            )

    invite = create_and_dispatch_invite(
        payload=payload,
        actor_user_id=principal.user_id,
        actor_role=principal.primary_role_label,
        repo=repo,
        email_hub=email_hub,
        settings=settings,
    )
    return _to_invite_response(invite)


@router.get("/invites", response_model=list[InviteResponse])
def list_invites(
    brand_profile_id: UUID | None = None,
    request: Request = None,  # type: ignore[assignment]
    principal: AuthPrincipal = Depends(require_aal2),
    repo: PlatformRepository = Depends(get_repository),
) -> list[InviteResponse]:
    if not principal.is_super_admin:
        if (
            brand_profile_id is None
            or principal.memberships.get(brand_profile_id) != "ADMIN_MASTER"
        ):
            record_forbidden_audit(
                repo,
                request,
                principal,
                action="invite.list_denied",
                resource_type="invite_token",
                brand_profile_id=brand_profile_id,
                reason="requires_admin_master_or_super_admin",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=msg.ADMIN_ROLE_REQUIRED,
            )
    rows = repo.list_invites(brand_profile_id=brand_profile_id)
    return [_to_invite_response(row) for row in rows]


@router.post("/invites/{invite_id}/revoke", response_model=InviteResponse)
def revoke_invite(
    invite_id: UUID,
    request: Request,
    principal: AuthPrincipal = Depends(require_aal2),
    repo: PlatformRepository = Depends(get_repository),
) -> InviteResponse:
    existing = repo.get_invite(invite_id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=msg.INVITE_NOT_FOUND,
        )
    if not principal.is_super_admin:
        bid = existing.get("brand_profile_id")
        if bid is None or principal.memberships.get(bid) != "ADMIN_MASTER":
            record_forbidden_audit(
                repo,
                request,
                principal,
                action="invite.revoke_denied",
                resource_type="invite_token",
                resource_id=str(invite_id),
                brand_profile_id=bid,
                reason="not_owner_admin",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=msg.ADMIN_ROLE_REQUIRED,
            )
    updated = repo.revoke_invite(invite_id)
    assert updated is not None
    repo.append_audit_log(
        actor_user_id=principal.user_id,
        actor_role=principal.primary_role_label,
        brand_profile_id=updated.get("brand_profile_id"),
        action="invite.revoked",
        resource_type="invite_token",
        resource_id=str(invite_id),
    )
    return _to_invite_response(updated)


@router.post("/invites/accept")
def accept_invite(
    payload: InviteAcceptRequest,
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    return accept_invite_token(
        raw_token=payload.token,
        full_name=payload.full_name,
        repo=repo,
    )


@router.post("/password-reset/request")
def request_password_reset(
    payload: PasswordResetRequest,
    repo: PlatformRepository = Depends(get_repository),
    email_hub: EmailHubService = Depends(get_email_hub),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    user = repo.get_user_by_email(str(payload.email))
    if user is not None and user.get("status") == "ACTIVE":
        memberships = repo.list_user_memberships(user["id"])
        is_only_client = bool(memberships) and all(
            m["role"] == "CLIENTE_PORTAL" for m in memberships
        )
        reset_payload = InviteCreateRequest(
            email=payload.email,
            purpose="PASSWORD_RESET",
            target_role="CLIENTE_PORTAL" if is_only_client else None,
        )
        create_and_dispatch_invite(
            payload=reset_payload,
            actor_user_id=None,
            actor_role=None,
            repo=repo,
            email_hub=email_hub,
            settings=settings,
        )
    # Constant message prevents account enumeration
    return {"message": msg.PASSWORD_RESET_ACCEPTED}
