"""30-minute fallback `.ZIP` packager with strictly sanitized public manifest."""

from __future__ import annotations

import hashlib
import json
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# Fields NEVER allowed in the public manifest (Rule: zero leak of internal data)
FORBIDDEN_MANIFEST_KEYS: frozenset[str] = frozenset(
    {
        "prompt_text",
        "style_sheet",
        "style_sheet_json",
        "style_sheet_hash",
        "internal_cost_cents",
        "token_cost_cents",
        "margin_cents",
        "total_internal_cost_cents",
        "total_token_cost_cents",
        "total_margin_cents",
        "technical_logs",
        "vault_secret_ref",
        "agent_runs",
    }
)


@dataclass(frozen=True)
class FallbackZipResult:
    zip_path: Path
    sha256_checksum: str
    file_size_bytes: int
    public_manifest: dict[str, Any]


def build_public_manifest(
    *,
    content_title: str,
    content_format: str,
    caption_body: str,
    scheduled_at_utc: str,
    brand_timezone: str,
    media_filename: str,
    media_sha256: str,
) -> dict[str, Any]:
    """Whitelist-only public manifest safe for `.ZIP` handoff & Client Portal."""
    manifest: dict[str, Any] = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "title": content_title,
        "format": content_format,
        "caption": caption_body,
        "scheduled_at_utc": scheduled_at_utc,
        "brand_timezone": brand_timezone,
        "media_filename": media_filename,
        "media_sha256": media_sha256,
        "instructions": (
            "Publicação manual sugerida: baixe a mídia final, copie a legenda de legenda.txt "
            "e publique respeitando o horário programado da marca."
        ),
    }
    return manifest


def create_fallback_zip_package(
    *,
    output_zip_path: Path,
    content_title: str,
    content_format: str,
    caption_body: str,
    scheduled_at_utc: str,
    brand_timezone: str,
    media_path: Path | None = None,
) -> FallbackZipResult:
    """Create a `.ZIP` fallback package containing final media, caption & public manifest."""
    output_zip_path.parent.mkdir(parents=True, exist_ok=True)
    if media_path is not None and media_path.is_file():
        media_bytes = media_path.read_bytes()
        media_name = media_path.name
    else:
        media_bytes = b""
        media_name = "midia_pendente.txt"

    media_sha = hashlib.sha256(media_bytes).hexdigest()
    manifest = build_public_manifest(
        content_title=content_title,
        content_format=content_format,
        caption_body=caption_body,
        scheduled_at_utc=scheduled_at_utc,
        brand_timezone=brand_timezone,
        media_filename=media_name,
        media_sha256=media_sha,
    )

    with zipfile.ZipFile(output_zip_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(media_name, media_bytes)
        zf.writestr("legenda.txt", caption_body)
        zf.writestr(
            "manifesto_publico.json",
            json.dumps(manifest, indent=2, ensure_ascii=False),
        )

    zip_bytes = output_zip_path.read_bytes()
    return FallbackZipResult(
        zip_path=output_zip_path,
        sha256_checksum=hashlib.sha256(zip_bytes).hexdigest(),
        file_size_bytes=len(zip_bytes),
        public_manifest=manifest,
    )
