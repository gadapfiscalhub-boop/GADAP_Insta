"""Tests for worker daemon entrypoint (`run_once`, orphan cleanup & heartbeat)."""

from __future__ import annotations

import os
import time
from pathlib import Path
from uuid import uuid4

from app.config import WorkerSettings
from app.db_queue import InMemoryWorkerQueue
from app.main import build_runtime, run_once


def test_worker_daemon_run_once_cleans_orphans_and_updates_heartbeat(tmp_path: Path) -> None:
    settings = WorkerSettings(
        app_env="development",
        worker_id="test-daemon",
        studio_storage_root=str(tmp_path / "studio"),
    )
    queue = InMemoryWorkerQueue()
    cfg, active_queue, pipeline, dispatcher = build_runtime(settings, queue=queue)

    orphan = pipeline.storage.job_temp_dir(uuid4(), uuid4())
    stale_time = time.time() - 7200
    os.utime(orphan, (stale_time, stale_time))

    summary = run_once(
        settings=cfg,
        queue=active_queue,
        pipeline=pipeline,
        dispatcher=dispatcher,
        cleanup_orphans=True,
    )
    assert summary["orphans_removed"] == 1
    assert summary["render_outcome"] == "IDLE"
    assert summary["dispatched_count"] == 0
    assert not orphan.exists()
    assert "ffmpeg_worker" in queue.heartbeats
    assert queue.heartbeats["ffmpeg_worker"]["consecutive_failures"] == 0
