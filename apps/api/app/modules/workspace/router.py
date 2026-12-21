"""Workspace router: brand-scoped Notification Bell & role/aal2-filtered Ctrl+K search."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.repository import PlatformRepository
from app.core.security import BrandContext, get_repository, require_brand_context
from app.core.user_messages import catalog as msg

router = APIRouter(prefix="/api/v1/workspace", tags=["workspace"])

VALID_CATEGORIES = frozenset({"CRITICAL", "APPROVALS", "BILLING", "SERIES", "SYSTEM"})


@router.get("/notifications")
def list_workspace_notifications(
    category: str | None = Query(default=None),
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    is_client = brand_ctx.role == "CLIENTE_PORTAL"
    rows = repo.list_notifications(brand_ctx.brand_profile_id, client_only=is_client)
    if category and category.upper() in VALID_CATEGORIES:
        target = category.upper()
        rows = [r for r in rows if str(r.get("category") or "").upper() == target]
    if is_client:
        return [
            {
                "id": r["id"],
                "category": r["category"],
                "title": r["title"],
                "body": r["body"],
                "quick_action_url": r.get("quick_action_url"),
                "read_at": r.get("read_at"),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    return rows


@router.post("/notifications/{notification_id}/read")
def mark_workspace_notification_read(
    notification_id: UUID,
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    updated = repo.mark_notification_read(notification_id, brand_ctx.brand_profile_id)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=msg.NOTIFICATION_NOT_FOUND
        )
    return {"id": str(updated["id"]), "read_at": updated["read_at"]}


@router.get("/command-search")
def command_search(
    q: str = Query(default="", max_length=100),
    brand_ctx: BrandContext = Depends(require_brand_context),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    query = q.strip().lower()
    is_client = brand_ctx.role == "CLIENTE_PORTAL"
    is_aal2 = brand_ctx.principal.is_aal2
    is_super = brand_ctx.principal.is_super_admin
    can_finance = is_super or brand_ctx.role in ("FINANCEIRO", "ADMIN_MASTER")

    commands: list[dict[str, str]] = [
        {"id": "nav-brands", "label": "Selecionar Marca", "href": "/selecionar-marca"},
        {"id": "nav-portal", "label": "Portal do Cliente", "href": "/portal"},
    ]
    if not is_client:
        commands.extend(
            [
                {"id": "nav-studio", "label": "Estúdio de Produção & Revisão", "href": "/estudio"},
                {"id": "nav-series", "label": "Séries & Temporadas", "href": "/series"},
                {
                    "id": "nav-calendar",
                    "label": "Calendário de Publicações",
                    "href": "/calendario",
                },
                {
                    "id": "nav-clients",
                    "label": "Clientes & Marcas",
                    "href": "/clientes-marcas",
                },
            ]
        )
    if can_finance and is_aal2:
        commands.append(
            {"id": "nav-billing", "label": "Faturamento & Extratos", "href": "/faturamento"}
        )
    if is_super and is_aal2:
        commands.append(
            {
                "id": "nav-admin",
                "label": "Administração da Plataforma",
                "href": "/administracao",
            }
        )

    if query:
        commands = [c for c in commands if query in c["label"].lower()]

    raw_items = (
        repo.get_client_portal_content_items(brand_ctx.brand_profile_id)
        if is_client
        else repo.list_content_items(brand_ctx.brand_profile_id)
    )
    items: list[dict[str, str]] = []
    for item in raw_items:
        title = str(item.get("title") or "")
        if query and query not in title.lower():
            continue
        items.append(
            {
                "id": str(item["id"]),
                "title": title,
                "href": "/portal" if is_client else "/estudio",
            }
        )
        if len(items) >= 10:
            break

    return {"commands": commands, "content": items}
