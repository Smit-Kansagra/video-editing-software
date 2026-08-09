"""Tests for the Phase 8 keyframe animation system.

Covers interpolation (2 and 3 keyframes), preview using the evaluated value,
FFmpeg export generating an animated filter, and that keyframes survive the
Effect -> Card -> Project -> Effect serialization round-trip. Static
(non-keyframed) effects must keep behaving exactly as before.
"""

import json

import numpy as np
import pytest
from PIL import Image

from personal_video_editor.effects.registry import get_registry
from personal_video_editor.models.edit_operation import EditOperation, VisualEffect
from personal_video_editor.models.keyframes import Keyframe
from personal_video_editor.models.project import Project
from personal_video_editor.parser.edit_plan_parser import (
    card_dict_to_edit_operation,
    to_card_dict,
)
from personal_video_editor.services.effect_processor import EffectProcessor
from personal_video_editor.services.keyframe_engine import (
    build_zoompan_expression,
    evaluate,
    evaluate_params,
    normalize_keyframes,
    timeline_keyframe_data,
)


def _ve(effect_type, **params):
    return VisualEffect(effect_type=effect_type, parameters=params)


def _op(start_ms, end_ms, **kw):
    return EditOperation(
        id=kw.get("id", "op_1"),
        start_ms=start_ms,
        end_ms=end_ms,
        visual_effects=kw.get("ves", []),
    )


# ── 1. Static zoom unchanged ──────────────────────────────────────────
def test_static_zoom_export_unchanged():
    reg = get_registry()
    static = reg.build_visual_filter(_ve("Tracking Zoom"), 10000)
    # Static zoom keeps the fixed ramp over `on` and no keyframe expression.
    assert "zoompan=z=" in static
    assert "*on/" in static
    assert "if(lt(on," not in static
    # Static brightness/contrast stay byte-identical (exact strings asserted here).
    assert reg.build_visual_filter(_ve("Brightness", brightness=0.3), 4000) == "eq=brightness=0.300"
    assert reg.build_visual_filter(_ve("Contrast", contrast=1.2), 4000) == "eq=contrast=1.200"


def test_static_zoom_preview_unchanged():
    p = EffectProcessor(320, 240)
    arr = np.zeros((240, 320, 3), dtype=np.uint8)
    arr[40:200, 40:280] = 250
    frame = Image.fromarray(arr)
    out = p.process_frame(frame, 5000, [_op(0, 10000, ves=[_ve("Snap Zoom")])])
    # Same as before: static snap zoom crops in (frame changed, size kept).
    assert out.size == (320, 240)
    assert (np.asarray(out) != np.asarray(frame)).any()


# ── 2. Two keyframe interpolation ─────────────────────────────────────
def test_two_keyframe_interpolation():
    kfs = normalize_keyframes([{"timestamp_ms": 0, "value": 1.0}, {"timestamp_ms": 10000, "value": 2.0}])
    assert evaluate(kfs, 5000) == pytest.approx(1.5)
    assert evaluate(kfs, 0) == pytest.approx(1.0)
    assert evaluate(kfs, 10000) == pytest.approx(2.0)
    assert evaluate(kfs, -100) == pytest.approx(1.0)    # clamped before first
    assert evaluate(kfs, 15000) == pytest.approx(2.0)   # clamped after last


# ── 3. Three keyframe interpolation ───────────────────────────────────
def test_three_keyframe_interpolation():
    kfs = normalize_keyframes([
        {"time": 0, "value": 1.0},
        {"time": 5000, "value": 2.0},
        {"time": 10000, "value": 1.0},
    ])
    assert evaluate(kfs, 2500) == pytest.approx(1.5)
    assert evaluate(kfs, 7500) == pytest.approx(1.5)
    assert evaluate(kfs, 5000) == pytest.approx(2.0)
    assert evaluate(kfs, 10000) == pytest.approx(1.0)
    assert evaluate_params([{"timestamp_ms": 0, "value": 0}, {"timestamp_ms": 1000, "value": 10}], 500) == pytest.approx(5.0)


# ── 4. Preview uses evaluated value ───────────────────────────────────
def test_preview_uses_evaluated_value():
    p = EffectProcessor(320, 240)
    arr = np.zeros((240, 320, 3), dtype=np.uint8)
    arr[40:200, 40:280] = 250
    base = Image.fromarray(arr)
    # Keyframes: scale 1.0 -> 3.0 over the op (0..10000 ms).
    kf = _op(0, 10000, ves=[_ve("Tracking Zoom", keyframes=[
        {"timestamp_ms": 0, "value": 1.0}, {"timestamp_ms": 10000, "value": 3.0},
    ])])
    # At t=0 the evaluated scale is 1.0 -> no crop -> frame unchanged.
    at_start = p.process_frame(base, 0, [kf])
    assert np.array_equal(np.asarray(at_start), np.asarray(base))
    # At t=5000 the evaluated scale is 2.0 -> cropped -> visibly different.
    mid = p.process_frame(base, 5000, [kf])
    assert not np.array_equal(np.asarray(mid), np.asarray(base))
    # A static zoom at the same time behaves like its own fixed ramp.
    static = p.process_frame(base, 5000, [_op(0, 10000, ves=[_ve("Tracking Zoom")])])
    assert not np.array_equal(np.asarray(mid), np.asarray(static))


# ── 5. Export generates animated filter ───────────────────────────────
def test_export_generates_animated_filter():
    reg = get_registry()
    animated = reg.build_visual_filter(_ve("Tracking Zoom", keyframes=[
        {"timestamp_ms": 0, "value": 1.0}, {"timestamp_ms": 10000, "value": 2.0},
    ]), 10000)
    # An animated expression drives zoompan's z.
    assert "zoompan=z=" in animated
    assert "if(lt(on," in animated
    # The static ramp (which keys off duration) is replaced by the keyframes.
    assert "*on/" not in animated
    # The expression carries the endpoint values.
    assert "1.0000" in animated and "2.0000" in animated


def test_build_zoompan_expression_shape():
    kfs = normalize_keyframes([
        {"timestamp_ms": 0, "value": 1.0},
        {"timestamp_ms": 5000, "value": 2.0},
        {"timestamp_ms": 10000, "value": 1.0},
    ])
    expr = build_zoompan_expression(kfs, fps=30)
    assert expr is not None
    assert "if(lt(on," in expr
    assert expr.endswith("0.001)")  # positive floor for zoompan's zoom
    assert build_zoompan_expression([]) is None
    assert build_zoompan_expression(normalize_keyframes([{"timestamp_ms": 0, "value": 1.0}])) is None


# ── 6. Serialization preserves keyframes ──────────────────────────────
def test_keyframes_survive_card_round_trip():
    kf_params = [{"timestamp_ms": 0, "value": 1.0}, {"timestamp_ms": 10000, "value": 2.0}]
    op = _op(0, 10000, ves=[_ve("Tracking Zoom", keyframes=kf_params)])
    restored = card_dict_to_edit_operation(to_card_dict(op))
    assert restored.visual_effects[0].parameters["keyframes"] == kf_params


def test_keyframes_survive_project_round_trip():
    kf_params = [{"timestamp_ms": 0, "value": 1.0}, {"timestamp_ms": 10000, "value": 2.0}]
    op = _op(0, 10000, ves=[_ve("Tracking Zoom", keyframes=kf_params)])
    project = Project(operations=[op])
    reloaded = Project.model_validate(json.loads(project.model_dump_json()))
    assert reloaded.operations[0].visual_effects[0].parameters["keyframes"] == kf_params


# ── Timeline marker data (STEP 6) ─────────────────────────────────────
def test_timeline_keyframe_marker_data():
    op = _op(0, 10000, ves=[_ve("Tracking Zoom", keyframes=[
        {"timestamp_ms": 0, "value": 1.0},
        {"timestamp_ms": 5000, "value": 2.0},
        {"timestamp_ms": 10000, "value": 1.0},
    ])])
    data = timeline_keyframe_data(op)
    assert len(data) == 1
    entry = data[0]
    assert entry["effect_type"] == "Tracking Zoom"
    assert [m[0] for m in entry["markers"]] == [0, 5000, 10000]
    # Card dict exposes the marker data for the timeline to render.
    card = to_card_dict(op)
    assert card["keyframes"] == data
