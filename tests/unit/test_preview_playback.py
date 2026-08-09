"""Tests for the Phase 6 real-time preview playback engine.

Headless: no Qt event loop and no real ffmpeg. The engine's constructor only
stores paths (it never touches ffmpeg until a frame is requested), so mode
routing, cache eviction, and frame-skipping are all testable directly.
"""

from pathlib import Path

from PySide6.QtGui import QImage

from personal_video_editor.models.edit_operation import EditOperation, VisualEffect
from personal_video_editor.services.effect_processor import EffectProcessor
from personal_video_editor.services.preview_playback_engine import PreviewPlaybackEngine


def _ve(effect_type, **params):
    return VisualEffect(effect_type=effect_type, parameters=params)


def _op(start_ms, end_ms, **kw):
    return EditOperation(
        id=kw.get("id", "op_1"),
        start_ms=start_ms,
        end_ms=end_ms,
        visual_effects=kw.get("ves", []),
        enabled=kw.get("enabled", True),
    )


def _engine(ops):
    return PreviewPlaybackEngine(Path("ffmpeg"), Path("src.mp4"), ops, 320, 240)


# ── Routing: the 4 playback scenarios (STEP 6 fallback) ──────────────
def test_plain_video_uses_player():
    eng = _engine([_op(0, 10000)])
    assert eng.has_effects() is False


def test_zoom_enables_preview_playback():
    eng = _engine([_op(0, 10000, ves=[_ve("Snap Zoom")])])
    assert eng.has_effects() is True


def test_text_enables_preview_playback():
    eng = _engine([_op(0, 10000, ves=[_ve("Text Overlay", text="Hi")])])
    assert eng.has_effects() is True


def test_combined_zoom_brightness_text_enables_preview_playback():
    eng = _engine([_op(0, 10000, ves=[
        _ve("Snap Zoom"), _ve("Brightness", brightness=0.3), _ve("Text Overlay", text="Hi"),
    ])])
    assert eng.has_effects() is True


def test_disabled_effect_op_does_not_force_preview():
    eng = _engine([_op(0, 10000, ves=[_ve("Snap Zoom")], enabled=False)])
    assert eng.has_effects() is False


# ── Active effect set per scenario matches preview ───────────────────
def test_active_effects_match_expected_per_scenario():
    p = EffectProcessor(320, 240)
    cases = [
        ([_op(0, 10000, ves=[_ve("Snap Zoom")])], ["Snap Zoom"]),
        ([_op(0, 10000, ves=[_ve("Text Overlay", text="Hi")])], ["Text Overlay"]),
        ([_op(0, 10000, ves=[_ve("Snap Zoom"), _ve("Brightness", brightness=0.3), _ve("Text Overlay", text="Hi")])],
         ["Snap Zoom", "Brightness", "Text Overlay"]),
    ]
    for ops, expected in cases:
        active, _ = p.active_effects_at(5000, ops)
        assert [e.effect_type for e in active] == expected


# ── Cache: last 30 frames (LRU eviction) ─────────────────────────────
def test_cache_is_capped_at_30():
    eng = _engine([_op(0, 10000)])
    for i in range(60):
        eng._store(i, QImage(1, 1, QImage.Format.Format_RGB888))
    assert len(eng._cache) <= eng.CACHE_CAP
    assert len(eng._cache) == 30
    # Oldest frames evicted, newest kept.
    assert 0 not in eng._cache
    assert 59 in eng._cache


def test_touch_promotes_entry_to_most_recent():
    eng = _engine([_op(0, 10000)])
    for i in range(3):
        eng._store(i, QImage(1, 1, QImage.Format.Format_RGB888))
    # Touch the oldest (0) so it is promoted to most-recent in LRU order.
    eng._touch(0)
    assert eng._cache_keys == [1, 2, 0]
    # Storing an already-present key does not duplicate it.
    eng._store(0, QImage(1, 1, QImage.Format.Format_RGB888))
    assert eng._cache_keys == [1, 2, 0]
    # A new key appends (no eviction below the cap of 30).
    eng._store(3, QImage(1, 1, QImage.Format.Format_RGB888))
    assert eng._cache_keys == [1, 2, 0, 3]
    assert all(k in eng._cache for k in (0, 1, 2, 3))


# ── Frame skipping (behind-the-clock) ────────────────────────────────
def test_should_skip_when_behind_clock():
    # Decode interval is 150ms; only 50ms have passed -> skip.
    assert PreviewPlaybackEngine.should_skip(last_decoded_ms=1000, now_ms=1050, min_interval_ms=150) is True
    # 150ms have passed -> not due to skip.
    assert PreviewPlaybackEngine.should_skip(last_decoded_ms=1000, now_ms=1150, min_interval_ms=150) is False
