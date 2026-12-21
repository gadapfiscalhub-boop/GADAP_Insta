"""Tests for programmatic Reel pipeline: tiers, TTS fallback, zombie abort & LGPD gate."""

from __future__ import annotations

import threading
from pathlib import Path
from uuid import uuid4

from app.adapters.ffmpeg_muxer import MockFfmpegMuxerAdapter
from app.adapters.frame_composer import MockFrameComposerAdapter
from app.adapters.transcriber import MockTranscriberAdapter
from app.adapters.tts import FallbackTtsAdapter, MockTtsAdapter
from app.config import WorkerSettings
from app.db_queue import InMemoryWorkerQueue
from app.pipeline import ReelRenderPipeline
from app.r2_client import InMemoryR2Uploader
from app.storage import BrandStorageSandbox


def _build_pipeline(
    tmp_path: Path,
    *,
    tts_fail: bool = False,
    muxer: MockFfmpegMuxerAdapter | None = None,
) -> tuple[ReelRenderPipeline, InMemoryWorkerQueue, InMemoryR2Uploader, MockFfmpegMuxerAdapter]:
    settings = WorkerSettings(studio_storage_root=str(tmp_path / "studio"))
    queue = InMemoryWorkerQueue()
    storage = BrandStorageSandbox(settings.storage_root_path)
    r2 = InMemoryR2Uploader()
    active_muxer = muxer or MockFfmpegMuxerAdapter()
    pipeline = ReelRenderPipeline(
        settings=settings,
        queue=queue,
        storage=storage,
        tts=FallbackTtsAdapter(MockTtsAdapter(should_fail=tts_fail)),
        transcriber=MockTranscriberAdapter(),
        composer=MockFrameComposerAdapter(),
        muxer=active_muxer,
        r2=r2,
    )
    return pipeline, queue, r2, active_muxer


def test_economy_preview_540x960_and_final_1080x1920_with_temp_cleanup(tmp_path: Path) -> None:
    pipeline, queue, r2, muxer = _build_pipeline(tmp_path, tts_fail=True)
    brand_id = uuid4()
    item_id = uuid4()
    preview_id = uuid4()
    final_id = uuid4()

    queue.content_items[item_id] = {
        "id": item_id,
        "format": "REEL",
        "title": "Lançamento de Obra",
        "script_body": "Confira o andamento da fundação em três passos.",
        "caption_body": "Legenda pública aprovada",
        "version": 1,
        "snapshot_hash": "a" * 64,
        "requires_voice_or_image_consent": False,
        "style_sheet_json": {
            "audio_fallback_mode": "SILENT_CAPTIONS",
            "tts_voice": "pt-BR-FranciscaNeural",
            "target_fps": 30,
        },
    }
    queue.render_jobs[preview_id] = {
        "id": preview_id,
        "brand_profile_id": brand_id,
        "content_item_id": item_id,
        "job_tier": "ECONOMY_540X960",
        "snapshot_hash": "a" * 64,
        "content_version": 1,
        "status": "QUEUED",
    }

    res1 = pipeline.process_next()
    assert res1.outcome == "COMPLETED"
    assert (res1.width, res1.height) == (540, 960)
    assert res1.retention_class == "PREVIEW_30D"
    assert res1.used_tts_fallback is True
    assert res1.temp_cleaned is True
    assert not (tmp_path / "studio" / str(brand_id) / "temp_work" / str(preview_id)).exists()
    assert len(muxer.commands) == 1
    assert any(arg.endswith("captions.ass") or "captions.ass" in arg for arg in muxer.commands[0])
    assert res1.r2_key in r2.objects

    queue.render_jobs[final_id] = {
        "id": final_id,
        "brand_profile_id": brand_id,
        "content_item_id": item_id,
        "job_tier": "FINAL_PAID",
        "snapshot_hash": "a" * 64,
        "content_version": 1,
        "status": "QUEUED",
    }
    res2 = pipeline.process_next()
    assert res2.outcome == "COMPLETED"
    assert (res2.width, res2.height) == (1080, 1920)
    assert res2.retention_class == "FINAL_PACKAGE_24M"


def test_zombie_job_and_lgpd_gate_abort_and_terminate_ffmpeg(tmp_path: Path) -> None:
    # 1. LGPD required without active consent -> blocked cleanly (temp cleaned)
    pipeline, queue, _r2, _muxer = _build_pipeline(tmp_path)
    brand_id = uuid4()
    item_id = uuid4()
    job_lgpd = uuid4()
    queue.content_items[item_id] = {
        "id": item_id,
        "format": "REEL",
        "title": "Depoimento Cliente",
        "script_body": "Depoimento com voz real.",
        "caption_body": "Legenda",
        "version": 1,
        "snapshot_hash": "b" * 64,
        "requires_voice_or_image_consent": True,
    }
    queue.render_jobs[job_lgpd] = {
        "id": job_lgpd,
        "brand_profile_id": brand_id,
        "content_item_id": item_id,
        "job_tier": "FINAL_PAID",
        "snapshot_hash": "b" * 64,
        "content_version": 1,
        "status": "QUEUED",
    }
    res_lgpd = pipeline.process_next()
    assert res_lgpd.outcome == "CANCELLED"
    assert queue.render_jobs[job_lgpd]["cancel_reason"] == "LGPD_CONSENT_REQUIRED"
    assert not (tmp_path / "studio" / str(brand_id) / "temp_work" / str(job_lgpd)).exists()

    # 2. Mid-FFmpeg cancellation triggers terminate()
    slow_muxer = MockFfmpegMuxerAdapter(steps=2, step_sleep=0.01)
    pipeline2, queue2, _r2b, active_muxer = _build_pipeline(tmp_path / "sub", muxer=slow_muxer)
    queue2.lgpd_active_brands.add(brand_id)
    queue2.content_items[item_id] = dict(queue.content_items[item_id])
    job_cancel = uuid4()
    queue2.render_jobs[job_cancel] = {
        "id": job_cancel,
        "brand_profile_id": brand_id,
        "content_item_id": item_id,
        "job_tier": "FINAL_PAID",
        "snapshot_hash": "b" * 64,
        "content_version": 1,
        "status": "QUEUED",
    }
    cancel_evt = threading.Event()
    cancel_evt.set()
    res_cancel = pipeline2.process_next(cancel_event=cancel_evt)
    assert res_cancel.outcome == "CANCELLED"
    assert active_muxer.terminated is True
    assert queue2.render_jobs[job_cancel]["status"] == "CANCELLED"
