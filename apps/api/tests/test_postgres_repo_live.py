"""Live Supabase integration tests for PostgresPlatformRepository (Marco 3.5).

Every test runs inside a single rolled-back transaction so zero fixtures remain in DB.
"""

from __future__ import annotations

import hashlib
import os
import uuid

import pytest
from app.core.db import current_rls_claims
from app.core.postgres_repository import PostgresPlatformRepository

try:
    import psycopg
    from dotenv import load_dotenv
except ImportError as exc:  # pragma: no cover
    pytest.skip(f"Missing live DB dependencies: {exc}", allow_module_level=True)

load_dotenv(r"c:\GADAP Insta\.env", override=False)
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="DATABASE_URL not configured",
)


def test_postgres_repo_rls_and_style_sheet_snapshot_invalidation() -> None:
    with psycopg.connect(DATABASE_URL, autocommit=False) as conn:
        try:
            org_id = uuid.uuid4()
            brand_id = uuid.uuid4()
            admin_id = uuid.uuid4()
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO auth.users (id, email) VALUES (%s, %s);",
                    (str(admin_id), f"pgrepo-{admin_id.hex[:8]}@example.com"),
                )
                cur.execute(
                    "INSERT INTO public.organizations (id, legal_name, cnpj) "
                    "VALUES (%s, 'PG Org', %s);",
                    (str(org_id), f"PG{admin_id.hex[:12].upper()}"),
                )
                cur.execute(
                    "INSERT INTO public.brand_profiles (id, organization_id, slug, display_name) "
                    "VALUES (%s, %s, %s, 'PG Brand');",
                    (str(brand_id), str(org_id), f"pg-{brand_id.hex[:8]}"),
                )
                cur.execute(
                    "INSERT INTO public.user_profiles (id, full_name, email) "
                    "VALUES (%s, 'PG Admin', %s);",
                    (str(admin_id), f"pgrepo-{admin_id.hex[:8]}@example.com"),
                )
                cur.execute(
                    "INSERT INTO public.brand_memberships (brand_profile_id, user_id, role) "
                    "VALUES (%s, %s, 'ADMIN_MASTER');",
                    (str(brand_id), str(admin_id)),
                )

            pg_repo = PostgresPlatformRepository(DATABASE_URL, conn_override=conn)

            # aal1 ADMIN_MASTER sees zero organizations under FORCE RLS
            token_aal1 = current_rls_claims.set(
                {"sub": str(admin_id), "aal": "aal1", "role": "authenticated"}
            )
            try:
                assert pg_repo.list_organizations() == []
            finally:
                current_rls_claims.reset(token_aal1)

            # aal2 ADMIN_MASTER accesses org, style_sheet, content_item & triggers hash guard
            token_aal2 = current_rls_claims.set(
                {"sub": str(admin_id), "aal": "aal2", "role": "authenticated"}
            )
            try:
                assert any(str(o["id"]) == str(org_id) for o in pg_repo.list_organizations())

                h1 = hashlib.sha256(b"style-v1").hexdigest()
                h2 = hashlib.sha256(b"style-v2").hexdigest()
                snap = hashlib.sha256(b"content-snap").hexdigest()

                sheet1 = pg_repo.create_style_sheet(
                    {
                        "brand_profile_id": brand_id,
                        "name": "Estilo V1",
                        "style_sheet_json": {"palette": {"primary": "#0F172A"}},
                        "style_sheet_hash": h1,
                        "created_by": admin_id,
                    }
                )
                sheet2 = pg_repo.create_style_sheet(
                    {
                        "brand_profile_id": brand_id,
                        "name": "Estilo V2",
                        "style_sheet_json": {"palette": {"primary": "#0F766E"}},
                        "style_sheet_hash": h2,
                        "created_by": admin_id,
                    }
                )
                item = pg_repo.create_content_item(
                    {
                        "brand_profile_id": brand_id,
                        "format": "REEL",
                        "title": "Reel Live PG",
                        "script_body": "Roteiro teste ao vivo",
                        "style_sheet_id": sheet1["id"],
                        "style_sheet_hash": h1,
                        "created_by": admin_id,
                    }
                )
                # Approve editorial
                approved = pg_repo.update_content_item_raw(
                    item["id"],
                    expected_version=item["version"],
                    updates={
                        "status": "PENDING_FINAL",
                        "snapshot_hash": snap,
                        "editorial_approved_by": admin_id,
                    },
                )
                assert approved["status"] == "PENDING_FINAL"

                # Changing style_sheet_hash MUST invalidate snapshot_hash via DB trigger 0009!
                invalidated = pg_repo.update_content_item_raw(
                    item["id"],
                    expected_version=approved["version"],
                    updates={
                        "style_sheet_id": sheet2["id"],
                        "style_sheet_hash": h2,
                    },
                )
                assert invalidated["status"] == "DRAFT"
                assert invalidated["snapshot_hash"] is None
                assert invalidated["editorial_approved_by"] is None
            finally:
                current_rls_claims.reset(token_aal2)
        finally:
            conn.rollback()
