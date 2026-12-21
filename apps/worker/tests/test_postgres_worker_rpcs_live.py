"""Live Supabase integration test for `app_worker.*` least-privilege RPCs (rollback)."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from app.db_queue import PostgresWorkerQueue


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
def test_worker_rpcs_claim_validate_complete_and_publish_live() -> None:
    db_url = _load_database_url()
    org_id = uuid4()
    brand_id = uuid4()
    user_a = uuid4()
    user_b = uuid4()
    item_id = uuid4()
    job_id = uuid4()
    sched_id = uuid4()
    snap_hash = "e" * 64
    suffix = str(uuid4())[:8]

    with psycopg.connect(db_url, autocommit=False) as conn:
        try:
            with conn.cursor() as cur:
                # Seed minimal fixture inside rolled-back transaction
                cur.execute(
                    """
                    INSERT INTO public.organizations (id, legal_name, trade_name, cnpj)
                    VALUES (%s, %s, %s, %s);
                    """,
                    (
                        str(org_id),
                        f"Org Worker {suffix}",
                        f"Trade {suffix}",
                        f"12345678{suffix[:6].upper()}".ljust(14, "0"),
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO public.brand_profiles (
                      id, organization_id, display_name, slug, timezone, strict_four_eyes
                    )
                    VALUES (%s, %s, %s, %s, 'America/Sao_Paulo', true);
                    """,
                    (
                        str(brand_id),
                        str(org_id),
                        f"Marca Worker {suffix}",
                        f"marca-worker-{suffix}",
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO auth.users (id, email, aud, role)
                    VALUES (%s, %s, 'authenticated', 'authenticated'),
                           (%s, %s, 'authenticated', 'authenticated');
                    """,
                    (
                        str(user_a),
                        f"wa_{suffix}@example.com",
                        str(user_b),
                        f"wb_{suffix}@example.com",
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO public.user_profiles (id, full_name, email)
                    VALUES (%s, 'Revisor Worker', %s),
                           (%s, 'Aprovador Worker', %s);
                    """,
                    (
                        str(user_a),
                        f"wa_{suffix}@example.com",
                        str(user_b),
                        f"wb_{suffix}@example.com",
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO public.content_items (
                      id, brand_profile_id, format, title, script_body, caption_body,
                      status, version, snapshot_hash,
                      editorial_approved_by, editorial_approved_at,
                      final_approved_by, final_approved_at,
                      requires_voice_or_image_consent, created_by
                    ) VALUES (
                      %s, %s, 'REEL', 'Teste Worker Live', 'Roteiro live teste.', 'Legenda live',
                      'PENDING_FINAL', 1, %s,
                      %s, now(), %s, now(), false, %s
                    );
                    """,
                    (str(item_id), str(brand_id), snap_hash, str(user_a), str(user_b), str(user_a)),
                )
                cur.execute(
                    """
                    INSERT INTO public.render_jobs (
                      id, brand_profile_id, content_item_id, job_tier,
                      snapshot_hash, content_version, status
                    ) VALUES (%s, %s, %s, 'FINAL_PAID', %s, 1, 'QUEUED');
                    """,
                    (str(job_id), str(brand_id), str(item_id), snap_hash),
                )
                cur.execute(
                    """
                    INSERT INTO public.publication_schedules (
                      id, brand_profile_id, content_item_id, scheduled_at_utc,
                      status, idempotency_key, snapshot_hash
                    ) VALUES (%s, %s, %s, %s, 'SCHEDULED', %s, %s);
                    """,
                    (
                        str(sched_id),
                        str(brand_id),
                        str(item_id),
                        datetime.now(UTC) - timedelta(minutes=2),
                        f"idem_live_{suffix}",
                        snap_hash,
                    ),
                )

            queue = PostgresWorkerQueue(db_url, conn_override=conn)

            # 1. Claim + validate + complete render job via app_worker.* RPCs
            claimed = queue.claim_next_render_job("pytest-worker")
            assert claimed is not None
            # Another queued job might exist, so verify our specific job via check_render_job_valid
            if claimed.job_id == job_id:
                state = queue.check_render_job_valid(job_id)
                assert state is not None and state.is_valid is True
                asset_id = queue.complete_render_job(
                    job_id=job_id,
                    r2_key=f"brands/{brand_id}/exports/{job_id}.mp4",
                    retention_class="FINAL_PACKAGE_24M",
                    expires_at=datetime.now(UTC) + timedelta(days=730),
                    detected_mime="video/mp4",
                    file_size_bytes=2048,
                    duration_seconds=10.0,
                    codec="h264",
                    width=1080,
                    height=1920,
                    sha256_checksum="f" * 64,
                    public_manifest={"title": "Teste Worker Live"},
                    technical_logs="ok",
                )
                assert asset_id is not None

            # 2. Heartbeat upsert
            queue.upsert_worker_heartbeat(
                service_name=f"ffmpeg_worker_test_{suffix}",
                consecutive_failures=0,
                last_error=None,
                metadata={"ok": True},
            )

            # 3. Claim due publication & finalize
            due = queue.claim_due_publications(now_utc=datetime.now(UTC), limit=20)
            ours = [p for p in due if p.schedule_id == sched_id]
            assert len(ours) == 1
            assert queue.finalize_publication(
                schedule_id=sched_id,
                status="PUBLISHED",
                external_id=f"ig_live_{suffix}",
                error_code=None,
                first_failed_at=None,
                fallback_zip_asset_id=None,
            )
        finally:
            conn.rollback()
