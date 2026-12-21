"""Validated `style_sheet.json` schema & canonical SHA-256 hash helper."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


class StylePalette(BaseModel):
    model_config = ConfigDict(extra="forbid")

    primary: str = "#0F172A"
    secondary: str = "#0F766E"
    accent: str = "#F59E0B"
    background: str = "#FFFFFF"
    caption_text: str = "#FFFFFF"
    caption_highlight: str = "#FDE047"

    @field_validator("*")
    @classmethod
    def validate_hex(cls, value: str) -> str:
        if not HEX_COLOR_RE.match(value):
            raise ValueError("Cores da folha de estilo devem estar em hexadecimal (#RRGGBB).")
        return value.upper()


class StyleTypography(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headline_font: str = Field(default="Inter", min_length=2, max_length=80)
    body_font: str = Field(default="Inter", min_length=2, max_length=80)
    caption_font_size_px: int = Field(default=54, ge=24, le=120)
    uppercase_captions: bool = True


class SafeZone916(BaseModel):
    model_config = ConfigDict(extra="forbid")

    top_px: int = Field(default=220, ge=0, le=600)
    bottom_px: int = Field(default=320, ge=0, le=700)
    left_px: int = Field(default=64, ge=0, le=240)
    right_px: int = Field(default=120, ge=0, le=260)


class StyleSheetDocument(BaseModel):
    """Canonical style blueprint directing programmatic Reel rendering."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"
    aspect_ratio: Literal["9:16", "4:5", "1:1"] = "9:16"
    target_fps: int = Field(default=30, ge=24, le=60)
    palette: StylePalette = Field(default_factory=StylePalette)
    typography: StyleTypography = Field(default_factory=StyleTypography)
    safe_zone: SafeZone916 = Field(default_factory=SafeZone916)
    pacing: Literal["CALM", "DYNAMIC", "FAST"] = "DYNAMIC"
    transition_style: Literal["CUT", "CROSSFADE", "SLIDE"] = "CROSSFADE"
    tts_voice: str = Field(default="pt-BR-FranciscaNeural", min_length=4, max_length=80)
    audio_fallback_mode: Literal["UPLOADED_RAW", "LOCAL_OFFLINE_TTS", "SILENT_CAPTIONS"] = (
        "UPLOADED_RAW"
    )
    brand_overlay_position: Literal["TOP_LEFT", "TOP_RIGHT", "BOTTOM_CENTER"] = "TOP_LEFT"
    reference_notes: str = Field(default="", max_length=2000)


def compute_style_sheet_hash(doc: StyleSheetDocument) -> str:
    canonical = json.dumps(doc.model_dump(), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_content_snapshot_hash(item: dict[str, object]) -> str:
    """Deterministic SHA-256 binding editorial content AND style_sheet_hash."""
    payload = {
        "brand_profile_id": str(item.get("brand_profile_id") or ""),
        "format": str(item.get("format") or ""),
        "title": str(item.get("title") or ""),
        "script_body": str(item.get("script_body") or ""),
        "caption_body": str(item.get("caption_body") or ""),
        "crop_safe_zone_config": item.get("crop_safe_zone_config") or {},
        "style_sheet_id": str(item.get("style_sheet_id") or ""),
        "style_sheet_hash": str(item.get("style_sheet_hash") or ""),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
