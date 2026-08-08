"""Tests for timestamp parsing."""

from personal_video_editor.parser.timestamp_parser import parse_timestamp_line
from personal_video_editor.utils.time_utils import parse_time_to_ms, format_ms


def test_mm_ss_ms():
    assert parse_time_to_ms("04:11.251") == 251251


def test_mm_ss():
    assert parse_time_to_ms("04:11") == 251000


def test_hh_mm_ss_ms():
    assert parse_time_to_ms("00:04:11.251") == 251251


def test_bare_seconds():
    assert parse_time_to_ms("42") == 42000
    assert parse_time_to_ms("1.5") == 1500


def test_invalid_returns_none():
    assert parse_time_to_ms("abc") is None
    assert parse_time_to_ms("") is None
    assert parse_time_to_ms(None) is None


def test_range_parsing():
    tr = parse_timestamp_line("04:14.554–04:26.967")
    assert tr.start_ms == 254554
    assert tr.end_ms == 266967
    assert tr.inferred is False


def test_range_en_dash_and_hyphen():
    assert parse_timestamp_line("01:00.000-01:05.000").end_ms == 65000
    assert parse_timestamp_line("01:00.000 — 01:05.000").end_ms == 65000


def test_single_timestamp_infers_end():
    tr = parse_timestamp_line("04:11.251")
    assert tr.start_ms == 251251
    assert tr.end_ms == 253251  # +2.0s
    assert tr.inferred is True


def test_format_ms_roundtrip():
    assert format_ms(251251) == "04:11.251"
    assert format_ms(456256) == "07:36.256"
