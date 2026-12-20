"""Clients & Brands routes: settings, pricing, budget cap, LGPD, R2, connectors & offboarding."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.core.config import Settings
from app.core.repository import PlatformRepository, brand_local_month_iso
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
from app.core.token_vault import TokenVault
from app.core.user_messages import catalog as msg
from app.modules.clients_brands.presets import INDUSTRY_PRESETS
from app.modules.clients_brands.schemas import (
    BrandOffboardRequest,
    BrandSettingsUpdateRequest,
    BudgetConsumeRequest,
    IntegrationUpsertRequest,
    LgpdConsentCreateRequest,
    PresignDownloadRequest,
    PresignUploadRequest,
    PricingRuleUpsertRequest,
)
from app.modules.platform_admin.router import get_session_revoker
from app.modules.platform_admin.session_revoker import SessionRevoker
from app.modules.storage.r2_presigner import (
    RETENTION_DAYS,
    assert_r2_key_belongs_to_brand,
    build_brand_r2_key,
    generate_presigned_url,
)

router = APIRouter(prefix="/api/v1/clients-brands", tags=["clients-brands"])


def get_token_vault(request: Request) -> TokenVault:
    return request.app.state.token_vault


def _ensure_internal(brand_ctx: BrandContext) -> None:
    if brand_ctx.role == "CLIENTE_PORTAL":
        record_forbidden_audit(
            brand_ctx.repo,
            brand_ctx.request,
            brand_ctx.principal,
            action="clients_brands.client_portal_denied",
            resource_type="brand_profile",
            resource_id=str(brand_ctx.brand_profile_id),
            brand_profile_id=brand_ctx.brand_profile_id,
            reason="client_portal_forbidden",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=msg.CLIENT_PORTAL_FORBIDDEN,
        )


def _ensure_brand_admin(brand_ctx: BrandContext, *, allow_finance: bool = False) -> None:
    if brand_ctx.principal.is_super_admin:
        return
    allowed = {"ADMIN_MASTER"}
    if allow_finance:
        allowed.add("FINANCEIRO")
    if brand_ctx.role not in allowed:
        record_forbidden_audit(
            brand_ctx.repo,
            brand_ctx.request,
            brand_ctx.principal,
            action="clients_brands.role_denied",
            resource_type="brand_profile",
            resource_id=str(brand_ctx.brand_profile_id),
            brand_profile_id=brand_ctx.brand_profile_id,
            reason=f"requires_{'_or_'.join(sorted(allowed))}",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=msg.ADMIN_ROLE_REQUIRED,
        )


def _serialize_integration(raw: dict[str, Any], vault: TokenVault) -> dict[str, Any]:
    ref = raw.get("vault_secret_ref")
    return {
        "id": raw["id"],
        "brand_profile_id": raw["brand_profile_id"],
        "provider": raw["provider"],
        "access_mode": raw["access_mode"],
        "scoped_folder_id": raw.get("scoped_folder_id"),
        "status": raw["status"],
        "has_vault_token": bool(ref and vault.has_secret(str(ref))),
        "token_expires_at": raw.get("token_expires_at"),
        "revoked_at": raw.get("revoked_at"),
    }


@router.get("/presets")
def list_industry_presets(
    _principal: AuthPrincipal = Depends(get_current_principal),
) -> list[dict[str, Any]]:
    return list(INDUSTRY_PRESETS)


@router.get("/brands/{brand_id}")
def get_brand_settings(
    brand_id: UUID,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="brand_profile")
    _ensure_internal(brand_ctx)
    brand = repo.get_brand(brand_id)
    if not brand:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.BRAND_NOT_FOUND)
    return brand


@router.patch("/brands/{brand_id}")
def update_brand_settings(
    brand_id: UUID,
    payload: BrandSettingsUpdateRequest,
    _aal2: AuthPrincipal = Depends(require_aal2),
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="brand_profile")
    _ensure_brand_admin(brand_ctx)
    updates = payload.model_dump(exclude_unset=True)
    updated = repo.update_brand(brand_id, updates)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.BRAND_NOT_FOUND)
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_id,
        action="brand.settings_updated",
        resource_type="brand_profile",
        resource_id=str(brand_id),
        metadata={"updated_fields": sorted(updates.keys())},
    )
    return updated


@router.get("/brands/{brand_id}/pricing-rules")
def list_pricing_rules(
    brand_id: UUID,
    _aal2: AuthPrincipal = Depends(require_aal2),
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="brand_pricing_rules")
    _ensure_brand_admin(brand_ctx, allow_finance=True)
    return repo.list_pricing_rules(brand_id)


@router.post("/brands/{brand_id}/pricing-rules", status_code=status.HTTP_201_CREATED)
def upsert_pricing_rule(
    brand_id: UUID,
    payload: PricingRuleUpsertRequest,
    _aal2: AuthPrincipal = Depends(require_aal2),
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="brand_pricing_rules")
    _ensure_brand_admin(brand_ctx, allow_finance=True)
    rule = repo.upsert_pricing_rule(
        {
            "brand_profile_id": brand_id,
            "format": payload.format,
            "unit_price_cents": payload.unit_price_cents,
            "effective_from": payload.effective_from.isoformat(),
            "created_by": brand_ctx.principal.user_id,
        }
    )
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_id,
        action="pricing_rule.upserted",
        resource_type="brand_pricing_rules",
        resource_id=str(rule["id"]),
        metadata={
            "format": payload.format,
            "unit_price_cents": payload.unit_price_cents,
            "effective_from": payload.effective_from.isoformat(),
        },
    )
    return rule


@router.get("/brands/{brand_id}/budget-cap")
def get_budget_cap(
    brand_id: UUID,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="brand_monthly_usage")
    _ensure_internal(brand_ctx)
    brand = repo.get_brand(brand_id)
    if not brand:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.BRAND_NOT_FOUND)
    usage_month = brand_local_month_iso(datetime.now(UTC), str(brand["timezone"]))
    usage = repo.get_monthly_usage(brand_id, usage_month)
    render_limit = int(brand.get("monthly_render_cap", 0))
    rev_limit = int(brand.get("monthly_revision_cap", 0))
    render_pct = (
        round((int(usage["paid_renders_count"]) / render_limit) * 100.0, 2)
        if render_limit > 0
        else 100.0
    )
    rev_pct = (
        round((int(usage["revisions_count"]) / rev_limit) * 100.0, 2)
        if rev_limit > 0
        else 100.0
    )
    return {
        "brand_profile_id": brand_id,
        "usage_month": usage_month,
        "paid_renders_count": usage["paid_renders_count"],
        "paid_renders_limit": render_limit,
        "paid_renders_pct": render_pct,
        "revisions_count": usage["revisions_count"],
        "revisions_limit": rev_limit,
        "revisions_pct": rev_pct,
        "alerted_80_at": usage["alerted_80_at"],
        "alerted_100_at": usage["alerted_100_at"],
    }


@router.post("/brands/{brand_id}/budget-cap/consume")
def consume_budget_cap(
    brand_id: UUID,
    payload: BudgetConsumeRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="brand_monthly_usage")
    _ensure_internal(brand_ctx)
    event_utc = payload.event_utc or datetime.now(UTC)
    if event_utc.tzinfo is None:
        event_utc = event_utc.replace(tzinfo=UTC)
    outcome = repo.consume_budget_cap_atomic(
        brand_profile_id=brand_id,
        kind=payload.kind,
        event_utc=event_utc,
    )
    threshold = outcome["threshold_crossed"]
    if threshold in ("80%", "100%"):
        title = msg.BUDGET_CAP_100_TITLE if threshold == "100%" else msg.BUDGET_CAP_80_TITLE
        repo.create_notification(
            {
                "brand_profile_id": brand_id,
                "category": "BILLING",
                "title": title,
                "body": f"{title} ({outcome['current_count']}/{outcome['cap_limit']}).",
                # Governance: Budget Cap alerts are strictly INTERNAL
                "client_visible": False,
            }
        )
    if not outcome["allowed"]:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=msg.BUDGET_CAP_EXCEEDED,
        )
    return outcome


@router.get("/brands/{brand_id}/lgpd/consents")
def list_lgpd_consents(
    brand_id: UUID,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="lgpd_consent")
    _ensure_internal(brand_ctx)
    return repo.list_lgpd_consents(brand_id)


@router.post("/brands/{brand_id}/lgpd/consents", status_code=status.HTTP_201_CREATED)
def create_lgpd_consent(
    brand_id: UUID,
    payload: LgpdConsentCreateRequest,
    request: Request,
    _aal2: AuthPrincipal = Depends(require_aal2),
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="lgpd_consent")
    _ensure_brand_admin(brand_ctx)
    ip_address = request.client.host if request.client else "127.0.0.1"
    consent = repo.create_lgpd_consent(
        {
            "brand_profile_id": brand_id,
            "consent_type": payload.consent_type,
            "responsible_name": payload.responsible_name.strip(),
            "responsible_user_id": brand_ctx.principal.user_id,
            "terms_version": payload.terms_version.strip(),
            "ip_address": ip_address,
        }
    )
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_id,
        action="lgpd.consent_recorded",
        resource_type="lgpd_consent",
        resource_id=str(consent["id"]),
        ip_address=ip_address,
        metadata={
            "consent_type": payload.consent_type,
            "terms_version": payload.terms_version,
        },
    )
    return consent


@router.get("/brands/{brand_id}/lgpd/export/{user_id}")
def export_subject_pii(
    brand_id: UUID,
    user_id: UUID,
    _aal2: AuthPrincipal = Depends(require_aal2),
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="lgpd_export")
    _ensure_brand_admin(brand_ctx)
    user = repo.get_user_profile(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=msg.LGPD_SUBJECT_NOT_FOUND,
        )
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_id,
        action="lgpd.pii_exported",
        resource_type="user_profile",
        resource_id=str(user_id),
    )
    return {
        "brand_profile_id": str(brand_id),
        "subject": {
            "id": str(user["id"]),
            "full_name": user["full_name"],
            "email": user["email"],
            "status": user["status"],
        },
        "consents": [
            c
            for c in repo.list_lgpd_consents(brand_id)
            if c.get("responsible_user_id") == user_id
        ],
        "preserved_audit_logs": True,
        "preserved_consolidated_billing": True,
    }


@router.post("/brands/{brand_id}/lgpd/anonymize/{user_id}")
def anonymize_subject_pii(
    brand_id: UUID,
    user_id: UUID,
    _aal2: AuthPrincipal = Depends(require_aal2),
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
    revoker: SessionRevoker = Depends(get_session_revoker),
) -> dict[str, Any]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="lgpd_anonymize")
    _ensure_brand_admin(brand_ctx)
    updated = repo.anonymize_user_pii(user_id, brand_id)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=msg.LGPD_SUBJECT_NOT_FOUND,
        )
    revoker.revoke(scope="USER", repo=repo, user_id=user_id)
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_id,
        action="lgpd.pii_anonymized",
        resource_type="user_profile",
        resource_id=str(user_id),
        metadata={"preserved_audit_logs": True, "preserved_consolidated_billing": True},
    )
    return {
        "anonymized": True,
        "user_id": str(user_id),
        "status": updated["status"],
        "preserved_audit_logs": True,
        "preserved_consolidated_billing": True,
    }


@router.post("/brands/{brand_id}/uploads/presign")
def presign_upload(
    brand_id: UUID,
    payload: PresignUploadRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="media_upload")
    _ensure_internal(brand_ctx)
    r2_key = build_brand_r2_key(brand_id, payload.retention_class, payload.filename)
    try:
        signed = generate_presigned_url(
            method="PUT",
            r2_key=r2_key,
            ttl_seconds=payload.ttl_seconds,
            content_type=payload.content_type,
            settings=settings,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.R2_TTL_OUT_OF_RANGE,
        ) from exc
    return {
        **signed,
        "retention_class": payload.retention_class,
        "retention_days": RETENTION_DAYS[payload.retention_class],
    }


@router.post("/brands/{brand_id}/uploads/presign-download")
def presign_download(
    brand_id: UUID,
    payload: PresignDownloadRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="media_download")
    _ensure_internal(brand_ctx)
    if not assert_r2_key_belongs_to_brand(payload.r2_key, brand_id):
        record_forbidden_audit(
            repo,
            brand_ctx.request,
            brand_ctx.principal,
            action="r2.cross_brand_key_denied",
            resource_type="media_asset",
            resource_id=payload.r2_key[:120],
            brand_profile_id=brand_id,
            reason="r2_key_brand_mismatch",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=msg.R2_CROSS_BRAND_KEY_DENIED,
        )
    try:
        return generate_presigned_url(
            method="GET",
            r2_key=payload.r2_key,
            ttl_seconds=payload.ttl_seconds,
            content_type=None,
            settings=settings,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.R2_TTL_OUT_OF_RANGE,
        ) from exc


@router.get("/brands/{brand_id}/integrations")
def list_integrations(
    brand_id: UUID,
    _aal2: AuthPrincipal = Depends(require_aal2),
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
    vault: TokenVault = Depends(get_token_vault),
) -> list[dict[str, Any]]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="brand_integration")
    _ensure_brand_admin(brand_ctx)
    return [_serialize_integration(row, vault) for row in repo.list_brand_integrations(brand_id)]


@router.post("/brands/{brand_id}/integrations", status_code=status.HTTP_201_CREATED)
def upsert_integration(
    brand_id: UUID,
    payload: IntegrationUpsertRequest,
    _aal2: AuthPrincipal = Depends(require_aal2),
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
    vault: TokenVault = Depends(get_token_vault),
) -> dict[str, Any]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="brand_integration")
    _ensure_brand_admin(brand_ctx)

    vault_ref: str | None = None
    if payload.oauth_token:
        vault_ref = vault.store_secret(
            f"{brand_id}/{payload.provider}",
            payload.oauth_token,
        )

    data: dict[str, Any] = {
        "brand_profile_id": brand_id,
        "provider": payload.provider,
        "access_mode": payload.access_mode,
        "scoped_folder_id": payload.scoped_folder_id.strip() if payload.scoped_folder_id else None,
        "token_expires_at": payload.token_expires_at,
        "created_by": brand_ctx.principal.user_id,
    }
    if vault_ref is not None:
        data["vault_secret_ref"] = vault_ref

    saved = repo.upsert_brand_integration(data)
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_id,
        action="integration.configured",
        resource_type="brand_integration",
        resource_id=payload.provider,
        metadata={
            "provider": payload.provider,
            "access_mode": payload.access_mode,
            "scoped_folder_id": saved.get("scoped_folder_id"),
            "has_vault_token": bool(vault_ref),
        },
    )
    return _serialize_integration(saved, vault)


@router.post("/brands/{brand_id}/integrations/{provider}/revoke")
def revoke_integration(
    brand_id: UUID,
    provider: str,
    _aal2: AuthPrincipal = Depends(require_aal2),
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
    vault: TokenVault = Depends(get_token_vault),
) -> dict[str, Any]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="brand_integration")
    _ensure_brand_admin(brand_ctx)
    normalized_provider = provider.strip().upper()
    existing = repo.get_brand_integration(brand_id, normalized_provider)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=msg.INTEGRATION_NOT_FOUND,
        )
    if existing.get("vault_secret_ref"):
        vault.revoke_secret(str(existing["vault_secret_ref"]))
    revoked = repo.revoke_brand_integration(brand_id, normalized_provider)
    assert revoked is not None
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_id,
        action="integration.revoked",
        resource_type="brand_integration",
        resource_id=normalized_provider,
    )
    return _serialize_integration(revoked, vault)


@router.post("/brands/{brand_id}/offboard")
def offboard_brand(
    brand_id: UUID,
    payload: BrandOffboardRequest,
    _aal2: AuthPrincipal = Depends(require_aal2),
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
    vault: TokenVault = Depends(get_token_vault),
    revoker: SessionRevoker = Depends(get_session_revoker),
) -> dict[str, Any]:
    """Golden Rule #8: clean offboarding preserving audit_logs and closed billing."""
    brand_ctx.assert_resource_brand(brand_id, resource_type="brand_profile")
    _ensure_brand_admin(brand_ctx)
    brand = repo.get_brand(brand_id)
    if not brand:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.BRAND_NOT_FOUND)
    if brand.get("status") == "OFFBOARDED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=msg.BRAND_ALREADY_OFFBOARDED,
        )

    cancelled_schedules = repo.cancel_future_schedules(brand_id)
    cancelled_jobs = repo.cancel_active_render_jobs(brand_id, reason="BRAND_OFFBOARDED")

    revoked_list = repo.revoke_all_brand_integrations(brand_id)
    for item in revoked_list:
        if item.get("vault_secret_ref"):
            vault.revoke_secret(str(item["vault_secret_ref"]))
            repo.revoke_brand_integration(brand_id, str(item["provider"]))

    revoker.revoke(scope="BRAND", repo=repo, brand_profile_id=brand_id)
    repo.update_brand(
        brand_id,
        {
            "status": "OFFBOARDED",
            "offboarded_at": datetime.now(UTC),
            "offboarded_by": brand_ctx.principal.user_id,
        },
    )

    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_id,
        action="brand.offboarded",
        resource_type="brand_profile",
        resource_id=str(brand_id),
        metadata={
            "reason": payload.reason,
            "cancelled_schedules": cancelled_schedules,
            "cancelled_jobs": cancelled_jobs,
            "revoked_integrations": len(revoked_list),
            "preserved_audit_logs": True,
            "preserved_consolidated_billing": True,
        },
    )
    return {
        "brand_profile_id": str(brand_id),
        "status": "OFFBOARDED",
        "cancelled_schedules": cancelled_schedules,
        "cancelled_jobs": cancelled_jobs,
        "revoked_integrations": len(revoked_list),
        "sessions_revoked": True,
        "preserved_audit_logs": True,
        "preserved_consolidated_billing": True,
    }
