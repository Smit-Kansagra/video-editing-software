"""Tests that every operation received by the renderer is applied in FFmpeg.

Covers filter-graph composition, overlap merging, registry coverage, and the
render-verification guard in build_render_command.
"""

from pathlib import Path

from personal_video_editor.ffmpeg.command_builder import build_render_command
from personal_video_editor.ffmpeg.graph_builder import (
    build_filtergraph,
    build_filtergraph_audit,
    timeline_segments,
)
from personal_video_editor.models.edit_operation import (
    AudioEffect,
    EditOperation,
    VisualEffect,
)
from personal_video_editor.models.project import ExportSettings


def _op(
    i: int,
    start_ms: int,
    end_ms: int,
    vfx: list[str] | None = None,
    afx: list[str] | None = None,
    enabled: bool = True,
    label: str | None = None,
) -> EditOperation:
    return EditOperation(
        id=f"op{i}",
        enabled=enabled,
        start_ms=start_ms,
        end_ms=end_ms,
        scene_label=label or f"op{i}",
        visual_effects=[VisualEffect(effect_type=n) for n in (vfx or [])],
        audio_effects=[AudioEffect(effect_type=n) for n in (afx or [])],
    )


def _vfrag(graph: str, needle: str) -> bool:
    return needle in graph


def test_single_effect_trim():
    """Test 1: a lone segment produces a trim with no extra effect filters."""
    ops = [_op(1, 2000, 5000, label="plain")]
    graph = build_filtergraph(ops, 1920, 1080, 8000)
    assert "[0:v]trim=start=2.000:end=5.000" in graph
    assert "zoompan" not in graph
    # Full timeline: leading plain + edited segment + trailing plain = 3 inputs.
    assert "concat=n=3" in graph
    _, en, conv, missing, _ = build_filtergraph_audit(ops, 1920, 1080, 8000)
    assert (en, conv, missing) == (1, 1, [])


def test_two_effects_same_segment_combined():
    """Test 2: zoom + brightness(eq) on one segment are both applied."""
    ops = [_op(1, 0, 10000, ["Tracking Zoom", "Warm Color Grade"], label="zoom+color")]
    graph = build_filtergraph(ops, 1920, 1080, 10000)
    assert _vfrag(graph, "zoompan")
    assert _vfrag(graph, "colortemperature")
    assert _vfrag(graph, "eq=")
    _, en, conv, missing, _ = build_filtergraph_audit(ops, 1920, 1080, 10000)
    assert (en, conv, missing) == (1, 1, [])


def test_three_effects_same_segment_combined():
    """Test 3: zoom + shake + color on one segment are all chained."""
    ops = [_op(1, 2000, 8000, ["Tracking Zoom", "Camera Shake", "Vignette"], label="combo")]
    graph = build_filtergraph(ops, 1920, 1080, 10000)
    for frag in ("zoompan", "crop=", "vignette="):
        assert _vfrag(graph, frag), f"expected {frag} in filter graph"
    # Labels are wired uniquely into a single concat.
    assert "[v0]" in graph and "[a0]" in graph
    assert "[vout]" in graph and "[aout]" in graph
    _, en, conv, missing, _ = build_filtergraph_audit(ops, 1920, 1080, 10000)
    assert (en, conv, missing) == (1, 1, [])


def test_multiple_timeline_segments_concat():
    """Test 4: non-overlapping segments produce separate concat inputs."""
    ops = [
        _op(1, 1000, 5000, ["Slow Motion"], label="segA"),
        _op(2, 6000, 9000, ["Vignette"], label="segB"),
    ]
    graph = build_filtergraph(ops, 1920, 1080, 12000)
    # plain(0-1) + segA + plain(5-6) + segB + plain(9-12) = 5 concat inputs.
    assert "concat=n=5" in graph
    assert "setpts=" in graph
    _, en, conv, missing, _ = build_filtergraph_audit(ops, 1920, 1080, 12000)
    assert (en, conv, missing) == (2, 2, [])


def test_overlapping_ops_merge_not_drop():
    """STEP 4 CASE A: two ops on the same range both apply (merged, not dropped)."""
    ops = [
        _op(1, 0, 10000, ["Tracking Zoom"], label="Zoom"),
        _op(2, 0, 10000, ["Warm Color Grade"], label="Color"),
    ]
    graph = build_filtergraph(ops, 1920, 1080, 10000)
    assert _vfrag(graph, "zoompan")
    assert _vfrag(graph, "colortemperature")
    # No operation is dropped: both count as converted, none missing.
    _, en, conv, missing, _ = build_filtergraph_audit(ops, 1920, 1080, 10000)
    assert (en, conv, missing) == (2, 2, [])


def test_all_registered_effects_apply():
    """Test 5: every registered visual effect produces its filter fragment."""
    from personal_video_editor.effects.registry import get_registry

    registry = get_registry()
    visual_names = registry.names("visual")
    ops = [
        _op(i, 0, 5000, [name], label=name)
        for i, name in enumerate(visual_names)
    ]
    graph = build_filtergraph(ops, 1920, 1080, 6000)
    _, en, conv, missing, _ = build_filtergraph_audit(ops, 1920, 1080, 6000)
    assert en == len(visual_names)
    assert conv == len(visual_names)
    assert missing == []
    # Each distinct effect fragment appears at least once.
    assert _vfrag(graph, "zoompan")  # zoom family
    assert _vfrag(graph, "setpts=")  # speed family
    assert _vfrag(graph, "vignette=")
    assert _vfrag(graph, "colortemperature=")
    assert _vfrag(graph, "tpad=")  # Hold Frame


def test_unknown_effect_warns_but_op_converts_as_trim():
    """STEP 2: an effect with no implementation is warned, not silently a full op drop."""
    ops = [_op(1, 0, 5000, ["No Such Effect"], label="ghost")]
    graph = build_filtergraph(ops, 1920, 1080, 6000)
    # The operation still yields a valid trim segment.
    assert "[0:v]trim=start=0.000:end=5.000" in graph
    _, en, conv, missing, _ = build_filtergraph_audit(ops, 1920, 1080, 6000)
    assert (en, conv, missing) == (1, 1, [])


def test_disabled_operations_excluded_from_conversion():
    """STEP 5: disabled ops are not converted and not reported missing."""
    ops = [
        _op(1, 0, 5000, ["Tracking Zoom"], enabled=True, label="On"),
        _op(2, 6000, 9000, ["Vignette"], enabled=False, label="Off"),
    ]
    _, en, conv, missing, _ = build_filtergraph_audit(ops, 1920, 1080, 10000)
    assert (en, conv) == (1, 1)
    assert missing == []


def test_render_verification_guard_passes_for_valid_plan():
    """STEP 5: build_render_command verifies before FFmpeg and does not raise."""
    ops = [
        _op(1, 0, 5000, ["Tracking Zoom"], label="Zoom"),
        _op(2, 6000, 9000, ["Camera Shake"], label="Shake"),
    ]
    cmd = build_render_command(
        Path("ffmpeg"), Path("src.mp4"), Path("out.mp4"),
        ops, ExportSettings(), 320, 240, 10000,
    )
    assert "-filter_complex" in cmd


# ── Timeline compositing (true time-range effects) ──────────────────────

import re


def _ranges_containing(graph: str, fragment: str) -> list[tuple[int, int]]:
    """Return (start_ms, end_ms) of every [0:v] segment whose chain has fragment."""
    ranges: list[tuple[int, int]] = []
    for m in re.finditer(r"\[0:v\]trim=start=([\d.]+):end=([\d.]+),[^;]*?" + re.escape(fragment), graph):
        ranges.append((int(round(float(m.group(1)) * 1000)), int(round(float(m.group(2)) * 1000))))
    return ranges


def test_compositing_overlap_splits_into_segments():
    """Test 1: Zoom 0-10 + Color 4-6 => 3 segments; color only in 4-6."""
    ops = [
        _op(1, 0, 10000, ["Tracking Zoom"], label="Zoom"),
        _op(2, 4000, 6000, ["Warm Color Grade"], label="Color"),
    ]
    segs = timeline_segments(ops, 10000)
    assert [(s, e) for s, e, _ in segs] == [(0, 4000), (4000, 6000), (6000, 10000)]
    assert [a for _, _, a in segs] == [["Zoom"], ["Zoom", "Color"], ["Zoom"]]

    graph = build_filtergraph(ops, 1920, 1080, 10000)
    assert _ranges_containing(graph, "colortemperature") == [(4000, 6000)]
    # Zoom is active across all three segments.
    assert len(_ranges_containing(graph, "zoompan")) == 3


def test_compositing_short_effect_scoped_to_its_range():
    """Test 2: short effect on 5-8 stays within 5-8 while a wider effect spans all."""
    ops = [
        _op(1, 5000, 8000, ["Punch-In"], label="Text"),
        _op(2, 0, 10000, ["Camera Shake"], label="Shake"),
    ]
    segs = timeline_segments(ops, 10000)
    assert [(s, e) for s, e, _ in segs] == [(0, 5000), (5000, 8000), (8000, 10000)]
    # Punch-In (zoompan) only in 5-8.
    assert _ranges_containing(build_filtergraph(ops, 1920, 1080, 10000), "zoompan") == [(5000, 8000)]


def test_compositing_three_overlapping_ops():
    """Test 3: Zoom 0-20, Color 5-15, Vignette 10-12 => 5 segments."""
    ops = [
        _op(1, 0, 20000, ["Tracking Zoom"], label="Zoom"),
        _op(2, 5000, 15000, ["Warm Color Grade"], label="Color"),
        _op(3, 10000, 12000, ["Vignette"], label="Vignette"),
    ]
    segs = timeline_segments(ops, 20000)
    assert [(s, e) for s, e, _ in segs] == [
        (0, 5000), (5000, 10000), (10000, 12000), (12000, 15000), (15000, 20000),
    ]
    assert [a for _, _, a in segs] == [
        ["Zoom"], ["Zoom", "Color"], ["Zoom", "Color", "Vignette"],
        ["Zoom", "Color"], ["Zoom"],
    ]
    graph = build_filtergraph(ops, 1920, 1080, 20000)
    # Vignette strictly within 10-12.
    assert _ranges_containing(graph, "vignette=") == [(10000, 12000)]
    # Color strictly within 5-15.
    assert _ranges_containing(graph, "colortemperature") == [(5000, 10000), (10000, 12000), (12000, 15000)]


def test_compositing_audio_segments_match_video():
    """Every composited video segment has a matching audio segment and a balanced concat."""
    ops = [
        _op(1, 0, 10000, ["Tracking Zoom"], afx=["Suspense Drone"], label="Zoom"),
        _op(2, 4000, 6000, ["Warm Color Grade"], label="Color"),
    ]
    graph = build_filtergraph(ops, 1920, 1080, 10000)
    vsegs = graph.count("[0:v]trim=start=")
    asegs = graph.count("[0:a]atrim=start=")
    assert vsegs == asegs, "video and audio segment counts must match for concat sync"
    m = re.search(r"concat=n=(\d+)", graph)
    assert m and int(m.group(1)) == vsegs
