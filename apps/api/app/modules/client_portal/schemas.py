"""Whitelist-only Pydantic v2 DTOs for the Client Portal (zero internal leaks)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ClientPortalBillingPeriodDTO(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: UUID
    brand_profile_id: UUID
    billing_month: str
    status: str
    closed_at: datetime | None = None
    total_client_price_cents: int


class ClientPortalBillingItemDTO(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: UUID
    billing_period_id: UUID
    brand_profile_id: UUID
    billing_month: str
    content_item_id: UUID
    series_id: UUID | None = None
    item_title: str
    item_format: str
    unit_price_cents: int
    created_at: datetime


class ClientPortalSeriesGroupDTO(BaseModel):
    model_config = ConfigDict(extra="ignore")

    series_id: str | None = None
    series_title: str
    total_client_price_cents: int
    items: list[ClientPortalBillingItemDTO]


class ClientPortalContentItemDTO(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: UUID
    brand_profile_id: UUID
    season_id: UUID | None = None
    episode_id: UUID | None = None
    format: str
    title: str
    caption_body: str
    status: str
    version: int
    editorial_approved_at: datetime | None = None
    final_approved_at: datetime | None = None
    published_at: datetime | None = None
    updated_at: datetime


class ClientPortalNotificationDTO(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: UUID
    brand_profile_id: UUID
    category: str
    title: str
    body: str
    quick_action_url: str | None = None
    read_at: datetime | None = None
    created_at: datetime
