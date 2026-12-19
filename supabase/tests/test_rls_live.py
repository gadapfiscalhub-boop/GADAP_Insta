"""Live PostgreSQL / Supabase RLS & Governance integration tests.

Runs ONLY when DATABASE_URL is configured (e.g. in `.env` pointing to dev/staging).
Every test executes inside a rolled-back transaction so no fixtures remain in the DB.
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import datetime, timezone

import pytest

try:
    import psycopg
    from dotenv import load_dotenv
except ImportError as exc:  # pragma: no cover
    pytest.skip(f"Optional live test dependencies missing: {exc}", allow_module_level=True)

load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="DATABASE_URL not configured yet; copy .env.example to .env and set DATABASE_URL to run live RLS tests.",
)

SHA_A = hashlib.sha256(b"snapshot-a").hexdigest()
SHA_B = hashlib.sha256(b"snapshot-b").hexdigest()


@pytest.fixture()
def db_conn():
    with psycopg.connect(DATABASE_URL, autocommit=False) as conn:
        try:
            yield conn
        finally:
            conn.rollback()


def set_jwt_context(cur, user_id: str, aal: str = "aal1") -> None:
    claims = json.dumps({"sub": user_id, "aal": aal, "role": "authenticated"})
    cur.execute("SET LOCAL ROLE authenticated;")
    cur.execute("SELECT set_config('request.jwt.claims', %s, true);", (claims,))


def seed_base_fixture(cur) -> dict[str, str]:
    org_id = str(uuid.uuid4())
    brand_a = str(uuid.uuid4())
    brand_b = str(uuid.uuid4())
    user_admin = str(uuid.uuid4())
    user_editor = str(uuid.uuid4())
    user_approver_1 = str(uuid.uuid4())
    user_approver_2 = str(uuid.uuid4())
    user_client = str(uuid.uuid4())

    cur.execute(
        "INSERT INTO auth.users (id, email) VALUES (%s, %s), (%s, %s), (%s, %s), (%s, %s), (%s, %s);",
        (
            user_admin, f"admin-{user_admin[:8]}@example.test",
            user_editor, f"editor-{user_editor[:8]}@example.test",
            user_approver_1, f"app1-{user_approver_1[:8]}@example.test",
            user_approver_2, f"app2-{user_approver_2[:8]}@example.test",
            user_client, f"client-{user_client[:8]}@example.test",
        ),
    )
    cur.execute(
        "INSERT INTO public.organizations (id, legal_name, cnpj) VALUES (%s, %s, %s);",
        (org_id, "Org Teste LTDA", "12ABC34501DE35"),
    )
    cur.execute(
        "INSERT INTO public.brand_profiles (id, organization_id, slug, display_name, strict_four_eyes, timezone) "
        "VALUES (%s, %s, %s, 'Marca A', true, 'America/Sao_Paulo'), (%s, %s, %s, 'Marca B', true, 'America/Sao_Paulo');",
        (brand_a, org_id, f"marca-a-{brand_a[:6]}", brand_b, org_id, f"marca-b-{brand_b[:6]}"),
    )
    cur.execute(
        "INSERT INTO public.user_profiles (id, full_name, email) VALUES "
        "(%s, 'Admin', %s), (%s, 'Editor', %s), (%s, 'Aprovador 1', %s), (%s, 'Aprovador 2', %s), (%s, 'Cliente', %s);",
        (
            user_admin, f"admin-{user_admin[:8]}@example.test",
            user_editor, f"editor-{user_editor[:8]}@example.test",
            user_approver_1, f"app1-{user_approver_1[:8]}@example.test",
            user_approver_2, f"app2-{user_approver_2[:8]}@example.test",
            user_client, f"client-{user_client[:8]}@example.test",
        ),
    )
    cur.execute(
        "INSERT INTO public.brand_memberships (brand_profile_id, user_id, role) VALUES "
        "(%s, %s, 'ADMIN_MASTER'), (%s, %s, 'EDITOR'), (%s, %s, 'APROVADOR_EDITORIAL'), "
        "(%s, %s, 'APROVADOR_FINAL'), (%s, %s, 'CLIENTE_PORTAL');",
        (
            brand_a, user_admin,
            brand_a, user_editor,
            brand_a, user_approver_1,
            brand_a, user_approver_2,
            brand_a, user_client,
        ),
    )
    return {
        "org_id": org_id,
        "brand_a": brand_a,
        "brand_b": brand_b,
        "user_admin": user_admin,
        "user_editor": user_editor,
        "user_approver_1": user_approver_1,
        "user_approver_2": user_approver_2,
        "user_client": user_client,
    }


def test_cross_brand_isolation(db_conn) -> None:
    with db_conn.cursor() as cur:
        fx = seed_base_fixture(cur)
        cur.execute(
            "INSERT INTO public.content_items (brand_profile_id, format, title, created_by) VALUES (%s, 'REEL', 'Item B', %s);",
            (fx["brand_b"], fx["user_admin"]),
        )
        set_jwt_context(cur, fx["user_editor"], aal="aal1")
        cur.execute("SELECT title FROM public.content_items WHERE brand_profile_id = %s;", (fx["brand_b"],))
        assert cur.fetchall() == []


def test_aal2_required_for_admin_and_finance(db_conn) -> None:
    with db_conn.cursor() as cur:
        fx = seed_base_fixture(cur)
        cur.execute(
            "INSERT INTO public.billing_periods (brand_profile_id, billing_month, total_client_price_cents, total_internal_cost_cents) "
            "VALUES (%s, '2026-12-01', 100000, 30000);",
            (fx["brand_a"],),
        )
        set_jwt_context(cur, fx["user_admin"], aal="aal1")
        cur.execute("SELECT id FROM public.billing_periods WHERE brand_profile_id = %s;", (fx["brand_a"],))
        assert cur.fetchall() == []

        set_jwt_context(cur, fx["user_admin"], aal="aal2")
        cur.execute("SELECT id FROM public.billing_periods WHERE brand_profile_id = %s;", (fx["brand_a"],))
        assert len(cur.fetchall()) == 1


def test_audit_logs_immutable(db_conn) -> None:
    with db_conn.cursor() as cur:
        fx = seed_base_fixture(cur)
        cur.execute(
            "INSERT INTO public.audit_logs (actor_user_id, brand_profile_id, action, resource_type) "
            "VALUES (%s, %s, 'LOGIN', 'session') RETURNING id;",
            (fx["user_admin"], fx["brand_a"]),
        )
        log_id = cur.fetchone()[0]
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            cur.execute("UPDATE public.audit_logs SET action = 'TAMPERED' WHERE id = %s;", (log_id,))
        db_conn.rollback()


def test_strict_four_eyes_and_invalidation_cascade(db_conn) -> None:
    with db_conn.cursor() as cur:
        fx = seed_base_fixture(cur)
        cur.execute(
            "INSERT INTO public.content_items (brand_profile_id, format, title, status, snapshot_hash, editorial_approved_by, editorial_approved_at) "
            "VALUES (%s, 'REEL', 'Peça 1', 'PENDING_FINAL', %s, %s, now()) RETURNING id, version;",
            (fx["brand_a"], SHA_A, fx["user_approver_1"]),
        )
        item_id, _ = cur.fetchone()

        # Same user cannot approve both editorial and final when strict_four_eyes = true
        with pytest.raises(psycopg.errors.CheckViolation):
            cur.execute(
                "UPDATE public.content_items SET final_approved_by = %s, final_approved_at = now() WHERE id = %s;",
                (fx["user_approver_1"], item_id),
            )
        db_conn.rollback()

    with db_conn.cursor() as cur:
        fx = seed_base_fixture(cur)
        cur.execute(
            "INSERT INTO public.content_items (brand_profile_id, format, title, status, snapshot_hash, editorial_approved_by, editorial_approved_at, final_approved_by, final_approved_at) "
            "VALUES (%s, 'REEL', 'Peça 1', 'PENDING_FINAL', %s, %s, now(), %s, now()) RETURNING id, version;",
            (fx["brand_a"], SHA_A, fx["user_approver_1"], fx["user_approver_2"]),
        )
        item_id, version = cur.fetchone()
        cur.execute(
            "INSERT INTO public.publication_schedules (brand_profile_id, content_item_id, scheduled_at_utc, status, idempotency_key, snapshot_hash) "
            "VALUES (%s, %s, now() + interval '1 day', 'SCHEDULED', %s, %s) RETURNING id;",
            (fx["brand_a"], item_id, f"idem-{item_id}", SHA_A),
        )
        sched_id = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO public.render_jobs (brand_profile_id, content_item_id, job_tier, snapshot_hash, content_version, status) "
            "VALUES (%s, %s, 'FINAL_PAID', %s, %s, 'QUEUED') RETURNING id;",
            (fx["brand_a"], item_id, SHA_A, version),
        )
        job_id = cur.fetchone()[0]

        # Post-approval edit resets content to DRAFT, clears snapshot_hash, pauses schedule, cancels render job
        cur.execute("UPDATE public.content_items SET caption_body = 'Editada após aprovação' WHERE id = %s;", (item_id,))
        cur.execute("SELECT status, snapshot_hash FROM public.content_items WHERE id = %s;", (item_id,))
        assert cur.fetchone() == ("DRAFT", None)

        cur.execute("SELECT status FROM public.publication_schedules WHERE id = %s;", (sched_id,))
        assert cur.fetchone() == ("PAUSED_ON_EDIT",)

        cur.execute("SELECT status FROM public.render_jobs WHERE id = %s;", (job_id,))
        assert cur.fetchone() == ("CANCELLED",)

        # Zombie job guard: cancelled job cannot transition to COMPLETED
        with pytest.raises(psycopg.errors.SerializationFailure):
            cur.execute("UPDATE public.render_jobs SET status = 'COMPLETED' WHERE id = %s;", (job_id,))


def test_billing_freeze_and_client_portal_masking(db_conn) -> None:
    with db_conn.cursor() as cur:
        fx = seed_base_fixture(cur)
        cur.execute(
            "INSERT INTO public.content_items (brand_profile_id, format, title) VALUES (%s, 'IMAGE', 'Post') RETURNING id;",
            (fx["brand_a"],),
        )
        item_id = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO public.billing_periods (brand_profile_id, billing_month, status, closed_at, total_client_price_cents, total_internal_cost_cents, total_token_cost_cents, total_margin_cents) "
            "VALUES (%s, '2026-12-01', 'ESTIMATED', NULL, 50000, 15000, 5000, 30000) RETURNING id;",
            (fx["brand_a"],),
        )
        period_id = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO public.billing_items (billing_period_id, brand_profile_id, billing_month, content_item_id, item_title, item_format, unit_price_cents, internal_cost_cents, token_cost_cents) "
            "VALUES (%s, %s, '2026-12-01', %s, 'Post', 'IMAGE', 50000, 15000, 5000);",
            (period_id, fx["brand_a"], item_id),
        )
        cur.execute(
            "UPDATE public.billing_periods SET status = 'CONSOLIDATED', closed_at = now() WHERE id = %s;",
            (period_id,),
        )
        # Consolidated period is immutable
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            cur.execute("UPDATE public.billing_periods SET total_client_price_cents = 999 WHERE id = %s;", (period_id,))
        db_conn.rollback()

    with db_conn.cursor() as cur:
        fx = seed_base_fixture(cur)
        cur.execute(
            "INSERT INTO public.billing_periods (brand_profile_id, billing_month, total_client_price_cents, total_internal_cost_cents, total_token_cost_cents, total_margin_cents) "
            "VALUES (%s, '2026-12-01', 50000, 15000, 5000, 30000);",
            (fx["brand_a"],),
        )
        set_jwt_context(cur, fx["user_client"], aal="aal1")
        # Direct SELECT blocked by RLS
        cur.execute("SELECT id FROM public.billing_periods WHERE brand_profile_id = %s;", (fx["brand_a"],))
        assert cur.fetchall() == []
        # Masked RPC succeeds and exposes only safe columns
        cur.execute("SELECT * FROM public.get_client_portal_billing_periods(%s);", (fx["brand_a"],))
        cols = [desc.name for desc in cur.description]
        rows = cur.fetchall()
        assert len(rows) == 1
        assert "total_internal_cost_cents" not in cols
        assert "total_token_cost_cents" not in cols
        assert "total_margin_cents" not in cols


def test_timezone_rollover_utc_to_sao_paulo(db_conn) -> None:
    with db_conn.cursor() as cur:
        # 2027-01-01 01:30 UTC is 2026-12-31 22:30 in America/Sao_Paulo (-03:00)
        ts = datetime(2027, 1, 1, 1, 30, tzinfo=timezone.utc)
        cur.execute("SELECT public.brand_local_date(%s, 'America/Sao_Paulo'), public.brand_local_month(%s, 'America/Sao_Paulo');", (ts, ts))
        local_date, local_month = cur.fetchone()
        assert str(local_date) == "2026-12-31"
        assert str(local_month) == "2026-12-01"
