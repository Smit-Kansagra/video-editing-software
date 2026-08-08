"""Tests for the FFmpeg filter graph builder."""

from pathlib import Path

from personal_video_editor.ffmpeg.graph_builder import (
    build_filtergraph,
    build_video_segment_chain,
    segment_count,
)
from personal_video_editor.parser.edit_plan_parser import parse_edit_plan

DEMO = Path(__file__).resolve().parents[2] / "demo" / "sample_edit_plan.txt"


def test_empty_plan_returns_empty_graph():
    assert build_filtergraph([]) == ""


def test_graph_has_expected_timeline():
    ops = parse_edit_plan(DEMO.read_text(encoding="utf-8"))
    graph = build_filtergraph(ops, 1920, 1080)
    assert segment_count(ops) == 10
    # Full-timeline output instead of a clip montage:
    # it opens at the very start of the source, wires every edited range in
    # place, and terminates with the concat outputs.
    assert graph.startswith("[0:v]trim=start=0.000:")
    assert "[vout]" in graph and "[aout]" in graph
    assert "concat=" in graph
    # Each edited segment is present as its own trim (>= the 10 edits).
    assert graph.count("[0:v]trim=start=") >= 10


def test_disabled_operations_are_excluded():
    ops = parse_edit_plan(DEMO.read_text(encoding="utf-8"))
    all_graph = build_filtergraph(ops, 1920, 1080)
    ops[0].enabled = False
    ops[1].enabled = False
    graph = build_filtergraph(ops, 1920, 1080)
    # Full timeline is still preserved...
    assert graph.startswith("[0:v]trim=start=0.000:")
    assert "[vout]" in graph
    # ...but the two disabled ranges are no longer produced as edited spans,
    # so the render has fewer segment fragments than the all-enabled case.
    assert graph.count("[0:v]trim=start=") < all_graph.count("[0:v]trim=start=")


def test_video_segment_chain_includes_effects():
    ops = parse_edit_plan(DEMO.read_text(encoding="utf-8"))
    chain = build_video_segment_chain(ops[1], 0, 1920, 1080)
    assert chain.startswith("[0:v]trim=start=")
    assert "setpts" in chain
    assert chain.endswith("[v0]")


def test_audio_segment_chain_labeled():
    from personal_video_editor.ffmpeg.graph_builder import build_audio_segment_chain

    ops = parse_edit_plan(DEMO.read_text(encoding="utf-8"))
    chain = build_audio_segment_chain(ops[1], 0)
    assert chain.startswith("[0:a]atrim=start=")
    assert chain.endswith("[a0]")


def test_preserve_duration_trim_back():
    ops = parse_edit_plan(DEMO.read_text(encoding="utf-8"))
    # op_6 requests "duration preserve karo"
    chain = build_video_segment_chain(ops[6], 0, 1920, 1080)
    assert "trim=duration=" in chain
