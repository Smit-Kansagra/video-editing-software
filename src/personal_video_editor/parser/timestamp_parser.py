"""Parsing of timestamp lines and ranges.

Handles MM:SS.mmm, MM:SS, HH:MM:SS.mmm, bare seconds, and the common
range separators used in edit plans (-, –, —, to).
"""

from __future__ import annotations

from typing import NamedTuple

from personal_video_editor.utils.time_utils import format_ms, parse_time_to_ms

_RANGE_SEPARATORS = ("–", "—", "-", "to")


class TimeRange(NamedTuple):
    start_ms: int | None
    end_ms: int | None
    inferred: bool


def parse_timestamp_line(line: str) -> TimeRange:
    """Parse a single timestamp line into a TimeRange.

    A range ('04:14.554–04:26.967') yields both bounds. A single timestamp
    yields an inferred +2.0s end (flagged with inferred=True) and None start
    handling when the value itself is malformed.
    """
    if line is None:
        return TimeRange(None, None, inferred=True)

    line = line.strip()
    if not line:
        return TimeRange(None, None, inferred=True)

    # Try range separators first (longest match first to avoid '-' clashes).
    for sep in _RANGE_SEPARATORS:
        if sep in line:
            left, _, right = line.partition(sep)
            start = parse_time_to_ms(left)
            end = parse_time_to_ms(right)
            return TimeRange(start, end, inferred=False)

    # Single timestamp -> infer a +2.0s end.
    start = parse_time_to_ms(line)
    if start is None:
        return TimeRange(None, None, inferred=True)
    return TimeRange(start, start + 2000, inferred=True)


def infer_end_seconds(start_str: str, duration_s: float = 2.0) -> str:
    """Return a formatted end timestamp a fixed number of seconds after start."""
    start_ms = parse_time_to_ms(start_str)
    if start_ms is None:
        return start_str
    return format_ms(start_ms + int(duration_s * 1000))
