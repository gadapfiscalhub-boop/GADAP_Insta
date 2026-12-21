"""Tests for Publication Calendar rules, Meta prod guard, `.ZIP` fallback & health alerts."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from app.core.repository import InMemoryPlatformRepository
from fastapi.testclient import TestClient


def _seed_calendar_brand(
    repo: InMemoryPlatformRepository,
    make_jwt: Any,
    *,
    strict_four_eyes: bool = True,
) -> tuple[UUID, UUID, UUID, dict[str, str], dict[str, str]]:
    org = repo.create_organization(
        {
            "legal_name": "Agência Calendar LTDA",
            "trade_name": "Calendar",
            "cnpj": "11222333000181",
        }
    )
    brand = repo.create_brand(
        {
            "organization_id": org["id"],
            "display_name": "Marca Calendário",
            "slug": f"marca-cal-{str(uuid4())[:6]}",
            "timezone": "America/Sao_Paulo",
            "strict_four_eyes": strict_four_eyes,
        }
    )
    u_ed = uuid4()
    u_fn = uuid4()
    repo.upsert_user_profile(
        user_id=u_ed, full_name="Revisor", email=f"ed_{str(u_ed)[:6]}@example.com"
    )
    repo.upsert_user_profile(
        user_id=u_fn, full_name="Aprovador", email=f"fn_{str(u_fn)[:6]}@example.com"
    )
    repo.upsert_brand_membership(
        brand_profile_id=brand["id"], user_id=u_ed, role="APROVADOR_EDITORIAL"
    )
    repo.upsert_brand_membership(
        brand_profile_id=brand["id"], user_id=u_fn, role="ADMIN_MASTER"
    )
    # Seed national holiday cache so offline tests never hit BrasilAPI
    repo.set_api_cache(
        cache_key="brasilapi:holidays:2026",
        provider="BRASILAPI",
        payload=[{"date": "2026-12-25", "name": "Natal", "type": "national"}],
        ttl_seconds=86400,
    )
    tok_ed = make_jwt(u_ed, aal="aal2")
    tok_fn = make_jwt(u_fn, aal="aal2")
    hdr_ed = {"Authorization": f"Bearer {tok_ed}", "X-Brand-Profile-Id": str(brand["id"])}
    hdr_fn = {"Authorization": f"Bearer {tok_fn}", "X-Brand-Profile-Id": str(brand["id"])}
    return brand["id"], u_ed, u_fn, hdr_ed, hdr_fn


def _create_approved_item(
    client: TestClient,
    hdr_ed: dict[str, str],
    hdr_fn: dict[str, str],
    *,
    fmt: str = "REEL",
    title: str = "Peça Aprovada",
) -> dict[str, Any]:
    created = client.post(
        "/api/v1/studio/items",
        headers=hdr_ed,
        json={"format": fmt, "title": title, "script_body": "Roteiro", "caption_body": "Legenda"},
    )
    assert created.status_code == 201
    item = created.json()
    sub = client.post(
        f"/api/v1/studio/items/{item['id']}/submit-editorial",
        headers=hdr_ed,
        json={"expected_version": item["version"]},
    )
    assert sub.status_code == 200
    ed = client.post(
        f"/api/v1/studio/items/{item['id']}/approve-editorial",
        headers=hdr_ed,
        json={"expected_version": sub.json()["version"]},
    )
    assert ed.status_code == 200
    fn = client.post(
        f"/api/v1/studio/items/{item['id']}/approve-final",
        headers=hdr_fn,
        json={"expected_version": ed.json()["version"]},
    )
    assert fn.status_code == 200
    return dict(fn.json())


def test_calendar_interval_quiet_hours_holiday_and_rollover(
    client: TestClient, repo: InMemoryPlatformRepository, make_jwt: Any
) -> None:
    _brand_id, _u_ed, _u_fn, hdr_ed, hdr_fn = _seed_calendar_brand(repo, make_jwt)
    reel1 = _create_approved_item(client, hdr_ed, hdr_fn, fmt="REEL", title="Reel 1")
    reel2 = _create_approved_item(client, hdr_ed, hdr_fn, fmt="REEL", title="Reel 2")
    story1 = _create_approved_item(client, hdr_ed, hdr_fn, fmt="STORY", title="Story 1")

    # 1. Holiday + day rollover: 2026-12-26T01:00Z == 2026-12-25T22:00-03:00 (quiet hours + Natal)
    quiet_resp = client.post(
        "/api/v1/calendar/schedules",
        headers=hdr_fn,
        json={"content_item_id": reel1["id"], "scheduled_at_utc": "2026-12-26T01:00:00Z"},
    )
    assert quiet_resp.status_code == 400

    ok_resp = client.post(
        "/api/v1/calendar/schedules",
        headers=hdr_fn,
        json={
            "content_item_id": reel1["id"],
            "scheduled_at_utc": "2026-12-26T01:00:00Z",
            "acknowledge_quiet_hours": True,
        },
    )
    assert ok_resp.status_code == 201
    sched = ok_resp.json()
    assert sched["day_rollover"] is True
    assert sched["local_date"] == "2026-12-25"
    assert sched["utc_date"] == "2026-12-26"
    assert sched["holiday_name"] == "Natal"
    assert len(sched["warnings"]) == 3

    # 2. 3-hour feed interval conflict blocked (409)
    conflict_resp = client.post(
        "/api/v1/calendar/schedules",
        headers=hdr_fn,
        json={
            "content_item_id": reel2["id"],
            "scheduled_at_utc": "2026-12-26T02:30:00Z",
            "acknowledge_quiet_hours": True,
        },
    )
    assert conflict_resp.status_code == 409

    # 3. STORY is exempt from 3-hour feed interval
    story_resp = client.post(
        "/api/v1/calendar/schedules",
        headers=hdr_fn,
        json={
            "content_item_id": story1["id"],
            "scheduled_at_utc": "2026-12-26T02:30:00Z",
            "acknowledge_quiet_hours": True,
        },
    )
    assert story_resp.status_code == 201


def test_meta_non_prod_block_fallback_zip_sanitization_and_health_alerts(
    client: TestClient, repo: InMemoryPlatformRepository, make_jwt: Any
) -> None:
    brand_id, _u_ed, _u_fn, hdr_ed, hdr_fn = _seed_calendar_brand(repo, make_jwt)
    reel = _create_approved_item(client, hdr_ed, hdr_fn, fmt="REEL", title="Reel Fallback")
    sched_resp = client.post(
        "/api/v1/calendar/schedules",
        headers=hdr_fn,
        json={
            "content_item_id": reel["id"],
            "scheduled_at_utc": "2026-12-22T15:00:00Z",
        },
    )
    assert sched_resp.status_code == 201
    sched_id = sched_resp.json()["id"]

    # Non-production publish-now is strictly blocked (403)
    pub_resp = client.post(
        f"/api/v1/calendar/schedules/{sched_id}/publish-now",
        headers=hdr_fn,
    )
    assert pub_resp.status_code == 403

    # Manual fallback `.ZIP` creates sanitized public manifest
    fb_resp = client.post(
        f"/api/v1/calendar/schedules/{sched_id}/trigger-fallback",
        headers=hdr_fn,
        json={"force_manual": True},
    )
    assert fb_resp.status_code == 200
    assert fb_resp.json()["schedule"]["status"] == "FAILED_FALLBACK"
    assert fb_resp.json()["fallback_asset"]["retention_class"] == "FINAL_PACKAGE_24M"

    pkg_resp = client.get(
        f"/api/v1/calendar/schedules/{sched_id}/fallback-package",
        headers=hdr_ed,
    )
    assert pkg_resp.status_code == 200
    manifest = pkg_resp.json()["public_manifest"]
    for forbidden in ("prompt_text", "style_sheet_json", "internal_cost_cents", "technical_logs"):
        assert forbidden not in manifest

    # Render job cancel endpoint works
    preview = client.post(
        f"/api/v1/studio/items/{reel['id']}/preview",
        headers=hdr_ed,
        json={},
    )
    assert preview.status_code == 201
    cancel_job = client.post(
        f"/api/v1/studio/render-jobs/{preview.json()['id']}/cancel",
        headers=hdr_ed,
    )
    assert cancel_job.status_code == 200
    assert cancel_job.json()["status"] == "CANCELLED"

    # Proactive health alerts: Meta token <= 7d + stale worker > 10m + public API >= 3 failures
    repo.upsert_brand_integration(
        {
            "brand_profile_id": brand_id,
            "provider": "META_GRAPH",
            "access_mode": "PUBLISH",
            "vault_secret_ref": "vault://meta/test",
            "token_expires_at": datetime.now(UTC) + timedelta(days=5),
        }
    )
    repo.health_heartbeats["ffmpeg_worker"] = {
        "service_name": "ffmpeg_worker",
        "last_heartbeat_at": datetime.now(UTC) - timedelta(minutes=15),
        "consecutive_failures": 0,
        "last_error": None,
        "updated_at": datetime.now(UTC),
    }
    repo.health_heartbeats["public_api:BRASILAPI"] = {
        "service_name": "public_api:BRASILAPI",
        "last_heartbeat_at": datetime.now(UTC),
        "consecutive_failures": 3,
        "last_error": "timeout",
        "updated_at": datetime.now(UTC),
    }
    alerts_resp = client.get("/api/v1/calendar/health-alerts", headers=hdr_ed)
    assert alerts_resp.status_code == 200
    codes = {a["code"] for a in alerts_resp.json()}
    assert "meta_token_7d" in codes
    assert "worker_heartbeat_stale" in codes
    assert "public_api_degraded:BRASILAPI" in codes
