"""Billing calculation engine: UTC->IANA month cutoff, snapshots & series grouping."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from app.core.repository import PlatformRepository, brand_local_month_iso


def resolve_effective_unit_price(
    pricing_rules: list[dict[str, Any]],
    item_format: str,
    local_date_iso: str,
) -> int:
    """Pick the latest pricing rule with `effective_from <= local_date_iso`."""
    candidates: list[tuple[str, int]] = []
    for rule in pricing_rules:
        if str(rule.get("format") or "") != item_format:
            continue
        eff = str(rule.get("effective_from") or "")
        if eff and eff <= local_date_iso:
            candidates.append((eff, int(rule.get("unit_price_cents", 0))))
    if not candidates:
        return 0
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    return candidates[0][1]


def group_billing_items_by_series(
    items: list[dict[str, Any]],
    seasons_by_id: dict[UUID, dict[str, Any]],
    *,
    include_internal_totals: bool,
) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for item in items:
        sid = item.get("series_id")
        group_key = str(sid) if sid else "standalone"
        season = seasons_by_id.get(sid) if sid else None
        if group_key not in groups:
            entry: dict[str, Any] = {
                "series_id": str(sid) if sid else None,
                "series_title": str(season["title"]) if season else "Avulsos",
                "total_client_price_cents": 0,
                "items": [],
            }
            if include_internal_totals:
                entry["total_internal_cost_cents"] = 0
                entry["total_token_cost_cents"] = 0
                entry["total_margin_cents"] = 0
            groups[group_key] = entry

        group = groups[group_key]
        group["items"].append(item)
        group["total_client_price_cents"] += int(item.get("unit_price_cents", 0))
        if include_internal_totals:
            group["total_internal_cost_cents"] += int(item.get("internal_cost_cents", 0))
            group["total_token_cost_cents"] += int(item.get("token_cost_cents", 0))
            group["total_margin_cents"] += int(item.get("margin_cents", 0))

    ordered = list(groups.values())
    ordered.sort(key=lambda g: (g["series_id"] is None, g["series_title"]))
    return ordered


def estimate_brand_billing_month(
    repo: PlatformRepository,
    *,
    brand_profile_id: UUID,
    billing_month: str,
    actor_user_id: UUID,
) -> dict[str, Any]:
    """Compute or refresh ESTIMATED billing period in the brand's local timezone."""
    del actor_user_id
    existing = repo.get_billing_period_by_month(brand_profile_id, billing_month)
    if existing is not None and existing["status"] == "CONSOLIDATED":
        raise PermissionError("consolidated_period_immutable")

    brand = repo.get_brand(brand_profile_id)
    tz_name = str(brand.get("timezone") or "America/Sao_Paulo") if brand else "America/Sao_Paulo"
    pricing_rules = repo.list_pricing_rules(brand_profile_id)
    content_items = repo.list_content_items(brand_profile_id)
    seasons_by_id = {s["id"]: s for s in repo.list_seasons(brand_profile_id)}

    period = existing or repo.create_billing_period(
        {
            "brand_profile_id": brand_profile_id,
            "billing_month": billing_month,
            "status": "ESTIMATED",
        }
    )

    eligible_statuses = {"PUBLISHED", "FAILED_FALLBACK"}
    for item in content_items:
        if bool(item.get("is_archived", False)):
            continue
        if item.get("status") not in eligible_statuses:
            continue

        ref_ts = item.get("published_at") or item.get("updated_at")
        if not isinstance(ref_ts, datetime):
            continue
        ref_utc = ref_ts.replace(tzinfo=UTC) if ref_ts.tzinfo is None else ref_ts.astimezone(UTC)
        # Golden Rule #7: convert UTC to brand IANA timezone before monthly cutoff
        item_local_month = brand_local_month_iso(ref_utc, tz_name)
        if item_local_month != billing_month:
            continue

        local_date_iso = ref_utc.astimezone(ZoneInfo(tz_name)).date().isoformat()
        unit_price = resolve_effective_unit_price(
            pricing_rules, str(item["format"]), local_date_iso
        )
        jobs = repo.list_render_jobs_for_item(item["id"])
        render_cost = sum(int(j.get("internal_cost_cents", 0)) for j in jobs)
        runs = repo.list_agent_runs(item["id"])
        token_cost = sum(int(r.get("internal_cost_cents", 0)) for r in runs)

        repo.upsert_billing_item(
            {
                "billing_period_id": period["id"],
                "brand_profile_id": brand_profile_id,
                "billing_month": billing_month,
                "content_item_id": item["id"],
                "series_id": item.get("season_id"),
                "item_title": item["title"],
                "item_format": item["format"],
                "unit_price_cents": unit_price,
                "internal_cost_cents": render_cost,
                "token_cost_cents": token_cost,
                "frozen_snapshot": {
                    "brand_timezone": tz_name,
                    "local_reference_date": local_date_iso,
                    "unit_price_cents": unit_price,
                    "render_cost_cents": render_cost,
                    "token_cost_cents": token_cost,
                    "content_version": int(item.get("version", 1)),
                },
            }
        )

    refreshed = repo.get_billing_period(period["id"])
    assert refreshed is not None
    items = repo.list_billing_items(brand_profile_id, billing_month)
    groups = group_billing_items_by_series(
        items, seasons_by_id, include_internal_totals=True
    )
    return {"period": refreshed, "series_groups": groups}
