"""GADAP Studio Worker daemon entrypoint (`python -m app.main`)."""

from __future__ import annotations

import argparse
import importlib.util
import signal
import threading
from typing import Any

from app.adapters.ffmpeg_muxer import SubprocessFfmpegMuxer
from app.adapters.frame_composer import PillowFrameComposer
from app.adapters.transcriber import (
    FasterWhisperAdapter,
    ProportionalScriptAligner,
    TranscriberAdapter,
)
from app.adapters.tts import EdgeTtsAdapter, FallbackTtsAdapter
from app.config import WorkerSettings
from app.db_queue import PostgresWorkerQueue, WorkerQueue
from app.meta_publisher import HttpMetaGraphPublisher
from app.pipeline import PipelineRunResult, ReelRenderPipeline
from app.publisher_worker import DispatchResult, PublicationDispatcher
from app.r2_client import InMemoryR2Uploader, R2Uploader, SigV4R2Uploader
from app.storage import BrandStorageSandbox


def _build_r2_uploader(settings: WorkerSettings) -> R2Uploader:
    if (
        settings.r2_endpoint
        and settings.r2_bucket_name
        and settings.r2_access_key_id
        and settings.r2_secret_access_key
    ):
        return SigV4R2Uploader(
            endpoint=settings.r2_endpoint,
            bucket_name=settings.r2_bucket_name,
            access_key_id=settings.r2_access_key_id,
            secret_access_key=settings.r2_secret_access_key,
        )
    if settings.is_production:
        raise RuntimeError("Cloudflare R2 credentials are required in production.")
    return InMemoryR2Uploader()


def _build_transcriber() -> TranscriberAdapter:
    if importlib.util.find_spec("faster_whisper") is not None:
        return FasterWhisperAdapter()
    return ProportionalScriptAligner()


def build_runtime(
    settings: WorkerSettings | None = None,
    *,
    queue: WorkerQueue | None = None,
) -> tuple[WorkerSettings, WorkerQueue, ReelRenderPipeline, PublicationDispatcher]:
    cfg = settings or WorkerSettings()
    active_queue: WorkerQueue = queue or PostgresWorkerQueue(cfg.database_url)
    storage = BrandStorageSandbox(
        cfg.storage_root_path,
        max_brand_disk_bytes=cfg.max_brand_disk_bytes,
    )
    r2 = _build_r2_uploader(cfg)
    pipeline = ReelRenderPipeline(
        settings=cfg,
        queue=active_queue,
        storage=storage,
        tts=FallbackTtsAdapter(EdgeTtsAdapter()),
        transcriber=_build_transcriber(),
        composer=PillowFrameComposer(),
        muxer=SubprocessFfmpegMuxer(cfg.ffmpeg_path),
        r2=r2,
    )
    dispatcher = PublicationDispatcher(
        settings=cfg,
        queue=active_queue,
        storage=storage,
        meta_publisher=HttpMetaGraphPublisher(api_version=cfg.meta_graph_api_version),
        r2=r2,
    )
    return cfg, active_queue, pipeline, dispatcher


def run_once(
    *,
    settings: WorkerSettings,
    queue: WorkerQueue,
    pipeline: ReelRenderPipeline,
    dispatcher: PublicationDispatcher,
    cleanup_orphans: bool = False,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    orphans_removed = pipeline.cleanup_orphans_on_boot() if cleanup_orphans else 0
    render_result: PipelineRunResult = pipeline.process_next(cancel_event=cancel_event)
    dispatched: list[DispatchResult] = dispatcher.dispatch_due()
    queue.upsert_worker_heartbeat(
        service_name="ffmpeg_worker",
        consecutive_failures=0,
        last_error=None,
        metadata={
            "worker_id": settings.worker_id,
            "app_env": settings.app_env,
            "last_render_outcome": render_result.outcome,
            "dispatched_count": len(dispatched),
            "orphans_removed": orphans_removed,
        },
    )
    return {
        "orphans_removed": orphans_removed,
        "render_outcome": render_result.outcome,
        "dispatched_count": len(dispatched),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GADAP Studio background worker")
    parser.add_argument("--once", action="store_true", help="Run a single poll cycle and exit")
    parser.add_argument(
        "--poll-seconds",
        type=float,
        default=5.0,
        help="Sleep interval between queue poll cycles",
    )
    args = parser.parse_args(argv)

    cfg, active_queue, pipeline, dispatcher = build_runtime()
    if not cfg.database_url:
        raise RuntimeError("DATABASE_URL must be configured to run the worker daemon.")

    stop_event = threading.Event()

    def _handle_stop(_signum: int, _frame: Any) -> None:
        stop_event.set()

    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)

    first_tick = True
    while not stop_event.is_set():
        run_once(
            settings=cfg,
            queue=active_queue,
            pipeline=pipeline,
            dispatcher=dispatcher,
            cleanup_orphans=first_tick,
            cancel_event=stop_event,
        )
        first_tick = False
        if args.once:
            break
        stop_event.wait(max(0.5, args.poll_seconds))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
