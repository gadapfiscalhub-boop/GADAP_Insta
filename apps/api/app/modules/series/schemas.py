"""Strict DTO schemas for Seasons & Episodes (`extra='forbid'`)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class SeasonCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=180)
    season_number: int = Field(default=1, ge=1)
    bible_markdown: str = Field(default="", max_length=20000)
    anchored_visual_refs: list[dict[str, Any]] = Field(default_factory=list)


class SeasonUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=2, max_length=180)
    bible_markdown: str | None = Field(default=None, max_length=20000)
    anchored_visual_refs: list[dict[str, Any]] | None = None
    status: Literal["ACTIVE", "COMPLETED", "ARCHIVED"] | None = None


class EpisodeCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    episode_number: int = Field(ge=1)
    title: str = Field(min_length=2, max_length=180)
    recap_text: str = Field(default="", max_length=4000)
    cliffhanger_text: str = Field(default="", max_length=4000)
    chained_publish_order: int | None = Field(default=None, ge=1)


class EpisodeUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=2, max_length=180)
    recap_text: str | None = Field(default=None, max_length=4000)
    cliffhanger_text: str | None = Field(default=None, max_length=4000)
    chained_publish_order: int | None = Field(default=None, ge=1)
