"""Strict DTO schemas for Clients & Brands (`extra='forbid'`)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class BrandSettingsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=2, max_length=160)
    industry_segment: str | None = Field(default=None, max_length=120)
    timezone: str | None = Field(default=None, min_length=3, max_length=64)
    strict_four_eyes: bool | None = None
    daily_feed_post_limit: int | None = Field(default=None, ge=1, le=20)
    min_feed_interval_hours: int | None = Field(default=None, ge=1, le=24)
    monthly_render_cap: int | None = Field(default=None, ge=0, le=100_000)
    monthly_revision_cap: int | None = Field(default=None, ge=0, le=100_000)

    @field_validator("timezone")
    @classmethod
    def validate_iana_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        try:
            ZoneInfo(cleaned)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Fuso horário IANA inválido.") from exc
        return cleaned


class PricingRuleUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["REEL", "CAROUSEL", "IMAGE", "STORY"]
    unit_price_cents: int = Field(ge=0, le=100_000_000)
    effective_from: date


class BudgetConsumeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["PAID_RENDER", "REVISION"]
    event_utc: datetime | None = None


class LgpdConsentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent_type: Literal["IMAGE", "VOICE", "IMAGE_AND_VOICE"]
    responsible_name: str = Field(min_length=2, max_length=160)
    terms_version: str = Field(min_length=1, max_length=40)


class PresignUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=200)
    content_type: str = Field(default="application/octet-stream", min_length=3, max_length=120)
    retention_class: Literal["PREVIEW_30D", "RAW_INPUT_90D_POST_PUB", "FINAL_PACKAGE_24M"]
    ttl_seconds: int = Field(default=600, ge=300, le=900)


class PresignDownloadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    r2_key: str = Field(min_length=5, max_length=500)
    ttl_seconds: int = Field(default=600, ge=300, le=900)


class IntegrationUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["META_GRAPH", "GOOGLE_DRIVE", "ONEDRIVE"]
    access_mode: Literal["READ_ONLY", "PUBLISH"]
    scoped_folder_id: str | None = Field(default=None, max_length=256)
    oauth_token: str | None = Field(default=None, max_length=2048)
    token_expires_at: datetime | None = None

    @model_validator(mode="after")
    def validate_read_only_connectors(self) -> IntegrationUpsertRequest:
        if self.provider in ("GOOGLE_DRIVE", "ONEDRIVE"):
            if self.access_mode != "READ_ONLY":
                raise ValueError(
                    "Google Drive e OneDrive operam exclusivamente em modo somente leitura."
                )
            if not (self.scoped_folder_id and self.scoped_folder_id.strip()):
                raise ValueError(
                    "Informe o identificador da pasta da marca para restringir o conector."
                )
        return self


class BrandOffboardRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=400)
