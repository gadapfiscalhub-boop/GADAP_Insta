"""Tests for Billing snapshots, Client Portal masking, Bell isolation & Ctrl+K filtering."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.core.repository import InMemoryPlatformRepository
from fastapi.testclient import TestClient

FORBIDDEN_PORTAL_KEYS = {
    "internal_cost_cents",
    "token_cost_cents",
    "margin_cents",
    "total_internal_cost_cents",
    "total_token_cost_cents",
    "total_margin_cents",
    "prompt_text",
    "style_sheet_json",
    "technical_logs",
    "token_input_count",
    "token_output_count",
    "frozen_snapshot",
    "vault_secret_ref",
}


def _collect_keys(payload: Any, found: set[str] | None = None) -> set[str]:
    acc = found if found is not None else set()
    if isinstance(payload, dict):
        for k, v in payload.items():
            acc.add(str(k))
            _collect_keys(v, acc)
    elif isinstance(payload, list):
        for elem in payload:
            _collect_keys(elem, acc)
    return acc


def _seed_billing_and_portal(
    repo: InMemoryPlatformRepository, make_jwt: Any
) -> dict[str, Any]:
    org = repo.create_organization(
        {"legal_name": "Agência Billing LTDA", "trade_name": "Billing", "cnpj": "33444555000199"}
    )
    brand_a = repo.create_brand(
        {
            "organization_id": org["id"],
            "display_name": "Marca Alpha",
            "slug": f"alpha-{str(uuid4())[:6]}",
            "timezone": "America/Sao_Paulo",
        }
    )
    brand_b = repo.create_brand(
        {
            "organization_id": org["id"],
            "display_name": "Marca Beta",
            "slug": f"beta-{str(uuid4())[:6]}",
            "timezone": "America/Sao_Paulo",
        }
    )

    u_fin = uuid4()
    u_cli = uuid4()
    u_fin_aal1 = uuid4()
    repo.upsert_user_profile(user_id=u_fin, full_name="Gestor Fin", email="fin6@example.com")
    repo.upsert_user_profile(user_id=u_cli, full_name="Cliente Portal", email="cli6@example.com")
    repo.upsert_user_profile(user_id=u_fin_aal1, full_name="Fin AAL1", email="fin1@example.com")
    repo.upsert_brand_membership(
        brand_profile_id=brand_a["id"], user_id=u_fin, role="FINANCEIRO"
    )
    repo.upsert_brand_membership(
        brand_profile_id=brand_a["id"], user_id=u_cli, role="CLIENTE_PORTAL"
    )
    repo.upsert_brand_membership(
        brand_profile_id=brand_a["id"], user_id=u_fin_aal1, role="FINANCEIRO"
    )

    # Price rule effective 2026-11-01: R$ 500,00 per REEL
    repo.upsert_pricing_rule(
        {
            "brand_profile_id": brand_a["id"],
            "format": "REEL",
            "unit_price_cents": 50000,
            "effective_from": "2026-11-01",
        }
    )
    season = repo.create_season(
        {"brand_profile_id": brand_a["id"], "title": "Temporada 1", "season_number": 1}
    )

    item = repo.create_content_item(
        {
            "brand_profile_id": brand_a["id"],
            "season_id": season["id"],
            "format": "REEL",
            "title": "Reel Virada de Mês",
            "caption_body": "Legenda pública",
        }
    )
    # Mark published at 2026-12-01T01:30:00Z == 2026-11-30T22:30:00-03:00 (must land in 2026-11)
    repo.content_items[item["id"]]["status"] = "PUBLISHED"
    repo.content_items[item["id"]]["published_at"] = datetime(2026, 12, 1, 1, 30, tzinfo=UTC)
    repo.create_agent_run(
        {
            "brand_profile_id": brand_a["id"],
            "content_item_id": item["id"],
            "agent_code": "AG-01",
            "prompt_text": "PROMPT SECRETO INTERNO",
            "internal_cost_cents": 1200,
            "technical_logs": "internal trace",
        }
    )
    repo.render_jobs[uuid4()] = {
        "id": uuid4(),
        "brand_profile_id": brand_a["id"],
        "content_item_id": item["id"],
        "job_tier": "FINAL_PAID",
        "status": "COMPLETED",
        "internal_cost_cents": 3500,
        "content_version": 1,
    }

    # Internal-only vs client-visible notifications + cross-brand noise
    n_internal = repo.create_notification(
        {
            "brand_profile_id": brand_a["id"],
            "category": "SYSTEM",
            "title": "Alerta interno FFmpeg",
            "body": "Detalhe técnico interno",
            "client_visible": False,
        }
    )
    n_client = repo.create_notification(
        {
            "brand_profile_id": brand_a["id"],
            "category": "APPROVALS",
            "title": "Conteúdo aprovado",
            "body": "Disponível para acompanhamento",
            "client_visible": True,
        }
    )
    repo.create_notification(
        {
            "brand_profile_id": brand_b["id"],
            "category": "CRITICAL",
            "title": "Outro cliente",
            "body": "Não deve vazar",
            "client_visible": True,
        }
    )

    return {
        "brand_a": brand_a["id"],
        "brand_b": brand_b["id"],
        "item_id": item["id"],
        "n_internal": n_internal["id"],
        "n_client": n_client["id"],
        "hdr_fin": {
            "Authorization": f"Bearer {make_jwt(u_fin, aal='aal2')}",
            "X-Brand-Profile-Id": str(brand_a["id"]),
        },
        "hdr_fin_aal1": {
            "Authorization": f"Bearer {make_jwt(u_fin_aal1, aal='aal1')}",
            "X-Brand-Profile-Id": str(brand_a["id"]),
        },
        "hdr_cli": {
            "Authorization": f"Bearer {make_jwt(u_cli, aal='aal1')}",
            "X-Brand-Profile-Id": str(brand_a["id"]),
        },
    }


def test_billing_timezone_cutoff_snapshot_freeze_and_aal2(
    client: TestClient, repo: InMemoryPlatformRepository, make_jwt: Any
) -> None:
    ctx = _seed_billing_and_portal(repo, make_jwt)

    # 1. aal1 finance user & client portal denied (403 + audited)
    assert (
        client.get("/api/v1/billing/periods", headers=ctx["hdr_fin_aal1"]).status_code == 403
    )
    assert client.get("/api/v1/billing/periods", headers=ctx["hdr_cli"]).status_code == 403

    # 2. Month rollover: 2026-12-01T01:30Z -> 2026-11 in America/Sao_Paulo
    est_dec = client.post(
        "/api/v1/billing/periods/estimate",
        headers=ctx["hdr_fin"],
        json={"billing_month": "2026-12-01"},
    )
    assert est_dec.status_code == 200
    assert est_dec.json()["period"]["total_client_price_cents"] == 0

    est_nov = client.post(
        "/api/v1/billing/periods/estimate",
        headers=ctx["hdr_fin"],
        json={"billing_month": "2026-11-01"},
    )
    assert est_nov.status_code == 200
    period = est_nov.json()["period"]
    assert period["total_client_price_cents"] == 50000
    assert period["total_internal_cost_cents"] == 3500
    assert period["total_token_cost_cents"] == 1200
    assert period["total_margin_cents"] == 45300
    assert est_nov.json()["series_groups"][0]["series_title"] == "Temporada 1"

    # Anti-duplicity: re-estimating does not double-count
    est_nov_again = client.post(
        "/api/v1/billing/periods/estimate",
        headers=ctx["hdr_fin"],
        json={"billing_month": "2026-11-01"},
    )
    assert est_nov_again.json()["period"]["total_client_price_cents"] == 50000

    # 3. Consolidate -> freezes snapshot (Golden Rule #5)
    cons = client.post(
        f"/api/v1/billing/periods/{period['id']}/consolidate",
        headers=ctx["hdr_fin"],
        json={"notify_client": True},
    )
    assert cons.status_code == 200
    assert cons.json()["status"] == "CONSOLIDATED"

    # Price adjustment after consolidation cannot recalculate frozen period (409)
    repo.upsert_pricing_rule(
        {
            "brand_profile_id": ctx["brand_a"],
            "format": "REEL",
            "unit_price_cents": 99000,
            "effective_from": "2026-11-15",
        }
    )
    recalc = client.post(
        "/api/v1/billing/periods/estimate",
        headers=ctx["hdr_fin"],
        json={"billing_month": "2026-11-01"},
    )
    assert recalc.status_code == 409

    # 4. ALL Client Portal endpoints must leak ZERO forbidden keys
    for endpoint in (
        "/api/v1/portal/overview",
        "/api/v1/portal/content",
        "/api/v1/portal/statements",
        "/api/v1/portal/statements/2026-11-01",
        "/api/v1/portal/notifications",
    ):
        resp = client.get(endpoint, headers=ctx["hdr_cli"])
        assert resp.status_code == 200, endpoint
        keys = _collect_keys(resp.json())
        leaked = keys.intersection(FORBIDDEN_PORTAL_KEYS)
        assert leaked == set(), f"{endpoint} leaked forbidden keys: {leaked}"

    stmt_detail = client.get("/api/v1/portal/statements/2026-11-01", headers=ctx["hdr_cli"]).json()
    assert stmt_detail["statement"]["total_client_price_cents"] == 50000
    assert stmt_detail["series_groups"][0]["series_title"] == "Temporada 1"


def test_workspace_bell_and_command_palette_scoping(
    client: TestClient, repo: InMemoryPlatformRepository, make_jwt: Any
) -> None:
    ctx = _seed_billing_and_portal(repo, make_jwt)

    # Client sees ONLY client_visible=True notifications from brand_a
    cli_notifs = client.get("/api/v1/workspace/notifications", headers=ctx["hdr_cli"]).json()
    titles = {n["title"] for n in cli_notifs}
    assert "Conteúdo aprovado" in titles
    assert "Alerta interno FFmpeg" not in titles
    assert "Outro cliente" not in titles

    # Mark notification read
    mark_resp = client.post(
        f"/api/v1/workspace/notifications/{ctx['n_client']}/read",
        headers=ctx["hdr_cli"],
    )
    assert mark_resp.status_code == 200
    assert mark_resp.json()["read_at"] is not None

    # Ctrl+K filtering by role and aal2
    cli_cmd = client.get("/api/v1/workspace/command-search", headers=ctx["hdr_cli"]).json()
    cli_hrefs = {c["href"] for c in cli_cmd["commands"]}
    assert "/portal" in cli_hrefs
    assert "/faturamento" not in cli_hrefs
    assert "/administracao" not in cli_hrefs
    assert "/estudio" not in cli_hrefs

    # Sensitive FINANCEIRO in aal1 is hard-blocked on all business routes (forced MFA onboarding)
    fin_aal1_resp = client.get(
        "/api/v1/workspace/command-search", headers=ctx["hdr_fin_aal1"]
    )
    assert fin_aal1_resp.status_code == 403

    fin_aal2_cmd = client.get("/api/v1/workspace/command-search", headers=ctx["hdr_fin"]).json()
    assert "/faturamento" in {c["href"] for c in fin_aal2_cmd["commands"]}
