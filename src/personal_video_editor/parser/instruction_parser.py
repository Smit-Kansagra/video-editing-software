"""Deterministic parsing of visual and audio instruction lines (Hinglish-aware).

Maps keywords found in raw instruction text to canonical effect names and
extracts scalar metadata (speed multiplier, hold duration, preserve-duration flag).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# ── Effect keyword catalogs ────────────────────────────────────────────
VISUAL_EFFECT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Snap Zoom": ("snap zoom",),
    "Slow Motion": ("slow-motion", "slow motion", "slowmo"),
    "Speed Ramp": ("speed ramp",),
    "Vignette": ("vignette",),
    "Camera Shake": ("shake", "slight shake"),
    "Tracking Zoom": ("tracking zoom",),
    "Punch-In": ("punch-in", "punch in"),
    "Gentle Zoom": ("gentle zoom",),
    "Push-In": ("push-in", "push in", "pushin"),
    "Cinematic Zoom": ("cinematic zoom",),
    "Warm Color Grade": ("warm color grade", "warmer grade", "color grade"),
    "Reflection Enhancement": ("reflection",),
    "Speed Up": ("speed up",),
    "Brightness": ("brightness", "brighten", "brighter"),
    "Contrast": ("contrast",),
    "Text Overlay": ("text overlay", "text", "caption", "title", "subtitle"),
}

AUDIO_EFFECT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Suspense Drone": ("suspense drone", "drone"),
    "Heartbeat": ("heartbeat", "heart beat"),
    "Tension Riser": ("tension riser", "riser"),
    "Impact Hit": ("impact hit", "lunge par impact"),
    "Digging SFX": ("scratching", "digging"),
    "Light Crunch": ("crunch",),
    "Camera Click": ("camera-click", "camera click", "click"),
    "Soft Pop": ("pop",),
    "Water Ambience": ("water ambience", "water"),
    "Light Splashes": ("splashes", "splash"),
    "Footsteps": ("footsteps", "footstep"),
    "Whoosh SFX": ("whoosh", "whooshes"),
    "Soft Wind": ("wind",),
    "Music Rise": ("music rise", "emotional music"),
    "Low Rumble": ("rumble",),
    "Chime": ("chime",),
}


@dataclass
class ParsedInstruction:
    """Structured result of parsing one visual/audio instruction pair."""

    visual_effects: list[str] = field(default_factory=list)
    audio_effects: list[str] = field(default_factory=list)
    speed: str | None = None
    hold: str | None = None
    preserve_duration: bool = False
    scene_label: str = ""
    inferred_fields: list[str] = field(default_factory=list)
    warning_messages: list[str] = field(default_factory=list)


def _match_effects(text: str, catalog: dict[str, tuple[str, ...]]) -> list[str]:
    lowered = text.lower()
    effects: list[str] = []
    for effect, keywords in catalog.items():
        if any(kw in lowered for kw in keywords):
            if effect not in effects:
                effects.append(effect)
    return effects


def parse_visual_instruction(visual_line: str) -> tuple[list[str], str | None, str | None, bool]:
    """Return (visual_effects, speed, hold, preserve_duration)."""
    effects = _match_effects(visual_line, VISUAL_EFFECT_KEYWORDS)
    lowered = visual_line.lower()

    speed: str | None = None
    speed_match = re.search(r"(\d+\.?\d*)x", visual_line)
    if speed_match:
        speed = speed_match.group(1) + "x"
    elif "speed up" in lowered:
        speed = "1.20x"

    hold: str | None = None
    hold_match = re.search(r"(\d+\.?\d*)\s*(?:sec|s|second)\s*hold", lowered)
    if not hold_match:
        hold_match = re.search(r"(\d+\.?\d*)\s*(?:sec|s|second)", lowered)
    if hold_match:
        hold = f"{hold_match.group(1)}s hold"

    preserve_duration = "duration preserve" in lowered or "duration preserve karo" in lowered

    return effects, speed, hold, preserve_duration


def parse_audio_instruction(audio_line: str) -> list[str]:
    """Return the list of audio effects present in the instruction."""
    return _match_effects(audio_line, AUDIO_EFFECT_KEYWORDS)


def extract_scene_label(visual_line: str, index: int) -> str:
    """Derive a human-readable scene label from the visual instruction."""
    if not visual_line:
        return f"Scene {index + 1}"
    for sep in ("par", ";"):
        if sep in visual_line:
            return visual_line.split(sep)[0].strip()
    return f"Scene {index + 1}"


def parse_instruction_pair(visual_line: str, audio_line: str, index: int = 0) -> ParsedInstruction:
    """Parse a visual+audio instruction pair into a full ParsedInstruction."""
    result = ParsedInstruction()
    result.visual_effects, result.speed, result.hold, result.preserve_duration = (
        parse_visual_instruction(visual_line)
    )
    result.audio_effects = parse_audio_instruction(audio_line)
    result.scene_label = extract_scene_label(visual_line, index)
    return result
