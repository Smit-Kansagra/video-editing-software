"""Tests for the Phase 4 effect system.

Covers: custom parameter round-trip through the card, the new Text Overlay /
Brightness / Contrast filter builders, effect priority ordering, and a combined
Zoom + Brightness + Text + Audio pipeline.
"""

from personal_video_editor.effects.registry import get_registry
from personal_video_editor.ffmpeg.graph_builder import build_filtergraph
from personal_video_editor.models.edit_operation import (
    AudioEffect,
    EditOperation,
    VisualEffect,
)
from personal_video_editor.parser.edit_plan_parser import (
    card_dict_to_edit_operation,
    to_card_dict,
)


def _ve(effect_type, **params):
    return VisualEffect(effect_type=effect_type, parameters=params)


def _ae(effect_type):
    return AudioEffect(effect_type=effect_type)


def _op(visual=None, audio=None):
    return EditOperation(
        id="op_1",
        start_ms=0,
        end_ms=4000,
        scene_label="scene",
        visual_effects=visual or [],
        audio_effects=audio or [],
    )


# ── 1. Custom parameter round-trip ────────────────────────────────────
def test_custom_parameters_survive_card_round_trip():
    op = _op(visual=[
        _ve("Text Overlay", text="Custom!", font_size=72, color="red", position="bottom"),
        _ve("Brightness", brightness=-0.25),
        _ve("Contrast", contrast=1.4),
    ])
    card = to_card_dict(op)
    restored = card_dict_to_edit_operation(card)
    restored_by_type = {v.effect_type: v.parameters for v in restored.visual_effects}
    assert restored_by_type["Text Overlay"] == {"text": "Custom!", "font_size": 72, "color": "red", "position": "bottom"}
    assert restored_by_type["Brightness"] == {"brightness": -0.25}
    assert restored_by_type["Contrast"] == {"contrast": 1.4}


def test_card_round_trip_preserves_effect_count_and_order():
    op = _op(
        visual=[_ve("Text Overlay", text="A"), _ve("Contrast", contrast=1.2)],
        audio=[_ae("Suspense Drone")],
    )
    restored = card_dict_to_edit_operation(to_card_dict(op))
    assert [v.effect_type for v in restored.visual_effects] == ["Text Overlay", "Contrast"]
    assert [a.effect_type for a in restored.audio_effects] == ["Suspense Drone"]


# ── 2. Text Overlay rendering ─────────────────────────────────────────
def test_text_overlay_filter_renders_params():
    reg = get_registry()
    fragment = reg.build_visual_filter(
        _ve("Text Overlay", text="Hi There", font_size=40, color="white", position="center"),
        4000,
    )
    assert fragment.startswith("drawtext=")
    assert "text='Hi There'" in fragment
    assert "fontsize=40" in fragment
    assert "fontcolor=white" in fragment
    assert "fontfile=" in fragment  # explicit font avoids fontconfig segfault


def test_text_overlay_position_mapping():
    reg = get_registry()
    bottom = reg.build_visual_filter(_ve("Text Overlay", text="x", position="bottom"), 4000)
    assert "y=h-th-10" in bottom
    left = reg.build_visual_filter(_ve("Text Overlay", text="x", position="left"), 4000)
    assert "x=10" in left


# ── 3. Brightness rendering ───────────────────────────────────────────
def test_brightness_filter():
    reg = get_registry()
    fragment = reg.build_visual_filter(_ve("Brightness", brightness=0.3), 4000)
    assert fragment == "eq=brightness=0.300"


# ── 4. Contrast rendering ─────────────────────────────────────────────
def test_contrast_filter():
    reg = get_registry()
    fragment = reg.build_visual_filter(_ve("Contrast", contrast=1.2), 4000)
    assert fragment == "eq=contrast=1.200"


# ── 5. Effect priority ordering ───────────────────────────────────────
def test_effects_ordered_by_priority():
    reg = get_registry()
    # Registry order is zoom(10) < brightness(20) < text(30); feed them reversed.
    op = _op(visual=[
        _ve("Text Overlay", text="t"),
        _ve("Brightness", brightness=0.1),
        _ve("Tracking Zoom"),
    ])
    video_parts, _ = reg.effects_for_operation(op)
    joined = ",".join(video_parts)
    assert joined.index("zoompan") < joined.index("eq=brightness") < joined.index("drawtext=")


def test_priority_values_are_stable():
    reg = get_registry()
    assert reg.priority_for("Tracking Zoom") == 10
    assert reg.priority_for("Brightness") == 20
    assert reg.priority_for("Text Overlay") == 30
    assert reg.priority_for("Unknown Effect") == 50  # default


# ── 6. Combined Zoom + Brightness + Text + Audio ──────────────────────
def test_combined_pipeline_builds_in_priority_order():
    op = _op(
        visual=[
            _ve("Tracking Zoom"),
            _ve("Brightness", brightness=0.3),
            _ve("Text Overlay", text="Hi", font_size=40),
        ],
        audio=[_ae("Suspense Drone")],
    )
    graph = build_filtergraph([op], 320, 240, 4000)
    # Video: priority order zoompan before eq before drawtext.
    vid_seg = graph.split(";")[0]
    assert vid_seg.index("zoompan") < vid_seg.index("eq=brightness=0.300") < vid_seg.index("drawtext=")
    # Audio: the drone effect resolves to a real filter (or anull fallback).
    assert "anull" in graph or "adelay" in graph or "volume" in graph
    # Single segment concat.
    assert "concat=n=1" in graph


def test_combined_pipeline_render_filters_complete():
    """Every requested effect appears in the final filter graph."""
    op = _op(
        visual=[
            _ve("Tracking Zoom"),
            _ve("Brightness", brightness=0.3),
            _ve("Text Overlay", text="Hi", font_size=40),
        ],
    )
    graph = build_filtergraph([op], 320, 240, 4000)
    for expected in ("zoompan=", "eq=brightness=0.300", "drawtext=", "fontfile="):
        assert expected in graph
