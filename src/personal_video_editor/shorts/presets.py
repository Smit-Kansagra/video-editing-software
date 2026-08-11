"""Deterministic creator presets and Smart Shorts Edit event generation."""

from __future__ import annotations

import random

from personal_video_editor.shorts.config import ShortsEffect, ShortsRenderConfig, ShortsSFXEvent


PRESETS: dict[str, dict[str, object]] = {
    "Clean": {"hook_strength": "Subtle", "visual_frequency": "Low", "sfx_frequency": "Low"},
    "Viral Balanced": {"hook_strength": "Balanced", "visual_frequency": "Medium", "sfx_frequency": "Medium"},
    "Meme": {"hook_strength": "Aggressive", "visual_frequency": "High", "sfx_frequency": "High"},
    "Story": {"hook_strength": "Subtle", "visual_frequency": "Low", "sfx_frequency": "Low"},
    "Custom": {},
}


def apply_preset(config: ShortsRenderConfig, name: str) -> ShortsRenderConfig:
    """Return a copy with preset controls applied; all controls remain editable."""
    values = PRESETS.get(name, {})
    return config.model_copy(update={"preset": name, **values})


def generate_smart_edit(
    config: ShortsRenderConfig,
    sfx_mappings: dict[str, str] | None = None,
) -> ShortsRenderConfig:
    """Generate reviewable, well-spaced editing events from sensible defaults."""
    duration = config.duration or min(config.source_duration, 60.0) or 30.0
    rng = random.Random(config.smart_seed)
    effects: list[ShortsEffect] = []
    sfx: list[ShortsSFXEvent] = []

    if config.hook_enabled:
        effects.append(ShortsEffect(id=f"smart-{config.smart_seed}-hook", effect_type="Hook Zoom", start_time=0.0, duration=min(config.hook_duration, duration), intensity=config.hook_strength))

    spacing = {"Low": 8.0, "Medium": 5.5, "High": 3.8}.get(config.visual_frequency, 5.5)
    choices = ["Punch Zoom", "Contrast Pulse", "Micro Zoom", "Highlight Flash"]
    at = max(config.hook_duration + 1.0, spacing)
    while at < max(0.0, duration - 0.5):
        effect_type = choices[rng.randrange(len(choices))]
        effects.append(ShortsEffect(id=f"smart-{config.smart_seed}-visual-{len(effects)}", effect_type=effect_type, start_time=round(at, 2), duration=0.35, intensity=config.visual_intensity))
        at += spacing + rng.uniform(0.4, 1.6)

    mappings = sfx_mappings or {}
    if config.auto_sfx:
        for effect in effects:
            preferred = "Impact Hit" if "Hook" in effect.effect_type or "Punch" in effect.effect_type else "Whoosh"
            path = mappings.get(preferred) or mappings.get("Whoosh SFX", "")
            if path:
                sfx.append(ShortsSFXEvent(id=f"smart-{config.smart_seed}-sfx-{len(sfx)}", category=preferred, path=path, start_time=effect.start_time, volume=0.75))

    return config.model_copy(update={
        "resolution": "1080x1920",
        "layout_mode": "Fill",
        "hook_enabled": True,
        "hook_strength": "Balanced",
        "auto_visuals": True,
        "visual_frequency": "Medium",
        "audio_enhancement": "Normal",
        "effects": effects,
        "sfx_events": sfx,
    })
