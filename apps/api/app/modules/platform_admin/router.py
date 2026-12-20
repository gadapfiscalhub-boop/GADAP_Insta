"""Platform Administration routes — strictly SUPER_ADMIN + MFA aal2."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.core.config import Settings
from app.core.repository import PlatformRepository
from app.core.security import (
    AuthPrincipal,
    get_repository,
    get_settings,
    require_aal2,
    require_super_admin,
)
from app.core.user_messages import catalog as msg
from app.modules.auth.schemas import InviteCreateRequest
from app.modules.auth.service import create_and_dispatch_invite
from app.modules.email_hub.router import get_email_hub
from app.modules.email_hub.service import EmailHubService
from app.modules.platform_admin.schemas import (
    BrandCreateRequest,
    KillSwitchRequest,
    OrganizationCreateRequest,
    OrganizationUpdateRequest,
    SuperAdminPromoteRequest,
)
from app.modules.platform_admin.session_revoker import SessionRevoker

router = APIRouter(prefix="/api/v1/admin", tags=["platform-admin"])


def get_session_revoker(request: Request) -> SessionRevoker:
    return request.app.state.session_revoker


@router.get("/organizations")
def list_organizations(
    _aal2: AuthPrincipal = Depends(require_aal2),
    _admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    return repo.list_organizations()


@router.post("/organizations", status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: OrganizationCreateRequest,
    _aal2: AuthPrincipal = Depends(require_aal2),
    admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    try:
        org = repo.create_organization(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.ORG_CNPJ_INVALID,
        ) from exc
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=msg.ORG_CNPJ_DUPLICATE,
        ) from exc
    repo.append_audit_log(
        actor_user_id=admin.user_id,
        actor_role="SUPER_ADMIN",
        brand_profile_id=None,
        action="organization.created",
        resource_type="organization",
        resource_id=str(org["id"]),
        metadata={"cnpj": org.get("cnpj")},
    )
    return org


@router.patch("/organizations/{org_id}")
def update_organization(
    org_id: UUID,
    payload: OrganizationUpdateRequest,
    _aal2: AuthPrincipal = Depends(require_aal2),
    admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    try:
        org = repo.update_organization(org_id, updates)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.ORG_CNPJ_INVALID,
        ) from exc
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=msg.ORG_CNPJ_DUPLICATE,
        ) from exc
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=msg.ORG_NOT_FOUND,
        )
    repo.append_audit_log(
        actor_user_id=admin.user_id,
        actor_role="SUPER_ADMIN",
        brand_profile_id=None,
        action="organization.updated",
        resource_type="organization",
        resource_id=str(org_id),
        metadata={"updated_fields": sorted(updates.keys())},
    )
    return org


@router.get("/brands")
def list_brands(
    _aal2: AuthPrincipal = Depends(require_aal2),
    _admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    return repo.list_brands()


@router.post("/brands", status_code=status.HTTP_201_CREATED)
def create_brand(
    payload: BrandCreateRequest,
    _aal2: AuthPrincipal = Depends(require_aal2),
    admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    if repo.get_organization(payload.organization_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=msg.ORG_NOT_FOUND,
        )
    try:
        brand = repo.create_brand(payload.model_dump())
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=msg.BRAND_SLUG_DUPLICATE,
        ) from exc
    repo.append_audit_log(
        actor_user_id=admin.user_id,
        actor_role="SUPER_ADMIN",
        brand_profile_id=brand["id"],
        action="brand.created",
        resource_type="brand_profile",
        resource_id=str(brand["id"]),
        metadata={"slug": brand["slug"], "organization_id": str(brand["organization_id"])},
    )
    return brand


@router.get("/super-admins")
def list_super_admins(
    _aal2: AuthPrincipal = Depends(require_aal2),
    _admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    return repo.list_super_admins()


@router.post("/super-admins", status_code=status.HTTP_201_CREATED)
def promote_or_invite_super_admin(
    payload: SuperAdminPromoteRequest,
    _aal2: AuthPrincipal = Depends(require_aal2),
    admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
    email_hub: EmailHubService = Depends(get_email_hub),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if payload.user_id is not None:
        updated = repo.set_super_admin(payload.user_id, True)
        if updated is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=msg.USER_NOT_FOUND,
            )
        repo.append_audit_log(
            actor_user_id=admin.user_id,
            actor_role="SUPER_ADMIN",
            brand_profile_id=None,
            action="super_admin.promoted",
            resource_type="user_profile",
            resource_id=str(payload.user_id),
        )
        return {"mode": "promoted", "user": updated}

    assert payload.invite_email is not None
    invite = create_and_dispatch_invite(
        payload=InviteCreateRequest(
            email=payload.invite_email,
            purpose="INITIAL_ACCESS",
            target_super_admin=True,
        ),
        actor_user_id=admin.user_id,
        actor_role="SUPER_ADMIN",
        repo=repo,
        email_hub=email_hub,
        settings=settings,
    )
    return {"mode": "invited", "invite_id": str(invite["id"]), "email": invite["email"]}


@router.delete("/super-admins/{user_id}")
def revoke_super_admin(
    user_id: UUID,
    _aal2: AuthPrincipal = Depends(require_aal2),
    admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    active_admins = [u for u in repo.list_super_admins() if u.get("status") == "ACTIVE"]
    target = repo.get_user_profile(user_id)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=msg.USER_NOT_FOUND,
        )
    if target.get("is_super_admin") and len(active_admins) <= 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.LAST_SUPER_ADMIN_PROTECTED,
        )
    updated = repo.set_super_admin(user_id, False)
    repo.append_audit_log(
        actor_user_id=admin.user_id,
        actor_role="SUPER_ADMIN",
        brand_profile_id=None,
        action="super_admin.revoked",
        resource_type="user_profile",
        resource_id=str(user_id),
    )
    return {"revoked": True, "user": updated}


@router.post("/sessions/kill-switch")
def trigger_kill_switch(
    payload: KillSwitchRequest,
    _aal2: AuthPrincipal = Depends(require_aal2),
    admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
    revoker: SessionRevoker = Depends(get_session_revoker),
) -> dict[str, Any]:
    outcome = revoker.revoke(
        scope=payload.scope,
        repo=repo,
        user_id=payload.target_user_id,
        brand_profile_id=payload.target_brand_profile_id,
    )
    repo.append_audit_log(
        actor_user_id=admin.user_id,
        actor_role="SUPER_ADMIN",
        brand_profile_id=payload.target_brand_profile_id,
        action="sessions.kill_switch",
        resource_type="session",
        resource_id=(
            str(payload.target_user_id)
            if payload.target_user_id
            else str(payload.target_brand_profile_id)
            if payload.target_brand_profile_id
            else "GLOBAL"
        ),
        metadata={
            "scope": payload.scope,
            "reason": payload.reason,
            "revoked_after_ts": outcome.revoked_after_ts,
            "external_revoked": outcome.external_revoked,
        },
    )
    return {
        "revoked": True,
        "scope": outcome.scope,
        "revoked_after_ts": outcome.revoked_after_ts,
        "external_revoked": outcome.external_revoked,
    }


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = 100,
    _aal2: AuthPrincipal = Depends(require_aal2),
    _admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    bounded = max(1, min(limit, 500))
    return repo.list_audit_logs(limit=bounded)
