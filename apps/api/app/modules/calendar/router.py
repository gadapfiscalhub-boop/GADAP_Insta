"""Calendar router: UTC scheduling, 3h spacing, quiet hours, Meta guard & `.ZIP` fallback."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.core.config import Settings
from app.core.repository import PlatformRepository
from app.core.security import (
    BrandContext,
    get_repository,
    get_settings,
    record_forbidden_audit,
    require_aal2,
    require_brand_context,
)
from app.core.user_messages import catalog as msg
from app.modules.calendar.rules import (
    build_sanitized_fallback_manifest,
    compute_local_window,
    has_feed_interval_conflict,
)
from app.modules.calendar.schemas import (
    FallbackTriggerRequest,
    ScheduleCancelRequest,
    ScheduleCreateRequest,
)
from app.modules.public_apis.service import PublicApiService

router = APIRouter(prefix="/api/v1/calendar", tags=["calendar"])


def _ensure_internal(brand_ctx: BrandContext) -> None:
    if brand_ctx.role == "CLIENTE_PORTAL":
        record_forbidden_audit(
            brand_ctx.repo,
            brand_ctx.request,
            brand_ctx.principal,
            action="calendar.client_portal_denied",
            resource_type="calendar",
            brand_profile_id=brand_ctx.brand_profile_id,
            reason="client_portal_forbidden",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=msg.CLIENT_PORTAL_FORBIDDEN,
        )


def _has_active_lgpd(repo: PlatformRepository, brand_id: UUID) -> bool:
    return any(c.get("revoked_at") is None for c in repo.list_lgpd_consents(brand_id))


def _get_public_apis(request: Request) -> PublicApiService:
    svc: PublicApiService = request.app.state.public_api_service
    return svc


def _enrich_schedule(
    sched: dict[str, Any],
    *,
    brand_timezone: str,
    item: dict[str, Any] | None,
) -> dict[str, Any]:
    utc_dt = sched["scheduled_at_utc"]
    window = compute_local_window(utc_dt, brand_timezone)
    return {
        **sched,
        "content_title": item["title"] if item else "",
        "content_format": item["format"] if item else "",
        "brand_timezone": brand_timezone,
        "local_iso": window.local_iso,
        "local_date": window.local_date,
        "local_month": window.local_month,
        "utc_date": window.utc_date,
        "day_rollover": window.day_rollover,
        "is_quiet_hours": window.is_quiet_hours,
    }


@router.get("/schedules")
def list_schedules(
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    _ensure_internal(brand_ctx)
    brand = repo.get_brand(brand_ctx.brand_profile_id)
    tz = str(brand.get("timezone") or "America/Sao_Paulo") if brand else "America/Sao_Paulo"
    items_by_id = {it["id"]: it for it in repo.list_content_items(brand_ctx.brand_profile_id)}
    return [
        _enrich_schedule(s, brand_timezone=tz, item=items_by_id.get(s.get("content_item_id")))
        for s in repo.list_schedules(brand_ctx.brand_profile_id)
    ]


@router.post("/schedules", status_code=status.HTTP_201_CREATED)
def create_schedule(
    payload: ScheduleCreateRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
    public_apis: PublicApiService = Depends(_get_public_apis),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    item = repo.get_content_item(payload.content_item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.CONTENT_NOT_FOUND)
    brand_ctx.assert_resource_brand(item["brand_profile_id"], resource_type="content_item")

    if (
        not item.get("editorial_approved_by")
        or not item.get("final_approved_by")
        or not item.get("snapshot_hash")
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.SCHEDULE_REQUIRES_DOUBLE_APPROVAL,
        )

    if item.get("requires_voice_or_image_consent") and not _has_active_lgpd(
        repo, brand_ctx.brand_profile_id
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.SCHEDULE_LGPD_REQUIRED,
        )

    brand = repo.get_brand(brand_ctx.brand_profile_id)
    tz = str(brand.get("timezone") or "America/Sao_Paulo") if brand else "America/Sao_Paulo"

    utc_dt = (
        payload.scheduled_at_utc.replace(tzinfo=UTC)
        if payload.scheduled_at_utc.tzinfo is None
        else payload.scheduled_at_utc.astimezone(UTC)
    )
    holidays_res = public_apis.list_holidays(
        utc_dt.year, brand_profile_id=brand_ctx.brand_profile_id
    )
    holidays = holidays_res.get("data") if isinstance(holidays_res.get("data"), list) else []
    window = compute_local_window(utc_dt, tz, holidays=holidays)

    if window.is_quiet_hours and not payload.acknowledge_quiet_hours:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.SCHEDULE_QUIET_HOURS_CONFIRMATION,
        )

    existing = repo.list_schedules(brand_ctx.brand_profile_id)
    item_formats = {
        it["id"]: str(it["format"]) for it in repo.list_content_items(brand_ctx.brand_profile_id)
    }
    if has_feed_interval_conflict(
        candidate_utc=utc_dt,
        candidate_format=str(item["format"]),
        existing_schedules=existing,
        item_format_lookup=item_formats,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=msg.SCHEDULE_MIN_FEED_INTERVAL,
        )

    idem_raw = (
        f"{brand_ctx.brand_profile_id}:{item['id']}:"
        f"{item['snapshot_hash']}:{utc_dt.isoformat()}"
    )
    idempotency_key = hashlib.sha256(idem_raw.encode("utf-8")).hexdigest()[:48]

    created = repo.create_schedule(
        {
            "brand_profile_id": brand_ctx.brand_profile_id,
            "content_item_id": item["id"],
            "scheduled_at_utc": utc_dt,
            "status": "SCHEDULED",
            "idempotency_key": idempotency_key,
            "snapshot_hash": item["snapshot_hash"],
            "created_by": brand_ctx.principal.user_id,
        }
    )

    warnings: list[str] = []
    if window.is_quiet_hours:
        warnings.append(msg.SCHEDULE_QUIET_HOURS_WARNING)
    if window.holiday_name:
        warnings.append(f"{msg.SCHEDULE_HOLIDAY_WARNING} ({window.holiday_name}).")
    if window.day_rollover:
        warnings.append(msg.SCHEDULE_DAY_ROLLOVER_WARNING)

    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_ctx.brand_profile_id,
        action="calendar.schedule_created",
        resource_type="publication_schedule",
        resource_id=str(created["id"]),
        metadata={
            "local_date": window.local_date,
            "day_rollover": window.day_rollover,
            "is_quiet_hours": window.is_quiet_hours,
        },
    )

    enriched = _enrich_schedule(created, brand_timezone=tz, item=item)
    enriched["holiday_name"] = window.holiday_name
    enriched["warnings"] = warnings
    return enriched


@router.post("/schedules/{schedule_id}/cancel")
def cancel_schedule(
    schedule_id: UUID,
    payload: ScheduleCancelRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    sched = repo.get_schedule(schedule_id)
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.SCHEDULE_NOT_FOUND)
    brand_ctx.assert_resource_brand(sched["brand_profile_id"], resource_type="publication_schedule")
    if sched["status"] in ("PUBLISHED", "CANCELLED"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=msg.SCHEDULE_CANNOT_CANCEL
        )
    updated = repo.update_schedule(schedule_id, {"status": "CANCELLED"})
    assert updated is not None
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_ctx.brand_profile_id,
        action="calendar.schedule_cancelled",
        resource_type="publication_schedule",
        resource_id=str(schedule_id),
        metadata={"reason": payload.reason},
    )
    return updated


@router.post(
    "/schedules/{schedule_id}/publish-now",
    dependencies=[Depends(require_aal2)],
)
def publish_schedule_now(
    schedule_id: UUID,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    sched = repo.get_schedule(schedule_id)
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.SCHEDULE_NOT_FOUND)
    brand_ctx.assert_resource_brand(sched["brand_profile_id"], resource_type="publication_schedule")

    if not settings.is_production:
        record_forbidden_audit(
            repo,
            brand_ctx.request,
            brand_ctx.principal,
            action="calendar.meta_publish_blocked_non_prod",
            resource_type="publication_schedule",
            resource_id=str(schedule_id),
            brand_profile_id=brand_ctx.brand_profile_id,
            reason=f"app_env={settings.app_env}",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=msg.META_PUBLISH_BLOCKED_NON_PROD,
        )

    external_id = sched.get("published_external_id") or f"ig_{sched['idempotency_key'][:16]}"
    updated = repo.update_schedule(
        schedule_id,
        {"status": "PUBLISHED", "published_external_id": external_id},
    )
    assert updated is not None
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_ctx.brand_profile_id,
        action="calendar.schedule_published",
        resource_type="publication_schedule",
        resource_id=str(schedule_id),
        metadata={"external_id": external_id},
    )
    return updated


@router.post("/schedules/{schedule_id}/trigger-fallback")
def trigger_fallback_zip(
    schedule_id: UUID,
    payload: FallbackTriggerRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    sched = repo.get_schedule(schedule_id)
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.SCHEDULE_NOT_FOUND)
    brand_ctx.assert_resource_brand(sched["brand_profile_id"], resource_type="publication_schedule")

    now = datetime.now(UTC)
    first_fail = sched.get("first_failed_at")
    eligible_by_timeout = (
        isinstance(first_fail, datetime)
        and (now - (first_fail.replace(tzinfo=UTC) if first_fail.tzinfo is None else first_fail))
        >= timedelta(minutes=max(1, settings.meta_fallback_zip_after_minutes))
    )
    can_force = payload.force_manual and (
        brand_ctx.principal.is_super_admin or brand_ctx.role == "ADMIN_MASTER"
    )
    if not (eligible_by_timeout or can_force):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.FALLBACK_NOT_ELIGIBLE,
        )

    item = repo.get_content_item(sched["content_item_id"])
    brand = repo.get_brand(brand_ctx.brand_profile_id)
    tz = str(brand.get("timezone") or "America/Sao_Paulo") if brand else "America/Sao_Paulo"

    manifest, zip_bytes, sha256 = build_sanitized_fallback_manifest(
        title=str(item["title"]) if item else "Conteúdo aprovado",
        content_format=str(item["format"]) if item else "REEL",
        caption_body=str(item.get("caption_body") or "") if item else "",
        scheduled_at_utc=sched["scheduled_at_utc"],
        brand_timezone=tz,
        idempotency_key=str(sched["idempotency_key"]),
    )
    r2_key = f"brands/{brand_ctx.brand_profile_id}/fallbacks/fallback_{schedule_id}.zip"
    asset = repo.create_media_asset(
        {
            "brand_profile_id": brand_ctx.brand_profile_id,
            "content_item_id": sched["content_item_id"],
            "r2_key": r2_key,
            "retention_class": "FINAL_PACKAGE_24M",
            "expires_at": now + timedelta(days=730),
            "detected_mime": "application/zip",
            "file_size_bytes": max(1, len(zip_bytes)),
            "sha256_checksum": sha256,
            "public_manifest": manifest,
            "created_by": brand_ctx.principal.user_id,
        }
    )
    updated = repo.update_schedule(
        schedule_id,
        {
            "status": "FAILED_FALLBACK",
            "fallback_zip_asset_id": asset["id"],
            "first_failed_at": first_fail or now,
        },
    )
    assert updated is not None
    repo.create_notification(
        {
            "brand_profile_id": brand_ctx.brand_profile_id,
            "category": "CRITICAL",
            "title": msg.FALLBACK_ZIP_READY_TITLE,
            "body": msg.FALLBACK_ZIP_READY_BODY,
            "client_visible": False,
        }
    )
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_ctx.brand_profile_id,
        action="calendar.fallback_zip_created",
        resource_type="publication_schedule",
        resource_id=str(schedule_id),
        metadata={"media_asset_id": str(asset["id"]), "retention_class": "FINAL_PACKAGE_24M"},
    )
    return {"schedule": updated, "fallback_asset": asset}


@router.get("/schedules/{schedule_id}/fallback-package")
def get_fallback_package(
    schedule_id: UUID,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    sched = repo.get_schedule(schedule_id)
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.SCHEDULE_NOT_FOUND)
    brand_ctx.assert_resource_brand(sched["brand_profile_id"], resource_type="publication_schedule")
    asset_id = sched.get("fallback_zip_asset_id")
    if not asset_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.FALLBACK_NOT_ELIGIBLE)
    asset = repo.get_media_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.FALLBACK_NOT_ELIGIBLE)
    return {
        "r2_key": asset["r2_key"],
        "retention_class": asset["retention_class"],
        "sha256_checksum": asset["sha256_checksum"],
        "public_manifest": asset["public_manifest"],
    }


@router.get("/health-alerts")
def get_health_alerts(
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    _ensure_internal(brand_ctx)
    now = datetime.now(UTC)
    alerts: list[dict[str, Any]] = []

    meta_int = repo.get_brand_integration(brand_ctx.brand_profile_id, "META_GRAPH")
    if meta_int and meta_int.get("status") == "ACTIVE" and meta_int.get("token_expires_at"):
        exp = meta_int["token_expires_at"]
        if isinstance(exp, datetime):
            exp_utc = exp.replace(tzinfo=UTC) if exp.tzinfo is None else exp.astimezone(UTC)
            rem = exp_utc - now
            if rem <= timedelta(0):
                alerts.append(
                    {
                        "code": "meta_token_expired",
                        "severity": "CRITICAL",
                        "title": "Conexão com o Instagram expirada",
                        "message": msg.HEALTH_META_EXPIRED,
                    }
                )
            elif rem <= timedelta(hours=24):
                alerts.append(
                    {
                        "code": "meta_token_24h",
                        "severity": "CRITICAL",
                        "title": "Conexão com o Instagram vence em até 24h",
                        "message": msg.HEALTH_META_24H,
                    }
                )
            elif rem <= timedelta(days=7):
                alerts.append(
                    {
                        "code": "meta_token_7d",
                        "severity": "HIGH",
                        "title": "Conexão com o Instagram vence em até 7 dias",
                        "message": msg.HEALTH_META_7D,
                    }
                )
            elif rem <= timedelta(days=15):
                alerts.append(
                    {
                        "code": "meta_token_15d",
                        "severity": "MEDIUM",
                        "title": "Conexão com o Instagram vence em até 15 dias",
                        "message": msg.HEALTH_META_15D,
                    }
                )

    worker_hb = repo.get_heartbeat("ffmpeg_worker")
    if worker_hb and isinstance(worker_hb.get("last_heartbeat_at"), datetime):
        last_dt = worker_hb["last_heartbeat_at"]
        last_utc = (
            last_dt.replace(tzinfo=UTC) if last_dt.tzinfo is None else last_dt.astimezone(UTC)
        )
        if (now - last_utc) > timedelta(seconds=settings.worker_heartbeat_timeout_seconds):
            alerts.append(
                {
                    "code": "worker_heartbeat_stale",
                    "severity": "CRITICAL",
                    "title": "Processador de vídeo sem resposta",
                    "message": msg.HEALTH_WORKER_STALE,
                }
            )

    for hb in repo.list_heartbeats():
        svc = str(hb.get("service_name") or "")
        if not svc.startswith("public_api:"):
            continue
        failures = int(hb.get("consecutive_failures") or 0)
        if failures >= settings.public_api_failure_alert_threshold:
            provider = svc.split(":", 1)[1]
            alerts.append(
                {
                    "code": f"public_api_degraded:{provider}",
                    "severity": "HIGH",
                    "title": msg.PUBLIC_API_DEGRADED_TITLE,
                    "message": (
                        f"A consulta automática ({provider}) acumulou {failures} falhas "
                        "consecutivas. O preenchimento manual permanece ativo."
                    ),
                }
            )

    return alerts
