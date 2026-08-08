"""Time formatting and parsing helpers (ms <-> MM:SS.mmm)."""

import re

# Patterns:
#   MM:SS.mmm        -> 04:11.251
#   HH:MM:SS.mmm     -> 00:04:11.251
#   MM:SS            -> 04:11
#   bare seconds     -> 42
_MMSS_MS = re.compile(r"^\s*(\d+):([0-5]?\d)(?:\.(\d{1,3}))?\s*$")
_HHMMSS_MS = re.compile(r"^\s*(\d+):([0-5]?\d):([0-5]?\d)(?:\.(\d{1,3}))?\s*$")
_SECONDS = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*$")


def parse_time_to_ms(value: str) -> int | None:
    """Parse a timestamp string into milliseconds.

    Accepts MM:SS.mmm, MM:SS, HH:MM:SS.mmm, HH:MM:SS, or bare seconds.
    Returns None if the string cannot be parsed.
    """
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None

    m = _HHMMSS_MS.match(value)
    if m:
        hours, minutes, seconds, millis = m.groups()
        return _to_ms(int(hours), int(minutes), int(seconds), millis)

    m = _MMSS_MS.match(value)
    if m:
        minutes, seconds, millis = m.groups()
        return _to_ms(0, int(minutes), int(seconds), millis)

    m = _SECONDS.match(value)
    if m:
        return int(float(m.group(1)) * 1000)

    return None


def _to_ms(hours: int, minutes: int, seconds: int, millis: str | None) -> int:
    ms = ((hours * 3600) + (minutes * 60) + seconds) * 1000
    if millis:
        ms += int(millis.ljust(3, "0")[:3])
    return ms


def format_ms(ms: int) -> str:
    """Convert milliseconds to a MM:SS.mmm (or HH:MM:SS.mmm) string."""
    ms = max(0, int(ms))
    hours = ms // 3600000
    minutes = (ms // 60000) % 60
    seconds = (ms // 1000) % 60
    millis = ms % 1000
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"
    return f"{minutes:02d}:{seconds:02d}.{millis:03d}"


def format_ms_short(ms: int) -> str:
    """Convert milliseconds to a compact MM:SS string (no millis)."""
    ms = max(0, int(ms))
    minutes = (ms // 60000) % 60
    seconds = (ms // 1000) % 60
    return f"{minutes:02d}:{seconds:02d}"


def format_seconds(ms: int) -> str:
    """Convert milliseconds to a numeric seconds string (for FFmpeg filters)."""
    return f"{max(0, int(ms)) / 1000.0:.3f}"
