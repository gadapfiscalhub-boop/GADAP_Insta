"""Programmatic 9:16 frame composer adapter + SSRF guard for HTML/Playwright."""

from __future__ import annotations

import ipaddress
import socket
import struct
import zlib
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import unquote, urlparse


class ComposerSecurityError(ValueError):
    """Raised when an optional HTML/Playwright composer URL violates SSRF rules."""


def validate_composer_url_safe(url: str, brand_root: Path) -> None:
    """Block SSRF against loopback, link-local metadata, private IPs & foreign `file://`."""
    raw = (url or "").strip()
    if not raw:
        raise ComposerSecurityError("Empty composer URL blocked.")

    parsed = urlparse(raw)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https", "file"):
        raise ComposerSecurityError(f"Forbidden URL scheme in composer: {scheme!r}")

    if scheme == "file":
        if parsed.netloc and parsed.netloc.lower() not in ("", "localhost"):
            raise ComposerSecurityError("Remote file:// authority blocked in composer.")
        decoded_path = unquote(parsed.path or "")
        # Handle Windows file:///C:/... URIs
        if (
            len(decoded_path) >= 3
            and decoded_path[0] == "/"
            and decoded_path[2] == ":"
        ):
            decoded_path = decoded_path[1:]
        resolved = Path(decoded_path).resolve()
        allowed_root = brand_root.resolve()
        if not resolved.is_relative_to(allowed_root):
            raise ComposerSecurityError("file:// access outside active brand sandbox is forbidden.")
        return

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise ComposerSecurityError("Missing hostname in composer URL.")
    if hostname in ("localhost", "ip6-localhost", "ip6-loopback") or hostname.endswith(
        ".localhost"
    ):
        raise ComposerSecurityError("Loopback hostname blocked in composer.")

    def _check_ip(ip_str: str) -> None:
        addr = ipaddress.ip_address(ip_str)
        if (
            addr.is_loopback
            or addr.is_private
            or addr.is_link_local
            or addr.is_multicast
            or addr.is_reserved
            or addr.is_unspecified
            or ip_str == "169.254.169.254"
        ):
            raise ComposerSecurityError(f"Forbidden private/internal IP blocked: {ip_str}")

    try:
        _check_ip(hostname)
        return
    except ValueError:
        pass

    try:
        infos = socket.getaddrinfo(hostname, None)
    except OSError:
        # Offline / unresolvable DNS must not silently bypass policy
        raise ComposerSecurityError(f"Could not safely resolve hostname: {hostname}") from None

    for info in infos:
        ip_str = str(info[4][0])
        _check_ip(ip_str)


def _hex_to_rgb(
    hex_color: str, fallback: tuple[int, int, int] = (15, 23, 42)
) -> tuple[int, int, int]:
    raw = hex_color.strip()
    if len(raw) == 7 and raw.startswith("#"):
        try:
            return (int(raw[1:3], 16), int(raw[3:5], 16), int(raw[5:7], 16))
        except ValueError:
            return fallback
    return fallback


def _write_solid_png(path: Path, width: int, height: int, rgb: tuple[int, int, int]) -> None:
    """Pure-Python minimal valid PNG writer (used when Pillow is absent)."""
    def _chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    row = b"\x00" + bytes(rgb) * width
    raw = row * height
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw, 6))
        + _chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


class FrameComposerAdapter(Protocol):
    def compose_frames(
        self,
        *,
        title: str,
        script_text: str,
        style_sheet: dict[str, Any] | None,
        width: int,
        height: int,
        output_dir: Path,
        duration_seconds: float,
    ) -> list[Path]: ...


class PillowFrameComposer:
    """Composes 9:16 slide/background frames with brand palette & safe zones."""

    def compose_frames(
        self,
        *,
        title: str,
        script_text: str,
        style_sheet: dict[str, Any] | None,
        width: int,
        height: int,
        output_dir: Path,
        duration_seconds: float,
    ) -> list[Path]:
        del script_text, duration_seconds
        sheet = style_sheet or {}
        palette = sheet.get("palette") or {}
        safe_zone = sheet.get("safe_zone") or {}
        primary = _hex_to_rgb(str(palette.get("primary") or "#0F172A"))
        accent = _hex_to_rgb(str(palette.get("accent") or "#F59E0B"), (245, 158, 11))
        text_rgb = _hex_to_rgb(str(palette.get("caption_text") or "#FFFFFF"), (255, 255, 255))

        output_dir.mkdir(parents=True, exist_ok=True)
        frame_path = output_dir / "frame_0001.png"

        try:
            from PIL import Image, ImageDraw

            img = Image.new("RGB", (width, height), color=primary)
            draw = ImageDraw.Draw(img)
            scale = height / 1920.0
            top = int(round(int(safe_zone.get("top_px") or 220) * scale))
            left = int(round(int(safe_zone.get("left_px") or 64) * scale))
            right = width - int(round(int(safe_zone.get("right_px") or 120) * scale))
            draw.rectangle(
                [left, top, max(left + 40, right), top + max(8, int(12 * scale))],
                fill=accent,
            )
            draw.text((left, top + max(20, int(36 * scale))), title[:80], fill=text_rgb)
            img.save(frame_path, format="PNG")
        except ImportError:
            _write_solid_png(frame_path, width, height, primary)

        return [frame_path]


class MockFrameComposerAdapter:
    """Offline mock creating a deterministic PNG frame inside `output_dir`."""

    def compose_frames(
        self,
        *,
        title: str,
        script_text: str,
        style_sheet: dict[str, Any] | None,
        width: int,
        height: int,
        output_dir: Path,
        duration_seconds: float,
    ) -> list[Path]:
        del title, script_text, duration_seconds
        sheet = style_sheet or {}
        palette = sheet.get("palette") or {}
        primary = _hex_to_rgb(str(palette.get("primary") or "#0F172A"))
        frame_path = output_dir / "frame_0001.png"
        _write_solid_png(frame_path, width, height, primary)
        return [frame_path]
