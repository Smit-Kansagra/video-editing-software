"""Tests for the Hinglish-aware instruction parser."""

from personal_video_editor.parser.instruction_parser import (
    parse_visual_instruction,
    parse_audio_instruction,
    extract_scene_label,
)


def test_visual_speed_and_preserve():
    effects, speed, hold, preserve = parse_visual_instruction(
        "Snake confrontation par 0.85x slow-motion, slight shake; duration preserve karo"
    )
    assert "Slow Motion" in effects
    assert "Camera Shake" in effects
    assert speed == "0.85x"
    assert preserve is True


def test_hold_extraction():
    _, _, hold, _ = parse_visual_instruction("final frame ko 0.35 sec hold karo")
    assert hold == "0.35s hold"


def test_visual_zoom_keywords():
    effects, _, _, _ = parse_visual_instruction("Snake reveal par snap zoom, dark vignette")
    assert effects == ["Snap Zoom", "Vignette"]


def test_audio_effects():
    effects = parse_audio_instruction("Fast heartbeat + tension riser; lunge par impact hit")
    assert "Heartbeat" in effects
    assert "Tension Riser" in effects
    assert "Impact Hit" in effects


def test_scene_label():
    assert extract_scene_label("Snake reveal par snap zoom", 0) == "Snake reveal"
