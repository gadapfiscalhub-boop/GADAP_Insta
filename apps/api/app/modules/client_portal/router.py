"""Client Portal router backed exclusively by masked RPCs and whitelist DTOs."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.repository import PlatformRepository
from app.core.security import BrandContext, get_repository, require_brand_context
from app.core.user_messages import catalog as msg
from app.modules.billing.service import group_billing_items_by_series
from app.modules.client_portal.schemas import (
    ClientPortalBillingItemDTO,
    ClientPortalBillingPeriodDTO,
    ClientPortalContentItemDTO,
    ClientPortalNotificationDTO,
    ClientPortalSeriesGroupDTO,
)

router = APIRouter(prefix="/api/v1/portal", tags=["client-portal"])


@router.get("/overview")
def get_portal_overview(
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    brand = repo.get_brand(brand_ctx.brand_profile_id)
    content = [
        ClientPortalContentItemDTO.model_validate(row).model_dump()
        for row in repo.get_client_portal_content_items(brand_ctx.brand_profile_id)
    ]
    statements = [
        ClientPortalBillingPeriodDTO.model_validate(
            {**row, "billing_month": str(row["billing_month"])}
        ).model_dump()
        for row in repo.get_client_portal_billing_periods(brand_ctx.brand_profile_id)
    ]
    notifications = [
        ClientPortalNotificationDTO.model_validate(row).model_dump()
        for row in repo.get_client_portal_notifications(brand_ctx.brand_profile_id)
    ]
    return {
        "brand_name": str(brand.get("display_name") or "") if brand else "",
        "brand_timezone": str(brand.get("timezone") or "America/Sao_Paulo") if brand else "",
        "content_count": len(content),
        "content": content,
        "statements": statements,
        "notifications": notifications,
    }


@router.get("/content", response_model=list[ClientPortalContentItemDTO])
def list_portal_content(
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> list[ClientPortalContentItemDTO]:
    return [
        ClientPortalContentItemDTO.model_validate(row)
        for row in repo.get_client_portal_content_items(brand_ctx.brand_profile_id)
    ]


@router.get("/statements", response_model=list[ClientPortalBillingPeriodDTO])
def list_portal_statements(
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> list[ClientPortalBillingPeriodDTO]:
    return [
        ClientPortalBillingPeriodDTO.model_validate(
            {**row, "billing_month": str(row["billing_month"])}
        )
        for row in repo.get_client_portal_billing_periods(brand_ctx.brand_profile_id)
    ]


@router.get("/statements/{billing_month}")
def get_portal_statement_detail(
    billing_month: str,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    periods = repo.get_client_portal_billing_periods(brand_ctx.brand_profile_id)
    target = next((p for p in periods if str(p["billing_month"]) == billing_month), None)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=msg.BILLING_PERIOD_NOT_FOUND
        )
    safe_period = ClientPortalBillingPeriodDTO.model_validate(
        {**target, "billing_month": str(target["billing_month"])}
    )
    raw_items = repo.get_client_portal_billing_items(brand_ctx.brand_profile_id, billing_month)
    safe_items = [
        ClientPortalBillingItemDTO.model_validate(
            {**row, "billing_month": str(row["billing_month"])}
        ).model_dump()
        for row in raw_items
    ]
    seasons_by_id = {s["id"]: s for s in repo.list_seasons(brand_ctx.brand_profile_id)}
    raw_groups = group_billing_items_by_series(
        safe_items, seasons_by_id, include_internal_totals=False
    )
    safe_groups = [
        ClientPortalSeriesGroupDTO.model_validate(g).model_dump() for g in raw_groups
    ]
    return {"statement": safe_period.model_dump(), "series_groups": safe_groups}


@router.get("/notifications", response_model=list[ClientPortalNotificationDTO])
def list_portal_notifications(
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> list[ClientPortalNotificationDTO]:
    return [
        ClientPortalNotificationDTO.model_validate(row)
        for row in repo.get_client_portal_notifications(brand_ctx.brand_profile_id)
    ]
