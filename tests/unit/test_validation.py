"""Tests for validation rules."""

from personal_video_editor.utils.validation import (
    validate_timestamp,
    validate_range,
    find_overlaps,
)


def test_validate_timestamp():
    assert validate_timestamp("04:11.251")
    assert validate_timestamp("00:00:04.000")
    assert not validate_timestamp("nope")


def test_validate_range():
    assert validate_range(1000, 2000) == []
    assert "End timestamp must be after start" in "\n".join(validate_range(2000, 1000))
    assert "Missing start" in "\n".join(validate_range(None, 1000))


def test_find_overlaps():
    ops = [
        {"id": "a", "start": "00:00.000", "end": "00:10.000"},
        {"id": "b", "start": "00:05.000", "end": "00:15.000"},
        {"id": "c", "start": "00:20.000", "end": "00:30.000"},
    ]
    overlaps = find_overlaps(ops)
    assert ("a", "b") in overlaps
    assert ("b", "c") not in overlaps


def test_find_overlaps_skips_invalid():
    ops = [
        {"id": "a", "start": "bad", "end": "00:10.000"},
        {"id": "b", "start": "00:00.000", "end": "00:05.000"},
    ]
    assert find_overlaps(ops) == []
