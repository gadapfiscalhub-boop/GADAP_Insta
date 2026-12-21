"""Real media validation: magic bytes, size limit, SHA-256 and ffprobe inspection."""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class MediaValidationError(ValueError):
    """Raised when an input media file fails magic-bytes, size, duration or probe checks."""


ALLOWED_MIMES: frozenset[str] = frozenset(
    {
        "video/mp4",
        "video/quicktime",
        "image/png",
        "image/jpeg",
        "image/webp",
        "audio/wav",
        "audio/mpeg",
        "audio/ogg",
    }
)


@dataclass(frozen=True)
class MediaProbeResult:
    detected_mime: str
    file_size_bytes: int
    sha256_checksum: str
    duration_seconds: float | None
    codec: str | None
    width: int | None
    height: int | None


ProbeRunner = Callable[[list[str], int], dict[str, Any]]


def detect_magic_mime(header: bytes) -> str | None:
    if len(header) >= 12 and header[4:8] == b"ftyp":
        brand = header[8:12]
        if brand == b"qt  ":
            return "video/quicktime"
        return "video/mp4"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "image/webp"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WAVE":
        return "audio/wav"
    if header.startswith(b"ID3") or (
        len(header) >= 2 and header[0] == 0xFF and header[1] in (0xFB, 0xF3, 0xF2)
    ):
        return "audio/mpeg"
    if header.startswith(b"OggS"):
        return "audio/ogg"
    return None


def compute_file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _default_ffprobe_runner(cmd: list[str], timeout_seconds: int) -> dict[str, Any]:
    proc = subprocess.run(
        cmd,
        shell=False,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        check=False,
    )
    if proc.returncode != 0:
        raise MediaValidationError("Falha ao inspecionar metadados de mídia via ffprobe.")
    parsed: dict[str, Any] = json.loads(proc.stdout or "{}")
    return parsed


def validate_media_file(
    path: Path,
    *,
    ffprobe_path: str = "ffprobe",
    timeout_seconds: int = 15,
    max_bytes: int = 104_857_600,
    max_duration_seconds: float = 180.0,
    declared_mime: str | None = None,
    probe_runner: ProbeRunner | None = None,
) -> MediaProbeResult:
    """Validate media integrity pre-queue using magic bytes, checksum and ffprobe."""
    if not path.is_file():
        raise MediaValidationError("Arquivo de mídia não encontrado.")

    size = path.stat().st_size
    if size <= 0:
        raise MediaValidationError("Arquivo de mídia vazio.")
    if size > max_bytes:
        raise MediaValidationError("Arquivo de mídia excede o tamanho máximo permitido.")

    with path.open("rb") as fh:
        header = fh.read(32)

    detected = detect_magic_mime(header)
    if detected is None or detected not in ALLOWED_MIMES:
        raise MediaValidationError("Formato real de mídia não suportado ou inválido.")

    if declared_mime and declared_mime.lower() != detected:
        # Reject MIME spoofing (e.g. executable disguised as .mp4)
        raise MediaValidationError("Tipo declarado diverge da assinatura real do arquivo.")

    sha256 = compute_file_sha256(path)

    duration: float | None = None
    codec: str | None = None
    width: int | None = None
    height: int | None = None

    if detected.startswith("video/") or detected.startswith("audio/"):
        cmd = [
            ffprobe_path,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
        runner = probe_runner or _default_ffprobe_runner
        try:
            probe_data = runner(cmd, timeout_seconds)
        except subprocess.TimeoutExpired as exc:
            raise MediaValidationError("Tempo limite excedido ao validar mídia.") from exc

        fmt = probe_data.get("format") or {}
        raw_dur = fmt.get("duration")
        if raw_dur is not None:
            duration = float(raw_dur)
            if duration > max_duration_seconds:
                raise MediaValidationError("Duração da mídia excede o limite permitido.")

        streams = probe_data.get("streams") or []
        for stream in streams:
            if stream.get("codec_type") == "video":
                codec = str(stream.get("codec_name") or "") or None
                width = int(stream["width"]) if stream.get("width") else None
                height = int(stream["height"]) if stream.get("height") else None
                break
            if stream.get("codec_type") == "audio" and codec is None:
                codec = str(stream.get("codec_name") or "") or None

    return MediaProbeResult(
        detected_mime=detected,
        file_size_bytes=size,
        sha256_checksum=sha256,
        duration_seconds=duration,
        codec=codec,
        width=width,
        height=height,
    )
