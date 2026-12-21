"""FastAPI application factory for GADAP Studio."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.config import Settings
from app.core.db import current_rls_claims
from app.core.logging_sanitizer import SafeAccessLogMiddleware
from app.core.repository import InMemoryPlatformRepository, PlatformRepository
from app.core.token_vault import TokenVault
from app.modules.auth.router import router as auth_router
from app.modules.billing.router import router as billing_router
from app.modules.brands.router import router as brands_router
from app.modules.calendar.router import router as calendar_router
from app.modules.client_portal.router import router as client_portal_router
from app.modules.clients_brands.router import router as clients_brands_router
from app.modules.email_hub.router import router as email_hub_router
from app.modules.email_hub.service import EmailHubService, seed_builtin_templates
from app.modules.email_hub.transport import EmailTransportAdapter, build_email_transport
from app.modules.platform_admin.router import router as platform_admin_router
from app.modules.platform_admin.session_revoker import (
    InMemorySessionRevoker,
    SessionRevoker,
    SupabaseAdminSessionRevoker,
)
from app.modules.public_apis.router import router as public_apis_router
from app.modules.public_apis.service import PublicApiService
from app.modules.series.router import router as series_router
from app.modules.studio.router import router as studio_router
from app.modules.workspace.router import router as workspace_router


def create_app(
    *,
    settings: Settings | None = None,
    repo: PlatformRepository | None = None,
    email_transport: EmailTransportAdapter | None = None,
    session_revoker: SessionRevoker | None = None,
    token_vault: TokenVault | None = None,
    public_api_service: PublicApiService | None = None,
) -> FastAPI:
    resolved_settings = settings or Settings()
    resolved_repo: PlatformRepository = repo or InMemoryPlatformRepository()
    seed_builtin_templates(resolved_repo)

    resolved_transport = email_transport or build_email_transport(resolved_settings)
    resolved_email_hub = EmailHubService(
        settings=resolved_settings,
        repo=resolved_repo,
        transport=resolved_transport,
    )
    resolved_revoker: SessionRevoker = session_revoker or (
        SupabaseAdminSessionRevoker(resolved_settings)
        if resolved_settings.supabase_url and resolved_settings.effective_supabase_secret_key
        else InMemorySessionRevoker()
    )

    app = FastAPI(
        title="GADAP Studio API",
        version="0.2.0",
        docs_url="/docs" if not resolved_settings.is_production else None,
        redoc_url=None,
    )

    resolved_vault = token_vault or TokenVault(resolved_settings.token_encryption_key)
    resolved_public_apis = public_api_service or PublicApiService(
        settings=resolved_settings,
        repo=resolved_repo,
    )

    app.state.settings = resolved_settings
    app.state.repo = resolved_repo
    app.state.email_hub = resolved_email_hub
    app.state.session_revoker = resolved_revoker
    app.state.token_vault = resolved_vault
    app.state.public_api_service = resolved_public_apis

    app.add_middleware(SafeAccessLogMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-MFA-Setup-Required"],
    )

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok", "app_env": resolved_settings.app_env}

    @app.middleware("http")
    async def reset_rls_claims_middleware(request: Request, call_next: Any) -> Response:
        current_rls_claims.set(None)
        try:
            response: Response = await call_next(request)
            return response
        finally:
            current_rls_claims.set(None)

    app.include_router(auth_router)
    app.include_router(brands_router)
    app.include_router(platform_admin_router)
    app.include_router(email_hub_router)
    app.include_router(clients_brands_router)
    app.include_router(public_apis_router)
    app.include_router(studio_router)
    app.include_router(series_router)
    app.include_router(calendar_router)
    app.include_router(billing_router)
    app.include_router(client_portal_router)
    app.include_router(workspace_router)

    return app


app = create_app()
