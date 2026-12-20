"""Tests for public Brazilian APIs cache, OpenCEP -> ViaCEP fallback & 3-failure alert."""

from __future__ import annotations

from uuid import UUID

import httpx
from app.core.config import Settings
from app.core.repository import InMemoryPlatformRepository
from app.main import create_app
from app.modules.email_hub.transport import InMemoryEmailTransport
from app.modules.platform_admin.session_revoker import InMemorySessionRevoker
from app.modules.public_apis.service import PublicApiService
from fastapi.testclient import TestClient


def test_brasilapi_cnpj_caches_after_first_call(
    repo: InMemoryPlatformRepository,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        assert "brasilapi.com.br/api/cnpj/v1/12ABC34501DE35" in str(request.url)
        return httpx.Response(
            200,
            json={
                "razao_social": "Empresa Alfa LTDA",
                "nome_fantasia": "Alfa",
                "uf": "SP",
                "municipio": "São Paulo",
                "cep": "01001000",
                "cnae_fiscal_descricao": "Marketing",
            },
        )

    settings = Settings(app_env="staging", supabase_jwt_secret="k" * 32)
    pub_service = PublicApiService(
        settings=settings,
        repo=repo,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    app = create_app(
        settings=settings,
        repo=repo,
        email_transport=InMemoryEmailTransport(),
        session_revoker=InMemorySessionRevoker(),
        public_api_service=pub_service,
    )
    # Use local JWT signed with same key via helper? Sign directly:
    import time

    import jwt as pyjwt

    tok = pyjwt.encode(
        {
            "sub": str(seeded["editor"]),
            "aal": "aal1",
            "iat": int(time.time()),
            "exp": int(time.time()) + 3600,
        },
        settings.supabase_jwt_secret,
        algorithm="HS256",
    )
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {tok}"}

    first = client.get("/api/v1/public-data/cnpj/12ABC34501DE35", headers=headers)
    assert first.status_code == 200
    assert first.json()["cached"] is False
    assert first.json()["data"]["legal_name"] == "Empresa Alfa LTDA"

    second = client.get("/api/v1/public-data/cnpj/12ABC34501DE35", headers=headers)
    assert second.status_code == 200
    assert second.json()["cached"] is True
    assert calls["count"] == 1


def test_opencep_fallback_to_viacep_and_three_failure_alert(
    repo: InMemoryPlatformRepository,
    seeded: dict[str, UUID],
) -> None:
    def fallback_handler(request: httpx.Request) -> httpx.Response:
        if "opencep.com" in str(request.url):
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "logradouro": "Praça da Sé",
                "bairro": "Sé",
                "localidade": "São Paulo",
                "uf": "SP",
                "ibge": "3550308",
            },
        )

    settings = Settings(app_env="staging", public_api_failure_alert_threshold=3)
    svc = PublicApiService(
        settings=settings,
        repo=repo,
        http_client=httpx.Client(transport=httpx.MockTransport(fallback_handler)),
    )
    cep_res = svc.lookup_cep("01001000", brand_profile_id=seeded["brand_a"])
    assert cep_res["provider"] == "VIACEP"
    assert cep_res["manual_fallback"] is False
    assert cep_res["data"]["city_name"] == "São Paulo"

    # Now fail both providers 3 times consecutively -> silent fallback + alert
    def fail_all(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    failing_svc = PublicApiService(
        settings=settings,
        repo=repo,
        http_client=httpx.Client(transport=httpx.MockTransport(fail_all)),
    )
    for _ in range(3):
        out = failing_svc.lookup_cep("02002000", brand_profile_id=seeded["brand_a"])
        assert out["manual_fallback"] is True
        assert out["data"] is None

    hb = repo.get_heartbeat("public_api:OPENCEP")
    assert hb is not None
    assert hb["consecutive_failures"] == 3
    notes = repo.list_notifications(seeded["brand_a"])
    assert any(n["client_visible"] is False for n in notes)
    assert any(entry["action"] == "health.public_api_degraded" for entry in repo.list_audit_logs())
