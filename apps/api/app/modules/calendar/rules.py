"""Calendar scheduling rules: timezone rollover, 3h feed spacing, quiet hours & holidays."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

FEED_FORMATS: frozenset[str] = frozenset({"REEL", "CAROUSEL", "IMAGE"})
MIN_FEED_INTERVAL_MINUTES = 180  # 3 hours minimum spacing in feed


@dataclass(frozen=True)
class ScheduleWindowCheck:
    scheduled_at_utc: datetime
    local_iso: str
    local_date: str
    local_month: str
    utc_date: str
    day_rollover: bool
    is_quiet_hours: bool
    holiday_name: str | None


def compute_local_window(
    scheduled_at_utc: datetime,
    brand_timezone: str,
    holidays: list[dict[str, Any]] | None = None,
) -> ScheduleWindowCheck:
    utc_dt = (
        scheduled_at_utc.replace(tzinfo=UTC)
        if scheduled_at_utc.tzinfo is None
        else scheduled_at_utc.astimezone(UTC)
    )
    local_dt = utc_dt.astimezone(ZoneInfo(brand_timezone))
    local_date = local_dt.date().isoformat()
    utc_date = utc_dt.date().isoformat()
    local_month = local_dt.replace(day=1).date().isoformat()

    # Quiet hours: 22:00 <= local hour OR local hour < 07:00
    is_quiet = local_dt.hour >= 22 or local_dt.hour < 7

    holiday_name: str | None = None
    for entry in holidays or []:
        if str(entry.get("date") or "") == local_date:
            holiday_name = str(entry.get("name") or "Feriado nacional")
            break

    return ScheduleWindowCheck(
        scheduled_at_utc=utc_dt,
        local_iso=local_dt.isoformat(),
        local_date=local_date,
        local_month=local_month,
        utc_date=utc_date,
        day_rollover=local_date != utc_date,
        is_quiet_hours=is_quiet,
        holiday_name=holiday_name,
    )


def has_feed_interval_conflict(
    *,
    candidate_utc: datetime,
    candidate_format: str,
    existing_schedules: list[dict[str, Any]],
    item_format_lookup: dict[Any, str],
) -> bool:
    """Enforce >= 3h spacing among active feed items (STORY exempt)."""
    if candidate_format not in FEED_FORMATS:
        return False
    min_delta = timedelta(minutes=MIN_FEED_INTERVAL_MINUTES)
    for sched in existing_schedules:
        if sched.get("status") not in ("SCHEDULED", "PUBLISHING", "PUBLISHED"):
            continue
        other_fmt = item_format_lookup.get(sched.get("content_item_id"), "")
        if other_fmt not in FEED_FORMATS:
            continue
        other_utc = sched.get("scheduled_at_utc")
        if not isinstance(other_utc, datetime):
            continue
        norm_other = other_utc.replace(tzinfo=UTC) if other_utc.tzinfo is None else other_utc
        norm_cand = (
            candidate_utc.replace(tzinfo=UTC) if candidate_utc.tzinfo is None else candidate_utc
        )
        if abs(norm_cand - norm_other) < min_delta:
            return True
    return False


def build_sanitized_fallback_manifest(
    *,
    title: str,
    content_format: str,
    caption_body: str,
    scheduled_at_utc: datetime,
    brand_timezone: str,
    idempotency_key: str,
) -> tuple[dict[str, Any], bytes, str]:
    """Build whitelist-only public manifest + in-memory `.ZIP` bytes & SHA-256."""
    manifest: dict[str, Any] = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "title": title,
        "format": content_format,
        "caption": caption_body,
        "scheduled_at_utc": scheduled_at_utc.isoformat(),
        "brand_timezone": brand_timezone,
        "reference_key": idempotency_key,
        "instructions": (
            "Publicação manual sugerida: utilize a mídia final e a legenda incluída neste pacote "
            "para publicar no horário previsto da marca."
        ),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("legenda.txt", caption_body)
        zf.writestr(
            "manifesto_publico.json",
            json.dumps(manifest, indent=2, ensure_ascii=False),
        )
    zip_bytes = buf.getvalue()
    sha256 = hashlib.sha256(zip_bytes).hexdigest()
    return manifest, zip_bytes, sha256
