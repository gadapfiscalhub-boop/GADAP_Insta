"""Tests for worker health-check script and proactive health watchdog alerts."""

from __future__ import annotations

import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.config import WorkerSettings
from app.health_watchdog import evaluate_health_alerts


def test_health_check_returns_structured_report(tmp_path: Path) -> None:
    script = Path(__file__).resolve().parent.parent / "scripts" / "health_check.py"
    spec = importlib.util.spec_from_file_location("health_check", script)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    report = mod.run_health_check(WorkerSettings(studio_storage_root=str(tmp_path / "studio")))
    assert report["storage"]["writable"] is True
    assert "ffmpeg" in report["binaries"]
    assert "edge_tts" in report["packages"]
    assert "faster_whisper" in report["packages"]


def test_watchdog_alerts_for_meta_token_worker_and_public_api() -> None:
    now = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)

    alerts_15d = evaluate_health_alerts(
        meta_token_expires_at=now + timedelta(days=12),
        worker_last_heartbeat_at=now - timedelta(minutes=12),
        public_api_heartbeats=[{"service_name": "public_api:BRASILAPI", "consecutive_failures": 3}],
        now_utc=now,
    )
    codes = {a.code for a in alerts_15d}
    assert "meta_token_15d" in codes
    assert "worker_heartbeat_stale" in codes
    assert "public_api_degraded:BRASILAPI" in codes

    alerts_7d = evaluate_health_alerts(
        meta_token_expires_at=now + timedelta(days=5), now_utc=now
    )
    assert {a.code for a in alerts_7d} == {"meta_token_7d"}

    alerts_24h = evaluate_health_alerts(
        meta_token_expires_at=now + timedelta(hours=10), now_utc=now
    )
    assert {a.code for a in alerts_24h} == {"meta_token_24h"}
