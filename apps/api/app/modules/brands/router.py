"""Brand context verification routes."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.repository import PlatformRepository
from app.core.security import BrandContext, get_repository, require_brand_context
from app.core.user_messages import catalog as msg

router = APIRouter(prefix="/api/v1/brands", tags=["brands"])


@router.get("/current")
def get_current_brand_context(
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    brand = repo.get_brand(brand_ctx.brand_profile_id)
    if brand is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=msg.BRAND_NOT_FOUND,
        )
    return {
        "brand_profile_id": brand["id"],
        "organization_id": brand["organization_id"],
        "slug": brand["slug"],
        "display_name": brand["display_name"],
        "timezone": brand["timezone"],
        "strict_four_eyes": brand["strict_four_eyes"],
        "status": brand["status"],
        "role": brand_ctx.role,
    }


@router.get("/{brand_id}/context")
def get_target_brand_context(
    brand_id: UUID,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    brand_ctx.assert_resource_brand(brand_id, resource_type="brand_profile")
    brand = repo.get_brand(brand_id)
    if brand is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=msg.BRAND_NOT_FOUND,
        )
    return {
        "brand_profile_id": brand["id"],
        "organization_id": brand["organization_id"],
        "slug": brand["slug"],
        "display_name": brand["display_name"],
        "timezone": brand["timezone"],
        "strict_four_eyes": brand["strict_four_eyes"],
        "status": brand["status"],
        "role": brand_ctx.role,
    }
