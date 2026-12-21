"""Transcription adapter (faster-whisper) with word-level timestamps & fallback."""

from __future__ import annotations

import importlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Protocol

from app.subtitles import WordTimestamp


class TranscriberAdapter(Protocol):
    def transcribe(
        self,
        *,
        audio_path: Path,
        script_text: str,
        duration_seconds: float,
        language: str = "pt",
        timeout_seconds: int = 120,
    ) -> list[WordTimestamp]: ...


def proportional_align_words(script_text: str, duration_seconds: float) -> list[WordTimestamp]:
    """Deterministic fallback word timestamps proportional to total audio duration."""
    tokens = [t.strip() for t in script_text.split() if t.strip()]
    if not tokens:
        return []
    total = max(0.5, float(duration_seconds))
    step = total / len(tokens)
    result: list[WordTimestamp] = []
    for idx, token in enumerate(tokens):
        start = round(idx * step, 3)
        end = round(min(total, (idx + 1) * step), 3)
        result.append(WordTimestamp(word=token, start_seconds=start, end_seconds=end))
    return result


class FasterWhisperAdapter:
    """Word-level transcription using `faster-whisper` with strict timeout."""

    def __init__(self, *, model_size: str = "small", device: str = "cpu") -> None:
        self.model_size = model_size
        self.device = device

    def transcribe(
        self,
        *,
        audio_path: Path,
        script_text: str,
        duration_seconds: float,
        language: str = "pt",
        timeout_seconds: int = 120,
    ) -> list[WordTimestamp]:
        del script_text, duration_seconds
        fw: Any = importlib.import_module("faster_whisper")

        def _run() -> list[WordTimestamp]:
            model = fw.WhisperModel(self.model_size, device=self.device, compute_type="int8")
            segments, _info = model.transcribe(
                str(audio_path),
                language=language,
                word_timestamps=True,
            )
            words: list[WordTimestamp] = []
            for seg in segments:
                for w in getattr(seg, "words", None) or []:
                    token = str(getattr(w, "word", "")).strip()
                    if token:
                        words.append(
                            WordTimestamp(
                                word=token,
                                start_seconds=float(w.start),
                                end_seconds=float(w.end),
                            )
                        )
            return words

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(_run)
            return future.result(timeout=max(1, timeout_seconds))


class ProportionalScriptAligner:
    """Zero-dependency aligner when native Whisper wheels are unavailable."""

    def transcribe(
        self,
        *,
        audio_path: Path,
        script_text: str,
        duration_seconds: float,
        language: str = "pt",
        timeout_seconds: int = 120,
    ) -> list[WordTimestamp]:
        del audio_path, language, timeout_seconds
        return proportional_align_words(script_text, duration_seconds)


class MockTranscriberAdapter:
    def transcribe(
        self,
        *,
        audio_path: Path,
        script_text: str,
        duration_seconds: float,
        language: str = "pt",
        timeout_seconds: int = 120,
    ) -> list[WordTimestamp]:
        del audio_path, language, timeout_seconds
        return proportional_align_words(script_text, duration_seconds)
