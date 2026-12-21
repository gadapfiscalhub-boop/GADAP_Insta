"""Dynamic subtitle generation (.srt / .ass) with strict injection sanitization."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

# Strip ASS override tags `{...}`, backslashes and ASCII control characters
ASS_TAG_RE = re.compile(r"\{[^}]*\}")
CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")


@dataclass(frozen=True)
class WordTimestamp:
    word: str
    start_seconds: float
    end_seconds: float


def sanitize_ass_text(text: str) -> str:
    """Neutralize ASS control tags and newlines so text never injects directives."""
    cleaned = ASS_TAG_RE.sub("", text)
    cleaned = CONTROL_CHARS_RE.sub(" ", cleaned)
    cleaned = cleaned.replace("{", "").replace("}", "").replace("\\", "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _format_srt_time(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def _format_ass_time(seconds: float) -> str:
    total_cs = max(0, int(round(seconds * 100)))
    hours, rem = divmod(total_cs, 360_000)
    minutes, rem = divmod(rem, 6_000)
    secs, cs = divmod(rem, 100)
    return f"{hours:d}:{minutes:02d}:{secs:02d}.{cs:02d}"


def _hex_to_ass_color(hex_color: str, fallback: str = "#FFFFFF") -> str:
    raw = hex_color.strip() if re.match(r"^#[0-9A-Fa-f]{6}$", hex_color.strip()) else fallback
    rr, gg, bb = raw[1:3], raw[3:5], raw[5:7]
    return f"&H00{bb.upper()}{gg.upper()}{rr.upper()}"


def group_words_into_lines(
    words: list[WordTimestamp], *, max_words_per_line: int = 4
) -> list[tuple[float, float, str]]:
    if not words:
        return []
    chunk_size = max(1, max_words_per_line)
    groups: list[tuple[float, float, str]] = []
    for idx in range(0, len(words), chunk_size):
        chunk = words[idx : idx + chunk_size]
        text = " ".join(sanitize_ass_text(w.word) for w in chunk).strip()
        if not text:
            continue
        groups.append((chunk[0].start_seconds, chunk[-1].end_seconds, text))
    return groups


def generate_srt(words: list[WordTimestamp], *, max_words_per_line: int = 4) -> str:
    lines: list[str] = []
    for index, (start, end, text) in enumerate(
        group_words_into_lines(words, max_words_per_line=max_words_per_line), start=1
    ):
        lines.append(str(index))
        lines.append(f"{_format_srt_time(start)} --> {_format_srt_time(end)}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines).strip() + ("\n" if lines else "")


def generate_ass(
    words: list[WordTimestamp],
    style_sheet: dict[str, Any] | None = None,
    *,
    width: int = 1080,
    height: int = 1920,
    max_words_per_line: int = 4,
) -> str:
    sheet = style_sheet or {}
    palette = sheet.get("palette") or {}
    typography = sheet.get("typography") or {}
    safe_zone = sheet.get("safe_zone") or {}

    font_name = sanitize_ass_text(str(typography.get("headline_font") or "Inter")) or "Inter"
    scale = height / 1920.0
    font_size = max(18, int(round(int(typography.get("caption_font_size_px") or 54) * scale)))
    uppercase = bool(typography.get("uppercase_captions", True))

    primary_color = _hex_to_ass_color(str(palette.get("caption_text") or "#FFFFFF"))
    outline_color = _hex_to_ass_color(str(palette.get("primary") or "#0F172A"), "#0F172A")

    margin_l = max(10, int(round(int(safe_zone.get("left_px") or 64) * scale)))
    margin_r = max(10, int(round(int(safe_zone.get("right_px") or 120) * scale)))
    margin_v = max(20, int(round(int(safe_zone.get("bottom_px") or 320) * scale)))

    header = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,{font_name},{font_size},{primary_color},{primary_color},"
        f"{outline_color},&H80000000,-1,0,0,0,100,100,0,0,1,3,1,2,{margin_l},{margin_r},{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    events: list[str] = []
    for start, end, raw_text in group_words_into_lines(
        words, max_words_per_line=max_words_per_line
    ):
        text = raw_text.upper() if uppercase else raw_text
        events.append(
            f"Dialogue: 0,{_format_ass_time(start)},{_format_ass_time(end)},"
            f"Default,,0,0,0,,{sanitize_ass_text(text)}"
        )

    return "\n".join(header + events) + "\n"
