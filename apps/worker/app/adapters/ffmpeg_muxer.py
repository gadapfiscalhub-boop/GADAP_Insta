"""FFmpeg muxer adapter — STRICT `shell=False`, .ass file path, real terminate()."""

from __future__ import annotations

import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class FfmpegCancelledError(RuntimeError):
    """Raised when an active FFmpeg render is cancelled mid-execution."""


class FfmpegExecutionError(RuntimeError):
    """Raised when FFmpeg exits with a non-zero status or times out."""


@dataclass(frozen=True)
class MuxResult:
    output_path: Path
    width: int
    height: int
    duration_seconds: float
    codec: str
    command: list[str]
    used_shell: bool = False


class FfmpegMuxerAdapter(Protocol):
    def mux(
        self,
        *,
        frame_paths: list[Path],
        audio_path: Path,
        ass_subtitle_path: Path,
        output_path: Path,
        width: int,
        height: int,
        fps: int = 30,
        duration_seconds: float = 2.0,
        timeout_seconds: int = 180,
        cancel_event: threading.Event | None = None,
    ) -> MuxResult: ...


def build_ffmpeg_command(
    *,
    ffmpeg_path: str,
    frame_path: Path,
    audio_path: Path,
    ass_subtitle_path: Path,
    output_path: Path,
    width: int,
    height: int,
    fps: int = 30,
) -> list[str]:
    """Build argv list safely without raw user text interpolation (shell=False)."""
    # Pass subtitles strictly via file path; escape colons/backslashes for libass filter
    safe_ass = str(ass_subtitle_path.resolve()).replace("\\", "/").replace(":", r"\:")
    vf = (
        f"scale={int(width)}:{int(height)}:force_original_aspect_ratio=decrease,"
        f"pad={int(width)}:{int(height)}:(ow-iw)/2:(oh-ih)/2,ass='{safe_ass}'"
    )
    return [
        ffmpeg_path,
        "-y",
        "-loop",
        "1",
        "-i",
        str(frame_path.resolve()),
        "-i",
        str(audio_path.resolve()),
        "-vf",
        vf,
        "-r",
        str(int(fps)),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        "-movflags",
        "+faststart",
        str(output_path.resolve()),
    ]


class SubprocessFfmpegMuxer:
    """Runs FFmpeg with `shell=False`, timeout watchdog and real `terminate()`."""

    def __init__(self, ffmpeg_path: str = "ffmpeg") -> None:
        self.ffmpeg_path = ffmpeg_path

    def mux(
        self,
        *,
        frame_paths: list[Path],
        audio_path: Path,
        ass_subtitle_path: Path,
        output_path: Path,
        width: int,
        height: int,
        fps: int = 30,
        duration_seconds: float = 2.0,
        timeout_seconds: int = 180,
        cancel_event: threading.Event | None = None,
    ) -> MuxResult:
        if not frame_paths:
            raise FfmpegExecutionError("No frames supplied for FFmpeg muxing.")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = build_ffmpeg_command(
            ffmpeg_path=self.ffmpeg_path,
            frame_path=frame_paths[0],
            audio_path=audio_path,
            ass_subtitle_path=ass_subtitle_path,
            output_path=output_path,
            width=width,
            height=height,
            fps=fps,
        )
        proc = subprocess.Popen(
            cmd,
            shell=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.monotonic() + max(1, timeout_seconds)
        while proc.poll() is None:
            if cancel_event is not None and cancel_event.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                raise FfmpegCancelledError("FFmpeg terminated due to content cancellation.")
            if time.monotonic() > deadline:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                raise FfmpegExecutionError("FFmpeg execution timed out.")
            time.sleep(0.1)

        if proc.returncode != 0:
            raise FfmpegExecutionError(f"FFmpeg exited with code {proc.returncode}.")

        return MuxResult(
            output_path=output_path,
            width=width,
            height=height,
            duration_seconds=duration_seconds,
            codec="h264",
            command=cmd,
            used_shell=False,
        )


class MockFfmpegMuxerAdapter:
    """Offline FFmpeg mock that records argv, enforces `shell=False` and supports terminate()."""

    def __init__(self, *, steps: int = 1, step_sleep: float = 0.0) -> None:
        self.steps = max(1, steps)
        self.step_sleep = max(0.0, step_sleep)
        self.commands: list[list[str]] = []
        self.terminated: bool = False

    def mux(
        self,
        *,
        frame_paths: list[Path],
        audio_path: Path,
        ass_subtitle_path: Path,
        output_path: Path,
        width: int,
        height: int,
        fps: int = 30,
        duration_seconds: float = 2.0,
        timeout_seconds: int = 180,
        cancel_event: threading.Event | None = None,
    ) -> MuxResult:
        del timeout_seconds
        cmd = build_ffmpeg_command(
            ffmpeg_path="ffmpeg",
            frame_path=frame_paths[0],
            audio_path=audio_path,
            ass_subtitle_path=ass_subtitle_path,
            output_path=output_path,
            width=width,
            height=height,
            fps=fps,
        )
        self.commands.append(cmd)
        for _ in range(self.steps):
            if cancel_event is not None and cancel_event.is_set():
                self.terminated = True
                raise FfmpegCancelledError("Mock FFmpeg terminated on cancel_event.")
            if self.step_sleep > 0:
                time.sleep(self.step_sleep)
        # Minimal valid ISO BMFF ftyp MP4 header bytes for magic-byte verification
        mp4_stub = (
            b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2mp41"
            + b"\x00\x00\x00\x08free"
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(mp4_stub)
        return MuxResult(
            output_path=output_path,
            width=width,
            height=height,
            duration_seconds=duration_seconds,
            codec="h264",
            command=cmd,
            used_shell=False,
        )
