"""TTS adapter (edge-tts PT-BR) with graceful fallback modes."""

from __future__ import annotations

import asyncio
import importlib
import io
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

AudioFallbackMode = Literal["UPLOADED_RAW", "LOCAL_OFFLINE_TTS", "SILENT_CAPTIONS"]


@dataclass(frozen=True)
class TtsResult:
    audio_path: Path
    duration_seconds: float
    provider: str
    used_fallback: bool = False


class TtsAdapter(Protocol):
    def synthesize(
        self,
        *,
        text: str,
        voice: str,
        output_path: Path,
        timeout_seconds: int = 60,
        fallback_mode: AudioFallbackMode = "UPLOADED_RAW",
        uploaded_raw_audio: Path | None = None,
    ) -> TtsResult: ...


def write_silent_wav(
    path: Path, *, duration_seconds: float = 2.0, sample_rate: int = 16000
) -> float:
    dur = max(0.5, min(float(duration_seconds), 180.0))
    frame_count = int(round(dur * sample_rate))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * frame_count)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(buf.getvalue())
    return dur


def estimate_speech_duration(text: str) -> float:
    words = len([w for w in text.split() if w.strip()])
    return max(1.0, round(words / 2.5, 2))


class EdgeTtsAdapter:
    """Neural PT-BR voice synthesis via `edge-tts` with strict timeout."""

    def synthesize(
        self,
        *,
        text: str,
        voice: str,
        output_path: Path,
        timeout_seconds: int = 60,
        fallback_mode: AudioFallbackMode = "UPLOADED_RAW",
        uploaded_raw_audio: Path | None = None,
    ) -> TtsResult:
        del fallback_mode, uploaded_raw_audio
        edge_tts: Any = importlib.import_module("edge_tts")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        async def _run() -> None:
            communicate = edge_tts.Communicate(text=text, voice=voice)
            await communicate.save(str(output_path))

        asyncio.run(asyncio.wait_for(_run(), timeout=max(1, timeout_seconds)))
        return TtsResult(
            audio_path=output_path,
            duration_seconds=estimate_speech_duration(text),
            provider="edge_tts",
            used_fallback=False,
        )


class FallbackTtsAdapter:
    """Wraps primary TTS and falls back safely if `edge-tts` has an outage/rate limit."""

    def __init__(
        self,
        primary: TtsAdapter,
        *,
        piper_binary: str = "piper",
    ) -> None:
        self.primary = primary
        self.piper_binary = piper_binary

    def synthesize(
        self,
        *,
        text: str,
        voice: str,
        output_path: Path,
        timeout_seconds: int = 60,
        fallback_mode: AudioFallbackMode = "UPLOADED_RAW",
        uploaded_raw_audio: Path | None = None,
    ) -> TtsResult:
        try:
            return self.primary.synthesize(
                text=text,
                voice=voice,
                output_path=output_path,
                timeout_seconds=timeout_seconds,
                fallback_mode=fallback_mode,
                uploaded_raw_audio=uploaded_raw_audio,
            )
        except Exception:
            if (
                fallback_mode == "UPLOADED_RAW"
                and uploaded_raw_audio
                and uploaded_raw_audio.is_file()
            ):
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_bytes(uploaded_raw_audio.read_bytes())
                return TtsResult(
                    audio_path=output_path,
                    duration_seconds=estimate_speech_duration(text),
                    provider="uploaded_raw_fallback",
                    used_fallback=True,
                )
            if fallback_mode == "LOCAL_OFFLINE_TTS":
                try:
                    output_path.parent.mkdir(parents=True, exist_ok=True)
                    proc = subprocess.run(
                        [self.piper_binary, "--output_file", str(output_path)],
                        shell=False,
                        input=text,
                        text=True,
                        capture_output=True,
                        timeout=max(1, timeout_seconds),
                        check=False,
                    )
                    if proc.returncode == 0 and output_path.is_file():
                        return TtsResult(
                            audio_path=output_path,
                            duration_seconds=estimate_speech_duration(text),
                            provider="piper_local_fallback",
                            used_fallback=True,
                        )
                except Exception:
                    pass
            dur = write_silent_wav(output_path, duration_seconds=estimate_speech_duration(text))
            return TtsResult(
                audio_path=output_path,
                duration_seconds=dur,
                provider="silent_captions_fallback",
                used_fallback=True,
            )


class MockTtsAdapter:
    """Deterministic offline TTS mock writing a valid minimal WAV file."""

    def __init__(self, *, should_fail: bool = False) -> None:
        self.should_fail = should_fail
        self.calls: list[dict[str, Any]] = []

    def synthesize(
        self,
        *,
        text: str,
        voice: str,
        output_path: Path,
        timeout_seconds: int = 60,
        fallback_mode: AudioFallbackMode = "UPLOADED_RAW",
        uploaded_raw_audio: Path | None = None,
    ) -> TtsResult:
        self.calls.append(
            {
                "text": text,
                "voice": voice,
                "timeout_seconds": timeout_seconds,
                "fallback_mode": fallback_mode,
            }
        )
        if self.should_fail:
            raise RuntimeError("simulated_edge_tts_outage")
        dur = write_silent_wav(output_path, duration_seconds=estimate_speech_duration(text))
        return TtsResult(
            audio_path=output_path,
            duration_seconds=dur,
            provider="mock_tts",
            used_fallback=False,
        )
