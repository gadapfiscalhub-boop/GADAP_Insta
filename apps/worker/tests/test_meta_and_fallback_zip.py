"""Tests for Meta non-prod hard block, 30-min retry -> `.ZIP` fallback & manifest hygiene."""

from __future__ import annotations

import json
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from app.config import WorkerSettings
from app.db_queue import InMemoryWorkerQueue
from app.fallback_zip import FORBIDDEN_MANIFEST_KEYS
from app.meta_publisher import MockMetaGraphPublisher
from app.publisher_worker import PublicationDispatcher
from app.r2_client import InMemoryR2Uploader
from app.storage import BrandStorageSandbox


def test_meta_hard_blocked_outside_production(tmp_path: Path) -> None:
    settings = WorkerSettings(app_env="staging", studio_storage_root=str(tmp_path))
    queue = InMemoryWorkerQueue()
    storage = BrandStorageSandbox(settings.storage_root_path)
    meta = MockMetaGraphPublisher()
    r2 = InMemoryR2Uploader()
    dispatcher = PublicationDispatcher(
        settings=settings, queue=queue, storage=storage, meta_publisher=meta, r2=r2
    )

    brand_id = uuid4()
    item_id = uuid4()
    sched_id = uuid4()
    queue.content_items[item_id] = {
        "id": item_id,
        "format": "REEL",
        "title": "Post",
        "caption_body": "Cap",
    }
    queue.schedules[sched_id] = {
        "id": sched_id,
        "brand_profile_id": brand_id,
        "content_item_id": item_id,
        "status": "SCHEDULED",
        "scheduled_at_utc": datetime.now(UTC) - timedelta(minutes=1),
        "idempotency_key": "idem_staging_1",
        "snapshot_hash": "c" * 64,
    }
    results = dispatcher.dispatch_due(now_utc=datetime.now(UTC))
    assert len(results) == 1
    assert results[0].outcome == "BLOCKED_NON_PROD"
    assert meta.attempts == 0
    assert queue.schedules[sched_id]["status"] == "SCHEDULED"


def test_meta_failure_after_30_minutes_creates_sanitized_fallback_zip(tmp_path: Path) -> None:
    settings = WorkerSettings(
        app_env="production",
        studio_storage_root=str(tmp_path),
        meta_fallback_zip_after_minutes=30,
    )
    queue = InMemoryWorkerQueue()
    storage = BrandStorageSandbox(settings.storage_root_path)
    meta = MockMetaGraphPublisher(should_fail=True, fail_code="meta_503")
    r2 = InMemoryR2Uploader()
    dispatcher = PublicationDispatcher(
        settings=settings, queue=queue, storage=storage, meta_publisher=meta, r2=r2
    )

    brand_id = uuid4()
    item_id = uuid4()
    sched_id = uuid4()
    t0 = datetime(2026, 12, 21, 15, 0, tzinfo=UTC)

    queue.content_items[item_id] = {
        "id": item_id,
        "format": "REEL",
        "title": "Reel Executivo",
        "caption_body": "Legenda pública final",
    }
    queue.schedules[sched_id] = {
        "id": sched_id,
        "brand_profile_id": brand_id,
        "content_item_id": item_id,
        "status": "SCHEDULED",
        "scheduled_at_utc": t0,
        "idempotency_key": "idem_prod_retry",
        "snapshot_hash": "d" * 64,
    }

    # First attempt -> retry scheduled
    r1 = dispatcher.dispatch_due(now_utc=t0)
    assert r1[0].outcome == "RETRY_SCHEDULED"
    assert queue.schedules[sched_id]["first_failed_at"] == t0

    # After 31 minutes -> automatic FAILED_FALLBACK `.ZIP` uploaded to R2
    r2_res = dispatcher.dispatch_due(now_utc=t0 + timedelta(minutes=31))
    assert r2_res[0].outcome == "FAILED_FALLBACK"
    assert r2_res[0].fallback_r2_key is not None
    assert r2_res[0].fallback_r2_key in r2.objects

    zip_path = storage.resolve_brand_path(brand_id, "exports", f"fallback_{sched_id}.zip")
    assert zip_path.is_file()
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        assert "legenda.txt" in names
        assert "manifesto_publico.json" in names
        manifest = json.loads(zf.read("manifesto_publico.json").decode("utf-8"))
        for forbidden in FORBIDDEN_MANIFEST_KEYS:
            assert forbidden not in manifest
