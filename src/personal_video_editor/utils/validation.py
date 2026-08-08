"""Validation rules for timestamps, ranges, overlaps, and edit operations.

Pure functions so they can be unit-tested without a GUI or FFmpeg.
"""

from __future__ import annotations

from personal_video_editor.utils.time_utils import parse_time_to_ms


def validate_timestamp(value: str) -> bool:
    """Return True if the string is a parseable timestamp."""
    return parse_time_to_ms(value) is not None


def validate_range(start_ms: int | None, end_ms: int | None) -> list[str]:
    """Validate a time range, returning a list of warning/error messages."""
    problems: list[str] = []
    if start_ms is None:
        problems.append("Missing start timestamp")
    if end_ms is None:
        problems.append("Missing end timestamp")
    if start_ms is not None and end_ms is not None:
        if start_ms < 0:
            problems.append("Start timestamp is negative")
        if end_ms <= start_ms:
            problems.append("End timestamp must be after start timestamp")
    return problems


def find_overlaps(operations: list[dict]) -> list[tuple[str, str]]:
    """Return pairs of operation ids whose time ranges overlap.

    Operations with missing or invalid timestamps are skipped.
    """
    spans: list[tuple[str, int, int]] = []
    for op in operations:
        start = parse_time_to_ms(op.get("start", ""))
        end = parse_time_to_ms(op.get("end", ""))
        if start is None or end is None:
            continue
        spans.append((op.get("id", ""), start, end))

    overlaps: list[tuple[str, str]] = []
    spans.sort(key=lambda s: (s[1], s[2]))
    for i in range(len(spans)):
        for j in range(i + 1, len(spans)):
            a_id, a_start, a_end = spans[i]
            b_id, b_start, b_end = spans[j]
            if b_start >= a_end:
                # Since spans are sorted by start, later spans can't overlap either.
                break
            overlaps.append((a_id, b_id))
    return overlaps
