"""Tests for the full edit-plan parser against the demo fixture."""

from pathlib import Path

from personal_video_editor.parser.edit_plan_parser import parse_edit_plan, to_card_dict

DEMO = Path(__file__).resolve().parents[2] / "demo" / "sample_edit_plan.txt"


def test_demo_fixture_yields_exactly_10_operations():
    ops = parse_edit_plan(DEMO.read_text(encoding="utf-8"))
    assert len(ops) == 10


def test_demo_first_operation():
    ops = parse_edit_plan(DEMO.read_text(encoding="utf-8"))
    op = ops[0]
    assert op.id == "op_0"
    assert op.start_ms == 251251
    # Single-timestamp block gets an inferred +2s end -> warning status.
    assert op.end_ms == 253251
    assert op.status == "warning"
    assert [v.effect_type for v in op.visual_effects] == ["Snap Zoom", "Vignette"]


def test_demo_ranged_operation_is_valid():
    ops = parse_edit_plan(DEMO.read_text(encoding="utf-8"))
    op = ops[1]
    assert op.status == "valid"
    assert op.start_ms == 254554
    assert op.end_ms == 266967


def test_speed_and_hold_effects_are_attached():
    ops = parse_edit_plan(DEMO.read_text(encoding="utf-8"))
    # op_6: "1.20x speed ramp, duration preserve karo"
    op6 = ops[6]
    assert any(v.effect_type == "Speed Ramp" and v.parameters.get("factor") == 1.20 for v in op6.visual_effects)
    assert op6.preserve_segment_duration is True
    # op_4: "final frame ko 0.35 sec hold karo"
    op4 = ops[4]
    assert any(v.effect_type == "Hold Frame" and v.parameters.get("seconds") == 0.35 for v in op4.visual_effects)


def test_to_card_dict_shape():
    ops = parse_edit_plan("05:00.000–05:10.000\nZoom par gentle zoom\nsoft chime")
    card = to_card_dict(ops[0])
    assert card["start"] == "05:00.000"
    assert card["end"] == "05:10.000"
    assert card["status"] == "valid"
    assert card["visual_effects"] == [{"effect_type": "Gentle Zoom", "parameters": {}}]
