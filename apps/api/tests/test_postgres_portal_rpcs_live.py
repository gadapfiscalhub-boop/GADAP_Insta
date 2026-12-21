"""Live Supabase test for all 4 masked Client Portal RPCs under FORCE RLS (rollback)."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import pytest
from app.core.db import current_rls_claims
from app.core.postgres_repository import PostgresPlatformRepository

FORBIDDEN_PORTAL_KEYS = {
    "internal_cost_cents",
    "token_cost_cents",
    "margin_cents",
    "total_internal_cost_cents",
    "total_token_cost_cents",
    "total_margin_cents",
    "prompt_text",
    "technical_logs",
    "frozen_snapshot",
}


def _load_database_url() -> str:
    env_url = os.environ.get("DATABASE_URL", "").strip()
    if env_url:
        return env_url
    root_env = Path(__file__).resolve().parent.parent.parent.parent / ".env"
    if root_env.is_file():
        for line in root_env.read_text(encoding="utf-8").splitlines():
            if line.startswith("DATABASE_URL="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


@pytest.mark.skipif(not _load_database_url(), reason="DATABASE_URL not configured")
def test_client_portal_rpcs_live_masked_under_rls() -> None:
    db_url = _load_database_url()
    org_id = uuid4()
    brand_id = uuid4()
    cli_id: UUID = uuid4()
    item_id = uuid4()
    period_id = uuid4()
    suffix = str(uuid4())[:8]

    with psycopg.connect(db_url, autocommit=False) as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO public.organizations (id, legal_name, trade_name, cnpj)
                    VALUES (%s, %s, %s, %s);
                    """,
                    (
                        str(org_id),
                        f"Org Portal {suffix}",
                        f"Portal {suffix}",
                        f"99887766{suffix[:6].upper()}".ljust(14, "0"),
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO public.brand_profiles (id, organization_id, display_name, slug)
                    VALUES (%s, %s, %s, %s);
                    """,
                    (str(brand_id), str(org_id), f"Marca Portal {suffix}", f"portal-{suffix}"),
                )
                cur.execute(
                    """
                    INSERT INTO auth.users (id, email, aud, role)
                    VALUES (%s, %s, 'authenticated', 'authenticated');
                    """,
                    (str(cli_id), f"cli_{suffix}@example.com"),
                )
                cur.execute(
                    """
                    INSERT INTO public.user_profiles (id, full_name, email)
                    VALUES (%s, 'Cliente Live', %s);
                    """,
                    (str(cli_id), f"cli_{suffix}@example.com"),
                )
                cur.execute(
                    """
                    INSERT INTO public.brand_memberships (brand_profile_id, user_id, role, status)
                    VALUES (%s, %s, 'CLIENTE_PORTAL', 'ACTIVE');
                    """,
                    (str(brand_id), str(cli_id)),
                )
                cur.execute(
                    """
                    INSERT INTO public.content_items (
                      id, brand_profile_id, format, title, caption_body, status, created_by
                    ) VALUES (%s, %s, 'REEL', 'Peça Portal Live', 'Legenda ok', 'DRAFT', %s);
                    """,
                    (str(item_id), str(brand_id), str(cli_id)),
                )
                cur.execute(
                    """
                    INSERT INTO public.billing_periods (
                      id, brand_profile_id, billing_month, status,
                      total_client_price_cents, total_internal_cost_cents,
                      total_token_cost_cents, total_margin_cents
                    ) VALUES (
                      %s, %s, '2026-11-01', 'ESTIMATED',
                      50000, 3000, 1000, 46000
                    );
                    """,
                    (str(period_id), str(brand_id)),
                )
                cur.execute(
                    """
                    INSERT INTO public.billing_items (
                      billing_period_id, brand_profile_id, billing_month, content_item_id,
                      item_title, item_format, unit_price_cents,
                      internal_cost_cents, token_cost_cents
                    ) VALUES (
                      %s, %s, '2026-11-01', %s, 'Peça Portal Live', 'REEL',
                      50000, 3000, 1000
                    );
                    """,
                    (str(period_id), str(brand_id), str(item_id)),
                )
                cur.execute(
                    """
                    UPDATE public.billing_periods
                       SET status = 'CONSOLIDATED',
                           closed_at = %s
                     WHERE id = %s;
                    """,
                    (datetime.now(UTC), str(period_id)),
                )
                cur.execute(
                    """
                    INSERT INTO public.notifications (
                      brand_profile_id, category, title, body, client_visible
                    ) VALUES
                      (%s, 'SYSTEM', 'Interno Secreto', 'Só equipe', false),
                      (%s, 'BILLING', 'Extrato Fechado', 'Visível ao cliente', true);
                    """,
                    (str(brand_id), str(brand_id)),
                )

            token = current_rls_claims.set(
                {"sub": str(cli_id), "aal": "aal1", "role": "authenticated"}
            )
            try:
                repo = PostgresPlatformRepository(db_url, conn_override=conn)

                periods = repo.get_client_portal_billing_periods(brand_id)
                assert len(periods) == 1
                assert set(periods[0].keys()).intersection(FORBIDDEN_PORTAL_KEYS) == set()
                assert periods[0]["total_client_price_cents"] == 50000

                items = repo.get_client_portal_billing_items(brand_id, "2026-11-01")
                assert len(items) == 1
                assert set(items[0].keys()).intersection(FORBIDDEN_PORTAL_KEYS) == set()
                assert items[0]["unit_price_cents"] == 50000

                contents = repo.get_client_portal_content_items(brand_id)
                assert len(contents) == 1
                assert set(contents[0].keys()).intersection(FORBIDDEN_PORTAL_KEYS) == set()

                notifs = repo.get_client_portal_notifications(brand_id)
                assert len(notifs) == 1
                assert notifs[0]["title"] == "Extrato Fechado"
            finally:
                current_rls_claims.reset(token)
        finally:
            conn.rollback()
