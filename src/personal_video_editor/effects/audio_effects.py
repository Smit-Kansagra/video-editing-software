"""Audio effect definitions and filter builders.

The audio SFX (drone, heartbeat, etc.) are applied by the render pipeline as
overlay mixes from local files mapped in the asset library. These definitions
carry metadata and an optional per-effect filter applied to the *base* audio
stream (e.g. ducking); the default builder is an identity pass.
"""

from __future__ import annotations

from personal_video_editor.models.effects import EffectDefinition


def _identity(_params: dict, _duration_ms: int) -> str:
    return "anull"


def register_audio_effects(registry: dict) -> None:
    """Register all audio effect definitions into the given registry dict."""
    audio_effects = [
        "Suspense Drone",
        "Heartbeat",
        "Tension Riser",
        "Impact Hit",
        "Digging SFX",
        "Light Crunch",
        "Camera Click",
        "Soft Pop",
        "Water Ambience",
        "Light Splashes",
        "Footsteps",
        "Whoosh SFX",
        "Soft Wind",
        "Music Rise",
        "Low Rumble",
        "Chime",
    ]
    for effect in audio_effects:
        registry[effect] = EffectDefinition(
            effect_type=effect,
            category="audio",
            label=effect,
            description="Overlay SFX from the asset library",
            default_params={"volume": 1.0},
            builder=_identity,
        )
