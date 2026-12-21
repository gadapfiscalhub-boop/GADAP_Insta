"""Seasons & Episodes routes with optimistic concurrency & next-episode continuity alerts."""

from __future__ import annotations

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
from app.modules.series.schemas import (
    EpisodeCreateRequest,
    EpisodeUpdateRequest,
    SeasonCreateRequest,
    SeasonUpdateRequest,
)

router = APIRouter(prefix="/api/v1/series", tags=["series"])


def _ensure_internal(brand_ctx: BrandContext) -> None:
    if brand_ctx.role == "CLIENTE_PORTAL":
        record_forbidden_audit(
            brand_ctx.repo,
            brand_ctx.request,
            brand_ctx.principal,
            action="series.client_portal_denied",
            resource_type="season",
            brand_profile_id=brand_ctx.brand_profile_id,
            reason="client_portal_forbidden",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=msg.CLIENT_PORTAL_FORBIDDEN,
        )


@router.get("/seasons")
def list_seasons(
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    _ensure_internal(brand_ctx)
    return repo.list_seasons(brand_ctx.brand_profile_id)


@router.post("/seasons", status_code=status.HTTP_201_CREATED)
def create_season(
    payload: SeasonCreateRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    return repo.create_season(
        {
            "brand_profile_id": brand_ctx.brand_profile_id,
            "title": payload.title.strip(),
            "season_number": payload.season_number,
            "bible_markdown": payload.bible_markdown,
            "anchored_visual_refs": payload.anchored_visual_refs,
            "created_by": brand_ctx.principal.user_id,
        }
    )


@router.patch("/seasons/{season_id}")
def update_season(
    season_id: UUID,
    payload: SeasonUpdateRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    existing = repo.get_season(season_id)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.SEASON_NOT_FOUND)
    brand_ctx.assert_resource_brand(existing["brand_profile_id"], resource_type="season")
    updates = payload.model_dump(exclude_unset=True, exclude={"expected_version"})
    try:
        updated = repo.update_season(
            season_id, expected_version=payload.expected_version, updates=updates
        )
    except OptimisticConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=msg.OPTIMISTIC_CONFLICT
        ) from exc
    assert updated is not None
    return updated


@router.get("/seasons/{season_id}/episodes")
def list_episodes(
    season_id: UUID,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    _ensure_internal(brand_ctx)
    season = repo.get_season(season_id)
    if season is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.SEASON_NOT_FOUND)
    brand_ctx.assert_resource_brand(season["brand_profile_id"], resource_type="season")
    return repo.list_episodes(season_id)


@router.post("/seasons/{season_id}/episodes", status_code=status.HTTP_201_CREATED)
def create_episode(
    season_id: UUID,
    payload: EpisodeCreateRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    season = repo.get_season(season_id)
    if season is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.SEASON_NOT_FOUND)
    brand_ctx.assert_resource_brand(season["brand_profile_id"], resource_type="season")
    return repo.create_episode(
        {
            "brand_profile_id": brand_ctx.brand_profile_id,
            "season_id": season_id,
            "episode_number": payload.episode_number,
            "title": payload.title.strip(),
            "recap_text": payload.recap_text,
            "cliffhanger_text": payload.cliffhanger_text,
            "chained_publish_order": payload.chained_publish_order or payload.episode_number,
        }
    )


@router.patch("/episodes/{episode_id}")
def update_episode(
    episode_id: UUID,
    payload: EpisodeUpdateRequest,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    _ensure_internal(brand_ctx)
    existing = repo.get_episode(episode_id)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.EPISODE_NOT_FOUND)
    brand_ctx.assert_resource_brand(existing["brand_profile_id"], resource_type="episode")
    updates = payload.model_dump(exclude_unset=True, exclude={"expected_version"})
    cliff_changed = (
        "cliffhanger_text" in updates
        and updates["cliffhanger_text"] != existing.get("cliffhanger_text")
    )
    try:
        updated = repo.update_episode(
            episode_id, expected_version=payload.expected_version, updates=updates
        )
    except OptimisticConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=msg.OPTIMISTIC_CONFLICT
        ) from exc
    assert updated is not None

    # Controlled alert on next episode when cliffhanger changes
    if cliff_changed:
        next_num = int(existing["episode_number"]) + 1
        for sibling in repo.list_episodes(existing["season_id"]):
            if int(sibling["episode_number"]) == next_num:
                repo.update_episode(
                    sibling["id"],
                    expected_version=int(sibling["version"]),
                    updates={
                        "next_episode_alert_active": True,
                        "next_episode_alert_reason": (
                            f"Gancho do episódio {existing['episode_number']} atualizado."
                        ),
                    },
                )
                repo.create_notification(
                    {
                        "brand_profile_id": brand_ctx.brand_profile_id,
                        "category": "SERIES",
                        "title": msg.NEXT_EPISODE_ALERT_TITLE,
                        "body": (
                            f"Revise a retomada do episódio {next_num} após alteração "
                            f"no gancho do episódio {existing['episode_number']}."
                        ),
                        "client_visible": False,
                    }
                )
                break
    return updated


@router.get("/seasons/{season_id}/chained-schedule-plan")
def chained_schedule_plan(
    season_id: UUID,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    _ensure_internal(brand_ctx)
    season = repo.get_season(season_id)
    if season is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg.SEASON_NOT_FOUND)
    brand_ctx.assert_resource_brand(season["brand_profile_id"], resource_type="season")
    episodes = repo.list_episodes(season_id)
    return [
        {
            "order": ep["chained_publish_order"],
            "episode_id": str(ep["id"]),
            "episode_number": ep["episode_number"],
            "title": ep["title"],
            "next_episode_alert_active": bool(ep.get("next_episode_alert_active", False)),
        }
        for ep in episodes
    ]
