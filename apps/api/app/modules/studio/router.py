"""Studio router: style sheets, multi-format items, double approval, previews & agents."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.repository import OptimisticConflictError, PlatformRepository
from app.core.security import (
    BrandContext,
    get_repository,
    record_forbidden_audit,
    require_brand_context,
)
from app.core.user_messages import catalog as msg
from app.modules.studio.agents import execute_studio_agent
from app.modules.studio.schemas import (
    AgentRunRequest,
    ContentActionVersionRequest,
    ContentItemCreateRequest,
    ContentItemUpdateRequest,
    ContentRejectRequest,
    FinalRenderRequest,
    PreviewRenderRequest,
    StyleSheetCreateRequest,
    StyleSheetUpdateRequest,
)
from app.modules.studio.style_sheet import (
    compute_content_snapshot_hash,
    compute_style_sheet_hash,
)

router = APIRouter(prefix="/api/v1/studio", tags=["studio"])


def _ensure_internal(brand_ctx: BrandContext) -> None:
    if brand_ctx.role == "CLIENTE_PORTAL":
        record_forbidden_audit(
            brand_ctx.repo,
            brand_ctx.request,
            brand_ctx.principal,
            action="studio.client_portal_denied",
            resource_type="studio",
            brand_profile_id=brand_ctx.brand_profile_id,
            reason="client_portal_forbidden",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=msg.CLIENT_PORTAL_FORBIDDEN,
        )


def _ensure_role(brand_ctx: BrandContext, allowed_roles: set[str], action: str) -> None:
    if brand_ctx.principal.is_super_admin or brand_ctx.role in allowed_roles:
        return
    record_forbidden_audit(
        brand_ctx.repo,
        brand_ctx.request,
        brand_ctx.principal,
        action=action,
        resource_type="content_item",
        brand_profile_id=brand_ctx.brand_profile_id,
        reason=f"requires_{'_or_'.join(sorted(allowed_roles))}",
    )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=msg.APPROVAL_ROLE_REQUIRED,
    )


def _get_item_or_404(
    repo: PlatformRepository, brand_ctx: BrandContext, item_id: UUID
) -> dict[str, Any]:
    item = repo.get_content_item(item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.CONTENT_NOT_FOUND)
    brand_ctx.assert_resource_brand(item["brand_profile_id"], resource_type="content_item")
    return item


def _has_active_lgpd_consent(repo: PlatformRepository, brand_id: UUID) -> bool:
    return any(c.get("revoked_at") is None for c in repo.list_lgpd_consents(brand_id))


# -- Style Sheets (strictly internal; immutable hash bound to snapshot_hash) --
@router.get("/style-sheets")
def list_style_sheets(
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    _ensure_internal(brand_ctx)
    return repo.list_style_sheets(brand_ctx.brand_profile_id)


@router.post("/style-sheets", status_code=status.HTTP_201_CREATED)
def create_style_sheet(
    payload: StyleSheetCreateRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    sheet_hash = compute_style_sheet_hash(payload.style_sheet)
    created = repo.create_style_sheet(
        {
            "brand_profile_id": brand_ctx.brand_profile_id,
            "name": payload.name.strip(),
            "style_sheet_json": payload.style_sheet.model_dump(),
            "style_sheet_hash": sheet_hash,
            "reference_media_keys": payload.reference_media_keys,
            "created_by": brand_ctx.principal.user_id,
        }
    )
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_ctx.brand_profile_id,
        action="style_sheet.created",
        resource_type="brand_style_sheet",
        resource_id=str(created["id"]),
        metadata={"style_sheet_hash": sheet_hash},
    )
    return created


@router.patch("/style-sheets/{sheet_id}")
def update_style_sheet(
    sheet_id: UUID,
    payload: StyleSheetUpdateRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    existing = repo.get_style_sheet(sheet_id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=msg.STYLE_SHEET_NOT_FOUND
        )
    brand_ctx.assert_resource_brand(existing["brand_profile_id"], resource_type="brand_style_sheet")
    updates: dict[str, Any] = {}
    if payload.name is not None:
        updates["name"] = payload.name.strip()
    if payload.style_sheet is not None:
        updates["style_sheet_json"] = payload.style_sheet.model_dump()
        updates["style_sheet_hash"] = compute_style_sheet_hash(payload.style_sheet)
    if payload.reference_media_keys is not None:
        updates["reference_media_keys"] = payload.reference_media_keys
    if payload.is_active is not None:
        updates["is_active"] = payload.is_active

    try:
        updated = repo.update_style_sheet(
            sheet_id, expected_version=payload.expected_version, updates=updates
        )
    except OptimisticConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=msg.OPTIMISTIC_CONFLICT
        ) from exc
    assert updated is not None
    return updated


# -- Content Items ------------------------------------------------------------
@router.get("/items")
def list_content_items(
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    _ensure_internal(brand_ctx)
    return repo.list_content_items(brand_ctx.brand_profile_id)


@router.post("/items", status_code=status.HTTP_201_CREATED)
def create_content_item(
    payload: ContentItemCreateRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    style_sheet_hash: str | None = None
    if payload.style_sheet_id is not None:
        sheet = repo.get_style_sheet(payload.style_sheet_id)
        if sheet is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail=msg.STYLE_SHEET_NOT_FOUND
            )
        brand_ctx.assert_resource_brand(
            sheet["brand_profile_id"], resource_type="brand_style_sheet"
        )
        style_sheet_hash = str(sheet["style_sheet_hash"])

    if payload.season_id is not None:
        season = repo.get_season(payload.season_id)
        if season is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.SEASON_NOT_FOUND)
        brand_ctx.assert_resource_brand(season["brand_profile_id"], resource_type="season")
    if payload.episode_id is not None:
        ep = repo.get_episode(payload.episode_id)
        if ep is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.EPISODE_NOT_FOUND)
        brand_ctx.assert_resource_brand(ep["brand_profile_id"], resource_type="episode")

    created = repo.create_content_item(
        {
            "brand_profile_id": brand_ctx.brand_profile_id,
            "season_id": payload.season_id,
            "episode_id": payload.episode_id,
            "format": payload.format,
            "title": payload.title.strip(),
            "script_body": payload.script_body,
            "caption_body": payload.caption_body,
            "crop_safe_zone_config": payload.crop_safe_zone_config,
            "style_sheet_id": payload.style_sheet_id,
            "style_sheet_hash": style_sheet_hash,
            "requires_voice_or_image_consent": payload.requires_voice_or_image_consent,
            "created_by": brand_ctx.principal.user_id,
        }
    )
    return created


@router.get("/items/{item_id}")
def get_content_item(
    item_id: UUID,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    return _get_item_or_404(repo, brand_ctx, item_id)


@router.patch("/items/{item_id}")
def update_content_item(
    item_id: UUID,
    payload: ContentItemUpdateRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    _get_item_or_404(repo, brand_ctx, item_id)
    updates = payload.model_dump(exclude_unset=True, exclude={"expected_version"})
    if "style_sheet_id" in updates and updates["style_sheet_id"] is not None:
        sheet = repo.get_style_sheet(updates["style_sheet_id"])
        if sheet is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail=msg.STYLE_SHEET_NOT_FOUND
            )
        brand_ctx.assert_resource_brand(
            sheet["brand_profile_id"], resource_type="brand_style_sheet"
        )
        updates["style_sheet_hash"] = str(sheet["style_sheet_hash"])
    elif "style_sheet_id" in updates:
        updates["style_sheet_hash"] = None

    try:
        updated = repo.update_content_item(
            item_id, expected_version=payload.expected_version, updates=updates
        )
    except OptimisticConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=msg.OPTIMISTIC_CONFLICT
        ) from exc
    assert updated is not None
    return updated


@router.post("/items/{item_id}/archive")
def archive_content_item(
    item_id: UUID,
    payload: ContentActionVersionRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    _get_item_or_404(repo, brand_ctx, item_id)
    try:
        updated = repo.update_content_item(
            item_id,
            expected_version=payload.expected_version,
            updates={"is_archived": True},
        )
    except OptimisticConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=msg.OPTIMISTIC_CONFLICT
        ) from exc
    assert updated is not None
    return updated


# -- Double Approval Workflow -------------------------------------------------
@router.post("/items/{item_id}/submit-editorial")
def submit_editorial(
    item_id: UUID,
    payload: ContentActionVersionRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    item = _get_item_or_404(repo, brand_ctx, item_id)
    if item["status"] not in ("DRAFT", "REJECTED"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=msg.INVALID_STATE_TRANSITION
        )
    snapshot = compute_content_snapshot_hash(item)
    try:
        updated = repo.update_content_item(
            item_id,
            expected_version=payload.expected_version,
            updates={"status": "PENDING_EDITORIAL", "snapshot_hash": snapshot},
        )
    except OptimisticConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=msg.OPTIMISTIC_CONFLICT
        ) from exc
    assert updated is not None
    return updated


@router.post("/items/{item_id}/approve-editorial")
def approve_editorial(
    item_id: UUID,
    payload: ContentActionVersionRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    _ensure_role(
        brand_ctx,
        {"APROVADOR_EDITORIAL", "ADMIN_MASTER"},
        action="content.editorial_approve_denied",
    )
    item = _get_item_or_404(repo, brand_ctx, item_id)
    if item["status"] != "PENDING_EDITORIAL" or not item.get("snapshot_hash"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=msg.INVALID_STATE_TRANSITION
        )
    try:
        updated = repo.update_content_item(
            item_id,
            expected_version=payload.expected_version,
            updates={
                "status": "PENDING_FINAL",
                "editorial_approved_by": brand_ctx.principal.user_id,
                "editorial_approved_at": datetime.now(UTC),
            },
        )
    except OptimisticConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=msg.OPTIMISTIC_CONFLICT
        ) from exc
    assert updated is not None
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_ctx.brand_profile_id,
        action="content.editorial_approved",
        resource_type="content_item",
        resource_id=str(item_id),
        metadata={"version": updated["version"]},
    )
    return updated


@router.post("/items/{item_id}/approve-final")
def approve_final(
    item_id: UUID,
    payload: ContentActionVersionRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    _ensure_role(
        brand_ctx,
        {"APROVADOR_FINAL", "ADMIN_MASTER"},
        action="content.final_approve_denied",
    )
    item = _get_item_or_404(repo, brand_ctx, item_id)
    if not item.get("editorial_approved_by") or not item.get("snapshot_hash"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.FINAL_APPROVAL_REQUIRES_EDITORIAL,
        )

    brand = repo.get_brand(brand_ctx.brand_profile_id)
    strict = bool(brand.get("strict_four_eyes", True)) if brand else True
    if strict and item["editorial_approved_by"] == brand_ctx.principal.user_id:
        record_forbidden_audit(
            repo,
            brand_ctx.request,
            brand_ctx.principal,
            action="content.strict_four_eyes_denied",
            resource_type="content_item",
            resource_id=str(item_id),
            brand_profile_id=brand_ctx.brand_profile_id,
            reason="same_editorial_and_final_approver",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=msg.STRICT_FOUR_EYES_VIOLATION,
        )

    if item.get("episode_id"):
        ep = repo.get_episode(item["episode_id"])
        if (
            ep
            and int(ep.get("episode_number", 1)) > 1
            and not str(ep.get("recap_text") or "").strip()
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=msg.EPISODE_RECAP_REQUIRED,
            )

    try:
        updated = repo.update_content_item(
            item_id,
            expected_version=payload.expected_version,
            updates={
                "final_approved_by": brand_ctx.principal.user_id,
                "final_approved_at": datetime.now(UTC),
            },
        )
    except OptimisticConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=msg.OPTIMISTIC_CONFLICT
        ) from exc
    assert updated is not None
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_ctx.brand_profile_id,
        action="content.final_approved",
        resource_type="content_item",
        resource_id=str(item_id),
        metadata={"version": updated["version"]},
    )
    return updated


@router.post("/items/{item_id}/reject")
def reject_content_item(
    item_id: UUID,
    payload: ContentRejectRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    _ensure_role(
        brand_ctx,
        {"APROVADOR_EDITORIAL", "APROVADOR_FINAL", "ADMIN_MASTER"},
        action="content.reject_denied",
    )
    _get_item_or_404(repo, brand_ctx, item_id)
    try:
        updated = repo.update_content_item(
            item_id,
            expected_version=payload.expected_version,
            updates={
                "status": "REJECTED",
                "snapshot_hash": None,
                "editorial_approved_by": None,
                "editorial_approved_at": None,
                "final_approved_by": None,
                "final_approved_at": None,
            },
        )
    except OptimisticConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=msg.OPTIMISTIC_CONFLICT
        ) from exc
    assert updated is not None
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_ctx.brand_profile_id,
        action="content.rejected",
        resource_type="content_item",
        resource_id=str(item_id),
        metadata={"reason": payload.reason},
    )
    return updated


# -- Programmatic Preview (540x960) & Final Render (1080x1920) ----------------
@router.post("/items/{item_id}/preview", status_code=status.HTTP_201_CREATED)
def enqueue_economy_preview(
    item_id: UUID,
    _payload: PreviewRenderRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    item = _get_item_or_404(repo, brand_ctx, item_id)
    job = repo.create_render_job(
        {
            "brand_profile_id": brand_ctx.brand_profile_id,
            "content_item_id": item_id,
            "job_tier": "ECONOMY_540X960",
            "snapshot_hash": item.get("snapshot_hash"),
            "content_version": item["version"],
            "status": "QUEUED",
            "requested_by": brand_ctx.principal.user_id,
        }
    )
    return job


@router.post("/items/{item_id}/render-final", status_code=status.HTTP_201_CREATED)
def enqueue_final_render(
    item_id: UUID,
    _payload: FinalRenderRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    item = _get_item_or_404(repo, brand_ctx, item_id)
    if item.get("editorial_approved_by") is None or not item.get("snapshot_hash"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.FINAL_RENDER_REQUIRES_EDITORIAL,
        )
    if item.get("requires_voice_or_image_consent") and not _has_active_lgpd_consent(
        repo, brand_ctx.brand_profile_id
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.LGPD_CONSENT_REQUIRED_FOR_RENDER,
        )
    cap = repo.consume_budget_cap_atomic(
        brand_profile_id=brand_ctx.brand_profile_id,
        kind="PAID_RENDER",
        event_utc=datetime.now(UTC),
    )
    if cap["threshold_crossed"] in ("80%", "100%"):
        title = (
            msg.BUDGET_CAP_100_TITLE
            if cap["threshold_crossed"] == "100%"
            else msg.BUDGET_CAP_80_TITLE
        )
        repo.create_notification(
            {
                "brand_profile_id": brand_ctx.brand_profile_id,
                "category": "BILLING",
                "title": title,
                "body": f"{title} ({cap['current_count']}/{cap['cap_limit']}).",
                "client_visible": False,
            }
        )
    if not cap["allowed"]:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=msg.BUDGET_CAP_EXCEEDED
        )
    return repo.create_render_job(
        {
            "brand_profile_id": brand_ctx.brand_profile_id,
            "content_item_id": item_id,
            "job_tier": "FINAL_PAID",
            "snapshot_hash": item["snapshot_hash"],
            "content_version": item["version"],
            "status": "QUEUED",
            "requested_by": brand_ctx.principal.user_id,
        }
    )


@router.get("/items/{item_id}/render-jobs")
def list_render_jobs(
    item_id: UUID,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    _ensure_internal(brand_ctx)
    _get_item_or_404(repo, brand_ctx, item_id)
    return repo.list_render_jobs_for_item(item_id)


@router.post("/render-jobs/{job_id}/cancel")
def cancel_render_job(
    job_id: UUID,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    job = repo.get_render_job(job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=msg.RENDER_JOB_NOT_FOUND
        )
    brand_ctx.assert_resource_brand(job["brand_profile_id"], resource_type="render_job")
    cancelled = repo.cancel_render_job(job_id, "USER_CANCELLED")
    assert cancelled is not None
    repo.append_audit_log(
        actor_user_id=brand_ctx.principal.user_id,
        actor_role=brand_ctx.role,
        brand_profile_id=brand_ctx.brand_profile_id,
        action="render_job.cancelled",
        resource_type="render_job",
        resource_id=str(job_id),
        metadata={"reason": "USER_CANCELLED"},
    )
    return cancelled


# -- Internal Agents & Automated QA (never exposed to Client Portal) ----------
@router.post("/items/{item_id}/agents/run", status_code=status.HTTP_201_CREATED)
def run_agent(
    item_id: UUID,
    payload: AgentRunRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    item = _get_item_or_404(repo, brand_ctx, item_id)
    episode = repo.get_episode(item["episode_id"]) if item.get("episode_id") else None
    result = execute_studio_agent(
        agent_code=payload.agent_code,
        item=item,
        episode=episode,
        has_active_lgpd_consent=_has_active_lgpd_consent(repo, brand_ctx.brand_profile_id),
        notes=payload.notes,
    )
    return repo.create_agent_run(
        {
            "brand_profile_id": brand_ctx.brand_profile_id,
            "content_item_id": item_id,
            "executed_by": brand_ctx.principal.user_id,
            **result,
        }
    )


@router.get("/items/{item_id}/agents/runs")
def list_agent_runs(
    item_id: UUID,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    _ensure_internal(brand_ctx)
    _get_item_or_404(repo, brand_ctx, item_id)
    return repo.list_agent_runs(item_id)
