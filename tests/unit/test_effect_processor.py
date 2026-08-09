"""Tests for the Phase 5 preview EffectProcessor.

Headless: no Qt event loop, no real ffmpeg render. Uses synthetic PIL frames and
synthetic EditOperations to verify active-effect resolution, priority ordering,
speed source-mapping, and per-effect pixel behavior.
"""

import numpy as np
import pytest
from PIL import Image

from personal_video_editor.effects.registry import get_registry
from personal_video_editor.models.edit_operation import EditOperation, VisualEffect
from personal_video_editor.services.effect_processor import EffectProcessor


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


def _gray(w=320, h=240, value=128):
    return Image.new("RGB", (w, h), (value, value, value))


def _names(active):
    return [e.effect_type for e in active]


# ── Test 1: t=2s -> Zoom only ─────────────────────────────────────────
def test_active_at_2s_zoom_only():
    p = EffectProcessor(320, 240)
    zoom = _op(0, 10000, ves=[_ve("Snap Zoom")])
    active, skipped = p.active_effects_at(2000, [zoom])
    assert _names(active) == ["Snap Zoom"]
    assert skipped == []


# ── Test 2: t=5s -> Zoom + Text (priority ordered) ────────────────────
def test_active_at_5s_zoom_and_text():
    p = EffectProcessor(320, 240)
    zoom = _op(0, 10000, id="zoom", ves=[_ve("Snap Zoom")])
    text = _op(4000, 6000, id="text", ves=[_ve("Text Overlay", text="Hi", font_size=30)])
    active, _ = p.active_effects_at(5000, [zoom, text])
    assert _names(active) == ["Snap Zoom", "Text Overlay"]
    assert [e.priority for e in active] == [10, 30]


# ── Test 3: disabled Text is removed ──────────────────────────────────
def test_disabled_text_removed():
    p = EffectProcessor(320, 240)
    zoom = _op(0, 10000, id="zoom", ves=[_ve("Snap Zoom")])
    text = _op(4000, 6000, id="text", ves=[_ve("Text Overlay", text="Hi")], enabled=False)
    active, _ = p.active_effects_at(5000, [zoom, text])
    assert _names(active) == ["Snap Zoom"]


# ── Test 4: parity with export priority ordering ──────────────────────
def test_active_order_matches_export_chain():
    p = EffectProcessor(320, 240)
    op = _op(0, 4000, ves=[
        _ve("Text Overlay", text="t"),
        _ve("Brightness", brightness=0.1),
        _ve("Tracking Zoom"),
    ])
    active, _ = p.active_effects_at(2000, [op])
    # Same ordering the export filter graph applies (zoom < brightness < text).
    assert _names(active) == ["Tracking Zoom", "Brightness", "Text Overlay"]
    video_parts, _ = get_registry().effects_for_operation(op)
    joined = ",".join(video_parts)
    assert joined.index("zoompan") < joined.index("eq=brightness") < joined.index("drawtext=")


# ── Test 5: speed source-time mapping ─────────────────────────────────
def test_speed_source_timestamp_mapping():
    p = EffectProcessor(320, 240)
    slow = _op(0, 10000, ves=[_ve("Slow Motion", factor=0.85)])
    assert p.source_timestamp_ms(2000, slow) == pytest.approx(2000 / 0.85, rel=1e-3)
    normal = _op(0, 10000)
    assert p.source_timestamp_ms(2000, normal) == 2000
    # source_t is clamped to the segment bounds.
    assert p.source_timestamp_ms(50000, slow) == 10000


# ── Test 6: per-effect pixel behavior ─────────────────────────────────
def test_brightness_increases_mean():
    p = EffectProcessor(320, 240)
    frame = _gray(320, 240, 100)
    plain = p.process_frame(frame, 1000, [_op(0, 5000)])
    lit = p.process_frame(frame, 1000, [_op(0, 5000, ves=[_ve("Brightness", brightness=0.5)])])
    assert np.asarray(lit).mean() > np.asarray(plain).mean()


def test_contrast_increases_variance():
    p = EffectProcessor(320, 240)
    arr = np.zeros((240, 320, 3), dtype=np.uint8)
    arr[:120] = 60  # top half dark
    arr[120:] = 200  # bottom half bright
    frame = Image.fromarray(arr)
    plain = np.asarray(p.process_frame(frame, 1000, [_op(0, 5000)]))
    boosted = np.asarray(p.process_frame(frame, 1000, [_op(0, 5000, ves=[_ve("Contrast", contrast=2.0)])]))
    assert boosted.std() > plain.std()


def test_zoom_changes_frame_but_keeps_size():
    p = EffectProcessor(320, 240)
    # Non-uniform frame: a bright center box on dark background, so a center
    # crop-then-upscale visibly changes the pixels near the edges.
    arr = np.zeros((240, 320, 3), dtype=np.uint8)
    arr[40:200, 40:280] = 250
    frame = Image.fromarray(arr)
    out = p.process_frame(frame, 5000, [_op(0, 10000, ves=[_ve("Snap Zoom")])])
    assert out.size == (320, 240)
    assert (np.asarray(out) != np.asarray(frame)).any()


def test_text_overlay_writes_pixels():
    p = EffectProcessor(320, 240)
    frame = _gray(320, 240, 128)
    out = p.process_frame(frame, 1000, [_op(0, 5000, ves=[_ve("Text Overlay", text="X", font_size=40)])])
    # Some pixel differs from the plain background -> text was drawn.
    assert (np.asarray(out) != np.asarray(frame)).any()


def test_no_effects_returns_frame_unchanged():
    p = EffectProcessor(320, 240)
    frame = _gray(320, 240, 100)
    out = p.process_frame(frame, 1000, [_op(0, 5000)])
    assert np.array_equal(np.asarray(out), np.asarray(frame))
