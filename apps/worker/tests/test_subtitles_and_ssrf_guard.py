"""Tests for subtitle generation, ASS tag sanitization and HTML composer SSRF guard."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from app.adapters.frame_composer import ComposerSecurityError, validate_composer_url_safe
from app.subtitles import WordTimestamp, generate_ass, generate_srt, sanitize_ass_text


def test_ass_sanitization_neutralizes_override_tags_and_control_chars() -> None:
    dirty = "Olá {\\pos(0,0)\\fnArial}mundo\n\r\t\\N{seguro}!"
    cleaned = sanitize_ass_text(dirty)
    assert "{" not in cleaned
    assert "}" not in cleaned
    assert "\\" not in cleaned
    assert "\n" not in cleaned
    assert "\r" not in cleaned

    words = [
        WordTimestamp("Olá", 0.0, 0.4),
        WordTimestamp("{\\an8}Brasil", 0.4, 0.9),
    ]
    srt = generate_srt(words)
    assert "00:00:00,000 --> 00:00:00,900" in srt
    assert "{\\an8}" not in srt

    ass = generate_ass(
        words,
        {"typography": {"caption_font_size_px": 54, "uppercase_captions": True}},
        width=540,
        height=960,
    )
    assert "PlayResX: 540" in ass
    assert "PlayResY: 960" in ass
    assert "OLÁ BRASIL" in ass
    assert "\\an8" not in ass


def test_composer_ssrf_guard_blocks_internal_ips_and_foreign_file_uris(tmp_path: Path) -> None:
    brand_a = tmp_path / str(uuid4())
    brand_b = tmp_path / str(uuid4())
    brand_a.mkdir(parents=True)
    brand_b.mkdir(parents=True)

    safe_file = brand_a / "overlay.html"
    safe_file.write_text("<html></html>", encoding="utf-8")
    validate_composer_url_safe(safe_file.as_uri(), brand_a)

    foreign_file = brand_b / "secret.html"
    foreign_file.write_text("<html></html>", encoding="utf-8")
    with pytest.raises(ComposerSecurityError):
        validate_composer_url_safe(foreign_file.as_uri(), brand_a)

    for bad_url in (
        "http://127.0.0.1:8000/health",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
        "http://192.168.1.10/router",
        "http://[::1]/secret",
        "javascript:alert(1)",
        "ftp://example.com/file",
    ):
        with pytest.raises(ComposerSecurityError):
            validate_composer_url_safe(bad_url, brand_a)
