"""Strict DTO schemas for Studio & Style Sheets (`extra='forbid'`)."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.studio.style_sheet import StyleSheetDocument

ContentFormat = Literal["REEL", "CAROUSEL", "IMAGE", "STORY"]
AgentCode = Literal["AG-01", "AG-02", "AG-03", "AG-04", "QA-02", "QA-03"]


class StyleSheetCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=140)
    style_sheet: StyleSheetDocument = Field(default_factory=StyleSheetDocument)
    reference_media_keys: list[str] = Field(default_factory=list, max_length=5)


class StyleSheetUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    name: str | None = Field(default=None, min_length=2, max_length=140)
    style_sheet: StyleSheetDocument | None = None
    reference_media_keys: list[str] | None = Field(default=None, max_length=5)
    is_active: bool | None = None


class ContentItemCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: ContentFormat
    title: str = Field(min_length=2, max_length=200)
    script_body: str = Field(default="", max_length=15000)
    caption_body: str = Field(default="", max_length=4000)
    crop_safe_zone_config: dict[str, Any] = Field(default_factory=dict)
    style_sheet_id: UUID | None = None
    season_id: UUID | None = None
    episode_id: UUID | None = None
    requires_voice_or_image_consent: bool = False


class ContentItemUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    format: ContentFormat | None = None
    title: str | None = Field(default=None, min_length=2, max_length=200)
    script_body: str | None = Field(default=None, max_length=15000)
    caption_body: str | None = Field(default=None, max_length=4000)
    crop_safe_zone_config: dict[str, Any] | None = None
    style_sheet_id: UUID | None = None
    requires_voice_or_image_consent: bool | None = None


class ContentRejectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=3, max_length=600)


class ContentActionVersionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)


class AgentRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_code: AgentCode
    notes: str = Field(default="", max_length=1000)


class PreviewRenderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: str = Field(default="", max_length=500)


class FinalRenderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: str = Field(default="", max_length=500)
