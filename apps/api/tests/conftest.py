"""Shared fixtures for GADAP Studio FastAPI tests."""

from __future__ import annotations

import secrets
import time
from typing import Any
from uuid import UUID, uuid4

import jwt
import pytest
from app.core.config import Settings
from app.core.repository import InMemoryPlatformRepository
from app.main import create_app
from app.modules.email_hub.transport import InMemoryEmailTransport
from app.modules.platform_admin.session_revoker import InMemorySessionRevoker
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture()
def jwt_signing_key() -> str:
    return secrets.token_hex(32)


@pytest.fixture()
def test_settings(jwt_signing_key: str) -> Settings:
    return Settings(
        app_env="staging",
        app_base_url="https://app.gadap.test",
        supabase_jwt_secret=jwt_signing_key,
        email_transport="memory",
        super_admin_test_email="qa-inbox@gadap.test",
        email_from_address="noreply@gadap.test",
        email_from_name="GADAP Studio Test",
    )


@pytest.fixture()
def repo() -> InMemoryPlatformRepository:
    return InMemoryPlatformRepository()


@pytest.fixture()
def email_transport() -> InMemoryEmailTransport:
    return InMemoryEmailTransport()


@pytest.fixture()
def session_revoker() -> InMemorySessionRevoker:
    return InMemorySessionRevoker()


@pytest.fixture()
def seeded(repo: InMemoryPlatformRepository) -> dict[str, UUID]:
    org = repo.create_organization(
        {
            "legal_name": "Empresa Teste Alpha LTDA",
            "cnpj": "12ABC34501DE35",
            "state_uf": "SP",
            "city_name": "São Paulo",
        }
    )
    brand_a = repo.create_brand(
        {
            "organization_id": org["id"],
            "slug": "marca-alpha",
            "display_name": "Marca Alpha",
            "timezone": "America/Sao_Paulo",
        }
    )
    brand_b = repo.create_brand(
        {
            "organization_id": org["id"],
            "slug": "marca-beta",
            "display_name": "Marca Beta",
            "timezone": "America/Sao_Paulo",
        }
    )

    super_admin_id = uuid4()
    admin_master_id = uuid4()
    finance_id = uuid4()
    editor_id = uuid4()
    client_id = uuid4()

    repo.upsert_user_profile(
        user_id=super_admin_id,
        full_name="Super Admin Teste",
        email="superadmin@example.com",
        is_super_admin=True,
    )
    repo.upsert_user_profile(
        user_id=admin_master_id,
        full_name="Diretor Teste",
        email="diretor@example.com",
    )
    repo.upsert_user_profile(
        user_id=finance_id,
        full_name="Financeiro Teste",
        email="financeiro@example.com",
    )
    repo.upsert_user_profile(
        user_id=editor_id,
        full_name="Editor Teste",
        email="editor@example.com",
    )
    repo.upsert_user_profile(
        user_id=client_id,
        full_name="Cliente Teste",
        email="cliente@example.com",
    )

    repo.upsert_brand_membership(
        brand_profile_id=brand_a["id"],
        user_id=admin_master_id,
        role="ADMIN_MASTER",
    )
    repo.upsert_brand_membership(
        brand_profile_id=brand_a["id"],
        user_id=finance_id,
        role="FINANCEIRO",
    )
    repo.upsert_brand_membership(
        brand_profile_id=brand_a["id"],
        user_id=editor_id,
        role="EDITOR",
    )
    repo.upsert_brand_membership(
        brand_profile_id=brand_a["id"],
        user_id=client_id,
        role="CLIENTE_PORTAL",
    )

    return {
        "org_id": org["id"],
        "brand_a": brand_a["id"],
        "brand_b": brand_b["id"],
        "super_admin": super_admin_id,
        "admin_master": admin_master_id,
        "finance": finance_id,
        "editor": editor_id,
        "client": client_id,
    }


@pytest.fixture()
def app(
    test_settings: Settings,
    repo: InMemoryPlatformRepository,
    email_transport: InMemoryEmailTransport,
    session_revoker: InMemorySessionRevoker,
) -> FastAPI:
    return create_app(
        settings=test_settings,
        repo=repo,
        email_transport=email_transport,
        session_revoker=session_revoker,
    )


@pytest.fixture()
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


@pytest.fixture()
def make_jwt(jwt_signing_key: str):
    def _factory(
        user_id: UUID,
        *,
        aal: str = "aal2",
        iat: int | None = None,
        extra: dict[str, Any] | None = None,
    ) -> str:
        now = int(time.time()) if iat is None else iat
        claims: dict[str, Any] = {
            "sub": str(user_id),
            "aal": aal,
            "role": "authenticated",
            "iat": now,
            "exp": now + 3600,
        }
        if extra:
            claims.update(extra)
        return jwt.encode(claims, jwt_signing_key, algorithm="HS256")

    return _factory
