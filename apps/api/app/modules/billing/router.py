"""Billing & Statements router (strictly FINANCEIRO / ADMIN_MASTER / SUPER_ADMIN + aal2)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.repository import PlatformRepository
from app.core.security import (
    BrandContext,
    get_repository,
    record_forbidden_audit,
    require_aal2,
    require_brand_context,
)
from app.core.user_messages import catalog as msg
from app.modules.billing.schemas import ConsolidateBillingRequest, EstimateBillingRequest
from app.modules.billing.service import (
    estimate_brand_billing_month,
    group_billing_items_by_series,
)

router = APIRouter(
    prefix="/api/v1/billing",
    tags=["billing"],
    dependencies=[Depends(require_aal2)],
)

ALLOWED_BILLING_ROLES = frozenset({"FINANCEIRO", "ADMIN_MASTER"})


def _ensure_finance_or_admin(brand_ctx: BrandContext, action: str) -> None:
    if brand_ctx.principal.is_super_admin or brand_ctx.role in ALLOWED_BILLING_ROLES:
        return
    record_forbidden_audit(
        brand_ctx.repo,
        brand_ctx.request,
        brand_ctx.principal,
        action=action,
        resource_type="billing",
        brand_profile_id=brand_ctx.brand_profile_id,
        reason="billing_role_required",
    )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=msg.BILLING_ROLE_REQUIRED,
    )


@router.get("/periods", dependencies=[Depends(require_aal2)])
def list_billing_periods(
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    _ensure_finance_or_admin(brand_ctx, "billing.list_denied")
    return repo.list_billing_periods(brand_ctx.brand_profile_id)


@router.post("/periods/estimate", dependencies=[Depends(require_aal2)])
def estimate_billing_period(
    payload: EstimateBillingRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_finance_or_admin(brand_ctx, "billing.estimate_denied")
    month_iso = payload.billing_month.isoformat()
    try:
        result = estimate_brand_billing_month(
            repo,
            brand_profile_id=brand_ctx.brand_profile_id,
            billing_month=month_iso,
            actor_user_id=brand_ctx.principal.user_id,
        )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=msg.BILLING_PERIOD_CONSOLIDATED_IMMUTABLE,
        ) from exc

    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_ctx.brand_profile_id,
        action="billing.period_estimated",
        resource_type="billing_period",
        resource_id=str(result["period"]["id"]),
        metadata={"billing_month": month_iso},
    )
    return result


@router.get("/periods/{period_id}", dependencies=[Depends(require_aal2)])
def get_billing_period_detail(
    period_id: UUID,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_finance_or_admin(brand_ctx, "billing.detail_denied")
    period = repo.get_billing_period(period_id)
    if period is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=msg.BILLING_PERIOD_NOT_FOUND
        )
    brand_ctx.assert_resource_brand(period["brand_profile_id"], resource_type="billing_period")
    items = repo.list_billing_items(brand_ctx.brand_profile_id, str(period["billing_month"]))
    seasons_by_id = {s["id"]: s for s in repo.list_seasons(brand_ctx.brand_profile_id)}
    groups = group_billing_items_by_series(
        items, seasons_by_id, include_internal_totals=True
    )
    return {"period": period, "series_groups": groups}


@router.post("/periods/{period_id}/consolidate", dependencies=[Depends(require_aal2)])
def consolidate_billing_period(
    period_id: UUID,
    payload: ConsolidateBillingRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_finance_or_admin(brand_ctx, "billing.consolidate_denied")
    period = repo.get_billing_period(period_id)
    if period is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=msg.BILLING_PERIOD_NOT_FOUND
        )
    brand_ctx.assert_resource_brand(period["brand_profile_id"], resource_type="billing_period")
    try:
        consolidated = repo.consolidate_billing_period(
            period_id, brand_ctx.principal.user_id
        )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=msg.BILLING_PERIOD_CONSOLIDATED_IMMUTABLE,
        ) from exc
    assert consolidated is not None

    if payload.notify_client:
        repo.create_notification(
            {
                "brand_profile_id": brand_ctx.brand_profile_id,
                "category": "BILLING",
                "title": msg.BILLING_CONSOLIDATED_CLIENT_TITLE,
                "body": msg.BILLING_CONSOLIDATED_CLIENT_BODY,
                "quick_action_url": "/portal",
                "client_visible": True,
            }
        )

    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_ctx.brand_profile_id,
        action="billing.period_consolidated",
        resource_type="billing_period",
        resource_id=str(period_id),
        metadata={"billing_month": str(consolidated["billing_month"])},
    )
    return consolidated
