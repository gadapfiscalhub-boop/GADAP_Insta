"""Public Brazilian APIs routes (cached + silent manual fallback)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

from app.core.security import BRAND_HEADER_NAME, AuthPrincipal, get_current_principal
from app.core.user_messages import catalog as msg
from app.modules.public_apis.service import PublicApiService

router = APIRouter(prefix="/api/v1/public-data", tags=["public-data"])


def get_public_api_service(request: Request) -> PublicApiService:
    return request.app.state.public_api_service


def _optional_brand_uuid(raw: str | None) -> UUID | None:
    if not raw:
        return None
    try:
        return UUID(raw.strip())
    except ValueError:
        return None


@router.get("/cnpj/{cnpj}")
def lookup_cnpj(
    cnpj: str,
    x_brand_profile_id: str | None = Header(default=None, alias=BRAND_HEADER_NAME),
    _principal: AuthPrincipal = Depends(get_current_principal),
    service: PublicApiService = Depends(get_public_api_service),
) -> dict[str, Any]:
    try:
        return service.lookup_cnpj(
            cnpj, brand_profile_id=_optional_brand_uuid(x_brand_profile_id)
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.PUBLIC_CNPJ_INVALID,
        ) from exc


@router.get("/cep/{cep}")
def lookup_cep(
    cep: str,
    x_brand_profile_id: str | None = Header(default=None, alias=BRAND_HEADER_NAME),
    _principal: AuthPrincipal = Depends(get_current_principal),
    service: PublicApiService = Depends(get_public_api_service),
) -> dict[str, Any]:
    try:
        return service.lookup_cep(
            cep, brand_profile_id=_optional_brand_uuid(x_brand_profile_id)
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.PUBLIC_CEP_INVALID,
        ) from exc


@router.get("/holidays/{year}")
def list_holidays(
    year: int,
    x_brand_profile_id: str | None = Header(default=None, alias=BRAND_HEADER_NAME),
    _principal: AuthPrincipal = Depends(get_current_principal),
    service: PublicApiService = Depends(get_public_api_service),
) -> dict[str, Any]:
    bounded = max(2000, min(year, 2100))
    return service.list_holidays(
        bounded, brand_profile_id=_optional_brand_uuid(x_brand_profile_id)
    )


@router.get("/banks")
def list_banks(
    x_brand_profile_id: str | None = Header(default=None, alias=BRAND_HEADER_NAME),
    _principal: AuthPrincipal = Depends(get_current_principal),
    service: PublicApiService = Depends(get_public_api_service),
) -> dict[str, Any]:
    return service.list_banks(brand_profile_id=_optional_brand_uuid(x_brand_profile_id))


@router.get("/ibge/states")
def list_ibge_states(
    x_brand_profile_id: str | None = Header(default=None, alias=BRAND_HEADER_NAME),
    _principal: AuthPrincipal = Depends(get_current_principal),
    service: PublicApiService = Depends(get_public_api_service),
) -> dict[str, Any]:
    return service.list_ibge_states(brand_profile_id=_optional_brand_uuid(x_brand_profile_id))


@router.get("/ibge/states/{uf}/cities")
def list_ibge_cities(
    uf: str,
    x_brand_profile_id: str | None = Header(default=None, alias=BRAND_HEADER_NAME),
    _principal: AuthPrincipal = Depends(get_current_principal),
    service: PublicApiService = Depends(get_public_api_service),
) -> dict[str, Any]:
    try:
        return service.list_ibge_cities(
            uf, brand_profile_id=_optional_brand_uuid(x_brand_profile_id)
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.PUBLIC_UF_INVALID,
        ) from exc
