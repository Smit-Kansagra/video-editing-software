"""FFmpeg filter builders for visual effects.

Each builder receives (parameters, duration_ms) and returns an FFmpeg filter
chain fragment (commas separate filters) that transforms the incoming video.
"""

from __future__ import annotations

from typing import Callable, Optional

from personal_video_editor.models.effects import EffectDefinition


def _zoompan(direction: str = "in", amount: float = 0.08) -> Callable[[dict, int], str]:
    """Build a zoompan-based zoom. zoompan works on still frames; for clips we
    apply it at a sampled rate with d=1 to avoid excessive frame multiplication.
    """
    def _build(_params: dict, duration_ms: int) -> str:
        seconds = max(duration_ms / 1000.0, 0.1)
        # z=1 gives no zoom; ease from 1 to (1+amount) over the clip.
        z_start, z_end = 1.0, 1.0 + amount
        if direction == "out":
            z_start, z_end = z_end, z_start
        # Use zoompan at input fps via 'fps' with a small step to keep it smooth.
        # 's' must match output size; we pass through scale first.
        expr = f"zoompan=z='{z_start}+({z_end}-{z_start})*on/{int(seconds*25)}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:fps=30:s=1920x1080"
        return f"scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,{expr}"
    return _build


def _build_snap_zoom(_params: dict, _duration_ms: int) -> str:
    # A quick, large zoom-in held for the clip (approximation via zoompan).
    return _zoompan("in", 0.18)(_params, 1000)


def _build_slow_motion(params: dict, _duration_ms: int) -> str:
    factor = float(params.get("factor", 0.85))
    if factor <= 0:
        factor = 0.85
    # Slow-motion via setpts; frame interpolation omitted for simplicity.
    return f"setpts={1.0 / factor:.4f}*PTS"


def _build_speed_ramp(params: dict, _duration_ms: int) -> str:
    factor = float(params.get("factor", 1.2))
    if factor <= 0:
        factor = 1.2
    return f"setpts={1.0 / factor:.4f}*PTS"


def _build_vignette(params: dict, _duration_ms: int) -> str:
    amount = float(params.get("amount", 1.0))
    return f"vignette=PI/{amount + 0.5:.2f}"


def _build_camera_shake(params: dict, _duration_ms: int) -> str:
    amount = float(params.get("amount", 8.0))
    return f"crop=iw-{amount}:ih-{amount}:x='mod(t*120,{amount})':y='mod(t*120,{amount})',scale=1920:1080"


def _build_tracking_zoom(_params: dict, duration_ms: int) -> str:
    return _zoompan("in", 0.10)(_params, duration_ms)


def _build_punch_in(_params: dict, duration_ms: int) -> str:
    return _zoompan("in", 0.06)(_params, duration_ms)


def _build_gentle_zoom(_params: dict, duration_ms: int) -> str:
    return _zoompan("in", 0.04)(_params, duration_ms)


def _build_push_in(_params: dict, duration_ms: int) -> str:
    return _zoompan("in", 0.05)(_params, duration_ms)


def _build_cinematic_zoom(_params: dict, duration_ms: int) -> str:
    return _zoompan("in", 0.09)(_params, duration_ms)


def _build_warm_grade(params: dict, _duration_ms: int) -> str:
    saturation = float(params.get("saturation", 1.15))
    # Warmer tone: boost R, reduce B, raise saturation.
    return (
        f"colortemperature=temperature=6100,"
        f"eq=saturation={saturation:.2f}:contrast=1.05"
    )


def _build_reflection(params: dict, _duration_ms: int) -> str:
    amount = float(params.get("amount", 0.2))
    return f"eq=contrast=1.0:{'saturation=1.05' if amount else 'saturation=1.0'},unsharp=5:5:{amount:.2f}"


def _build_hold(params: dict, _duration_ms: int) -> str:
    # Freeze the frame for 'seconds' via tpad: add a still duplicate at the end.
    seconds = float(params.get("seconds", 0.35))
    return f"tpad=stop_mode=clone:stop_duration={seconds:.2f}"


def register_visual_effects(registry: dict) -> None:
    """Register all visual effect definitions into the given registry dict."""
    definitions: list[EffectDefinition] = [
        EffectDefinition("Snap Zoom", "visual", "Snap Zoom", "Quick punch-in zoom", {}, _build_snap_zoom),
        EffectDefinition("Slow Motion", "visual", "Slow Motion", "Slow down playback", {}, _build_slow_motion),
        EffectDefinition("Speed Ramp", "visual", "Speed Ramp", "Speed up or down", {}, _build_speed_ramp),
        EffectDefinition("Speed Up", "visual", "Speed Up", "Increase playback speed", {}, _build_speed_ramp),
        EffectDefinition("Vignette", "visual", "Vignette", "Darken frame edges", {}, _build_vignette),
        EffectDefinition("Camera Shake", "visual", "Camera Shake", "Subtle handheld shake", {}, _build_camera_shake),
        EffectDefinition("Tracking Zoom", "visual", "Tracking Zoom", "Follow-in zoom", {}, _build_tracking_zoom),
        EffectDefinition("Punch-In", "visual", "Punch-In", "Slight punch-in", {}, _build_punch_in),
        EffectDefinition("Gentle Zoom", "visual", "Gentle Zoom", "Slow gentle zoom", {}, _build_gentle_zoom),
        EffectDefinition("Push-In", "visual", "Push-In", "Smooth push-in", {}, _build_push_in),
        EffectDefinition("Cinematic Zoom", "visual", "Cinematic Zoom", "Slow cinematic zoom", {}, _build_cinematic_zoom),
        EffectDefinition("Warm Color Grade", "visual", "Warm Color Grade", "Warmer grade", {}, _build_warm_grade),
        EffectDefinition("Reflection Enhancement", "visual", "Reflection Enhancement", "Subtle clarity boost", {}, _build_reflection),
        EffectDefinition("Hold Frame", "visual", "Hold Frame", "Freeze final frame", {}, _build_hold),
    ]
    for d in definitions:
        registry[d.effect_type] = d
