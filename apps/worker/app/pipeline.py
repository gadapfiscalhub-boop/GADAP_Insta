"""Programmatic Reel rendering pipeline with zombie checkpoints & temp cleanup."""

from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from uuid import UUID

from app.adapters.ffmpeg_muxer import FfmpegCancelledError, FfmpegMuxerAdapter
from app.adapters.frame_composer import FrameComposerAdapter
from app.adapters.transcriber import TranscriberAdapter
from app.adapters.tts import AudioFallbackMode, TtsAdapter
from app.config import WorkerSettings
from app.db_queue import ClaimedRenderJob, WorkerQueue
from app.fallback_zip import build_public_manifest
from app.r2_client import R2Uploader, RetentionClass, build_brand_r2_key
from app.storage import BrandStorageSandbox
from app.subtitles import generate_ass, generate_srt
from app.user_messages import catalog as msg

PipelineOutcome = Literal["COMPLETED", "CANCELLED", "FAILED", "IDLE"]


@dataclass(frozen=True)
class PipelineRunResult:
    outcome: PipelineOutcome
    job_id: UUID | None = None
    media_asset_id: UUID | None = None
    r2_key: str | None = None
    retention_class: RetentionClass | None = None
    width: int | None = None
    height: int | None = None
    reason: str | None = None
    temp_cleaned: bool = False
    used_tts_fallback: bool = False


class ReelRenderPipeline:
    """Orchestrates TTS -> Whisper -> Frames -> FFmpeg -> R2 with strict isolation."""

    def __init__(
        self,
        *,
        settings: WorkerSettings,
        queue: WorkerQueue,
        storage: BrandStorageSandbox,
        tts: TtsAdapter,
        transcriber: TranscriberAdapter,
        composer: FrameComposerAdapter,
        muxer: FfmpegMuxerAdapter,
        r2: R2Uploader,
    ) -> None:
        self.settings = settings
        self.queue = queue
        self.storage = storage
        self.tts = tts
        self.transcriber = transcriber
        self.composer = composer
        self.muxer = muxer
        self.r2 = r2

    def cleanup_orphans_on_boot(self) -> int:
        return self.storage.cleanup_orphan_temp_work(
            max_age_seconds=self.settings.orphan_temp_max_age_seconds
        )

    def _resolution_and_retention(self, job_tier: str) -> tuple[int, int, RetentionClass]:
        if job_tier == "FINAL_PAID":
            return (1080, 1920, "FINAL_PACKAGE_24M")
        return (540, 960, "PREVIEW_30D")

    def _assert_checkpoint(self, job_id: UUID, stage: str, logs: list[str]) -> str | None:
        state = self.queue.check_render_job_valid(job_id)
        if state is None:
            logs.append(f"[{stage}] job_not_found")
            return "JOB_NOT_FOUND"
        if state.requires_voice_or_image_consent and not state.has_active_lgpd:
            logs.append(f"[{stage}] lgpd_consent_missing")
            return "LGPD_CONSENT_REQUIRED"
        if not state.is_valid:
            reason = state.cancel_reason or "ZOMBIE_OR_SNAPSHOT_INVALIDATED"
            logs.append(f"[{stage}] checkpoint_failed:{reason}")
            return reason
        logs.append(f"[{stage}] checkpoint_ok")
        return None

    def process_next(
        self, *, cancel_event: threading.Event | None = None
    ) -> PipelineRunResult:
        job = self.queue.claim_next_render_job(self.settings.worker_id)
        if job is None:
            return PipelineRunResult(outcome="IDLE")
        return self.process_job(job, cancel_event=cancel_event)

    def process_job(
        self,
        job: ClaimedRenderJob,
        *,
        cancel_event: threading.Event | None = None,
    ) -> PipelineRunResult:
        logs: list[str] = [f"tier={job.job_tier} format={job.content_format}"]
        width, height, retention = self._resolution_and_retention(job.job_tier)
        style_sheet = job.style_sheet_json or {}
        temp_dir = self.storage.job_temp_dir(job.brand_profile_id, job.job_id)
        used_tts_fallback = False

        try:
            # Stage 0: Pre-flight zombie & LGPD check
            abort = self._assert_checkpoint(job.job_id, "PRE", logs)
            if abort:
                self.queue.fail_or_cancel_render_job(
                    job_id=job.job_id,
                    status="CANCELLED",
                    reason=abort,
                    technical_logs="\n".join(logs),
                )
                return PipelineRunResult(
                    outcome="CANCELLED",
                    job_id=job.job_id,
                    reason=msg.WORKER_LGPD_CONSENT_REQUIRED
                    if abort == "LGPD_CONSENT_REQUIRED"
                    else msg.WORKER_JOB_CANCELLED_ON_EDIT,
                    temp_cleaned=True,
                )

            # Stage 1: TTS (edge-tts PT-BR with fallback mode)
            voice = str(style_sheet.get("tts_voice") or "pt-BR-FranciscaNeural")
            raw_mode = str(style_sheet.get("audio_fallback_mode") or "UPLOADED_RAW")
            if raw_mode == "LOCAL_OFFLINE_TTS":
                fallback_mode: AudioFallbackMode = "LOCAL_OFFLINE_TTS"
            elif raw_mode == "SILENT_CAPTIONS":
                fallback_mode = "SILENT_CAPTIONS"
            else:
                fallback_mode = "UPLOADED_RAW"
            uploaded_audio: Path | None = None
            raw_audio_candidate = self.storage.resolve_brand_path(
                job.brand_profile_id, "raw_media", f"{job.content_item_id}.wav"
            )
            if raw_audio_candidate.is_file():
                uploaded_audio = raw_audio_candidate

            audio_path = temp_dir / "narration.wav"
            tts_res = self.tts.synthesize(
                text=job.script_body or job.title,
                voice=voice,
                output_path=audio_path,
                timeout_seconds=self.settings.tts_timeout_seconds,
                fallback_mode=fallback_mode,
                uploaded_raw_audio=uploaded_audio,
            )
            used_tts_fallback = tts_res.used_fallback
            logs.append(f"[TTS] provider={tts_res.provider} fallback={tts_res.used_fallback}")

            abort = self._assert_checkpoint(job.job_id, "POST_TTS", logs)
            if abort:
                self.queue.fail_or_cancel_render_job(
                    job_id=job.job_id,
                    status="CANCELLED",
                    reason=abort,
                    technical_logs="\n".join(logs),
                )
                return PipelineRunResult(
                    outcome="CANCELLED",
                    job_id=job.job_id,
                    reason=abort,
                    temp_cleaned=True,
                    used_tts_fallback=used_tts_fallback,
                )

            # Stage 2: Whisper word timestamps -> .srt / .ass
            words = self.transcriber.transcribe(
                audio_path=tts_res.audio_path,
                script_text=job.script_body or job.title,
                duration_seconds=tts_res.duration_seconds,
                language="pt",
                timeout_seconds=self.settings.whisper_timeout_seconds,
            )
            srt_path = temp_dir / "captions.srt"
            ass_path = temp_dir / "captions.ass"
            srt_path.write_text(generate_srt(words), encoding="utf-8")
            ass_path.write_text(
                generate_ass(words, style_sheet, width=width, height=height),
                encoding="utf-8",
            )
            logs.append(f"[WHISPER] words={len(words)}")

            abort = self._assert_checkpoint(job.job_id, "POST_WHISPER", logs)
            if abort:
                self.queue.fail_or_cancel_render_job(
                    job_id=job.job_id,
                    status="CANCELLED",
                    reason=abort,
                    technical_logs="\n".join(logs),
                )
                return PipelineRunResult(
                    outcome="CANCELLED",
                    job_id=job.job_id,
                    reason=abort,
                    temp_cleaned=True,
                    used_tts_fallback=used_tts_fallback,
                )

            # Stage 3: Programmatic 9:16 Frame Composer
            frames_dir = temp_dir / "frames"
            frames = self.composer.compose_frames(
                title=job.title,
                script_text=job.script_body,
                style_sheet=style_sheet,
                width=width,
                height=height,
                output_dir=frames_dir,
                duration_seconds=tts_res.duration_seconds,
            )
            logs.append(f"[FRAMES] count={len(frames)} size={width}x{height}")

            abort = self._assert_checkpoint(job.job_id, "POST_FRAMES", logs)
            if abort:
                self.queue.fail_or_cancel_render_job(
                    job_id=job.job_id,
                    status="CANCELLED",
                    reason=abort,
                    technical_logs="\n".join(logs),
                )
                return PipelineRunResult(
                    outcome="CANCELLED",
                    job_id=job.job_id,
                    reason=abort,
                    temp_cleaned=True,
                    used_tts_fallback=used_tts_fallback,
                )

            # Stage 4: FFmpeg Mux (shell=False + sanitized .ass path + cancel_event)
            export_name = f"{job.job_id}.mp4"
            export_path = self.storage.resolve_brand_path(
                job.brand_profile_id, "exports", export_name
            )
            fps = int(style_sheet.get("target_fps") or 30)
            mux_res = self.muxer.mux(
                frame_paths=frames,
                audio_path=tts_res.audio_path,
                ass_subtitle_path=ass_path,
                output_path=export_path,
                width=width,
                height=height,
                fps=fps,
                duration_seconds=tts_res.duration_seconds,
                timeout_seconds=self.settings.ffmpeg_timeout_seconds,
                cancel_event=cancel_event,
            )
            logs.append(
                f"[FFMPEG] codec={mux_res.codec} used_shell={mux_res.used_shell} fps={fps}"
            )

            abort = self._assert_checkpoint(job.job_id, "POST_FFMPEG", logs)
            if abort:
                export_path.unlink(missing_ok=True)
                self.queue.fail_or_cancel_render_job(
                    job_id=job.job_id,
                    status="CANCELLED",
                    reason=abort,
                    technical_logs="\n".join(logs),
                )
                return PipelineRunResult(
                    outcome="CANCELLED",
                    job_id=job.job_id,
                    reason=abort,
                    temp_cleaned=True,
                    used_tts_fallback=used_tts_fallback,
                )

            # Stage 5: Upload to Cloudflare R2 & complete atomically
            folder = "previews" if retention == "PREVIEW_30D" else "exports"
            r2_key = build_brand_r2_key(job.brand_profile_id, folder, export_name)
            upload_res = self.r2.upload_file(
                brand_profile_id=job.brand_profile_id,
                r2_key=r2_key,
                local_path=export_path,
                content_type="video/mp4",
                retention_class=retention,
            )
            sha = hashlib.sha256(export_path.read_bytes()).hexdigest()
            manifest = build_public_manifest(
                content_title=job.title,
                content_format=job.content_format,
                caption_body=job.caption_body,
                scheduled_at_utc="",
                brand_timezone="America/Sao_Paulo",
                media_filename=export_name,
                media_sha256=sha,
            )
            asset_id = self.queue.complete_render_job(
                job_id=job.job_id,
                r2_key=upload_res.r2_key,
                retention_class=retention,
                expires_at=upload_res.expires_at,
                detected_mime="video/mp4",
                file_size_bytes=upload_res.file_size_bytes,
                duration_seconds=mux_res.duration_seconds,
                codec=mux_res.codec,
                width=width,
                height=height,
                sha256_checksum=upload_res.sha256_checksum,
                public_manifest=manifest,
                technical_logs="\n".join(logs),
            )
            self.queue.upsert_worker_heartbeat(
                service_name="ffmpeg_worker",
                consecutive_failures=0,
                last_error=None,
                metadata={"last_job_id": str(job.job_id), "tier": job.job_tier},
            )
            return PipelineRunResult(
                outcome="COMPLETED",
                job_id=job.job_id,
                media_asset_id=asset_id,
                r2_key=upload_res.r2_key,
                retention_class=retention,
                width=width,
                height=height,
                temp_cleaned=True,
                used_tts_fallback=used_tts_fallback,
            )
        except FfmpegCancelledError as exc:
            logs.append(f"[FFMPEG] cancelled:{exc}")
            self.queue.fail_or_cancel_render_job(
                job_id=job.job_id,
                status="CANCELLED",
                reason="CANCELLED_DURING_FFMPEG",
                technical_logs="\n".join(logs),
            )
            return PipelineRunResult(
                outcome="CANCELLED",
                job_id=job.job_id,
                reason="CANCELLED_DURING_FFMPEG",
                temp_cleaned=True,
                used_tts_fallback=used_tts_fallback,
            )
        except Exception as exc:
            logs.append(f"[ERROR] {type(exc).__name__}:{exc}")
            self.queue.fail_or_cancel_render_job(
                job_id=job.job_id,
                status="FAILED",
                reason=type(exc).__name__,
                technical_logs="\n".join(logs),
            )
            self.queue.upsert_worker_heartbeat(
                service_name="ffmpeg_worker",
                consecutive_failures=1,
                last_error=str(exc)[:200],
                metadata={"last_job_id": str(job.job_id)},
            )
            return PipelineRunResult(
                outcome="FAILED",
                job_id=job.job_id,
                reason=str(exc)[:200],
                temp_cleaned=True,
                used_tts_fallback=used_tts_fallback,
            )
        finally:
            # Mandatory temp_work cleanup on success, cancellation or failure
            self.storage.cleanup_temp_work(job.brand_profile_id, job.job_id)
