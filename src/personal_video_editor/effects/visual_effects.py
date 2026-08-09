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
        # Lazy import avoids a circular import at module load: this package's
        # eager services init pulls graph_builder -> registry -> visual_effects
        # before keyframe_engine's own service imports are safe to resolve.
        from personal_video_editor.services.keyframe_engine import (
            build_zoompan_expression,
            keyframes_present,
            normalize_keyframes,
        )

        seconds = max(duration_ms / 1000.0, 0.1)
        # z=1 gives no zoom; ease from 1 to (1+amount) over the clip.
        z_start, z_end = 1.0, 1.0 + amount
        if direction == "out":
            z_start, z_end = z_end, z_start
        # Keyframed zoom: build a time-varying expression from the keyframes so
        # the zoom scales over the clip instead of a static ramp. Static params
        # (no ``keyframes``) fall through to the exact expression below.
        if keyframes_present(_params):
            animated = build_zoompan_expression(normalize_keyframes(_params.get("keyframes")))
            if animated is not None:
                expr = (
                    f"zoompan=z='{animated}':x='iw/2-(iw/zoom/2)':"
                    f"y='ih/2-(ih/zoom/2)':d=1:fps=30:s=1920x1080"
                )
                return f"scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,{expr}"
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


def _escape_drawtext(text: str) -> str:
    """Escape characters that are special to the ffmpeg drawtext filter."""
    return (
        str(text)
        .replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
    )


def _text_position(position: str) -> tuple[str, str]:
    """Map a position keyword to drawtext x/y expressions."""
    pos = str(position).lower()
    x = "(w-text_w)/2"
    y = "(h-text_h)/2"
    if "top" in pos:
        y = "10"
    elif "bottom" in pos:
        y = "h-th-10"
    if "left" in pos:
        x = "10"
    elif "right" in pos:
        x = "w-tw-10"
    return x, y


def _build_text_overlay(params: dict, _duration_ms: int) -> str:
    text = _escape_drawtext(params.get("text", "Hello World"))
    font_size = int(params.get("font_size", 48))
    color = str(params.get("color", "white"))
    # drawtext cannot resolve a default font without fontconfig; pass an explicit
    # Windows font so the filter doesn't segfault. Overridable via parameters.
    fontfile = _escape_drawtext(params.get("fontfile", "C:/Windows/Fonts/arial.ttf"))
    x, y = _text_position(params.get("position", "center"))
    return (
        f"drawtext=text='{text}':fontsize={font_size}:fontcolor={color}:"
        f"fontfile='{fontfile}':x={x}:y={y}"
    )


def _build_brightness(params: dict, _duration_ms: int) -> str:
    value = float(params.get("brightness", 0.0))
    return f"eq=brightness={value:.3f}"


def _build_contrast(params: dict, _duration_ms: int) -> str:
    value = float(params.get("contrast", 1.0))
    return f"eq=contrast={value:.3f}"


def register_visual_effects(registry: dict) -> None:
    """Register all visual effect definitions into the given registry dict."""
    definitions: list[EffectDefinition] = [
        # Timing (priority 5)
        EffectDefinition("Slow Motion", "visual", "Slow Motion", "Slow down playback", {}, _build_slow_motion, priority=5),
        EffectDefinition("Speed Ramp", "visual", "Speed Ramp", "Speed up or down", {}, _build_speed_ramp, priority=5),
        EffectDefinition("Speed Up", "visual", "Speed Up", "Increase playback speed", {}, _build_speed_ramp, priority=5),
        # Geometry (priority 10)
        EffectDefinition("Snap Zoom", "visual", "Snap Zoom", "Quick punch-in zoom", {}, _build_snap_zoom, priority=10),
        EffectDefinition("Camera Shake", "visual", "Camera Shake", "Subtle handheld shake", {}, _build_camera_shake, priority=10),
        EffectDefinition("Tracking Zoom", "visual", "Tracking Zoom", "Follow-in zoom", {}, _build_tracking_zoom, priority=10),
        EffectDefinition("Punch-In", "visual", "Punch-In", "Slight punch-in", {}, _build_punch_in, priority=10),
        EffectDefinition("Gentle Zoom", "visual", "Gentle Zoom", "Slow gentle zoom", {}, _build_gentle_zoom, priority=10),
        EffectDefinition("Push-In", "visual", "Push-In", "Smooth push-in", {}, _build_push_in, priority=10),
        EffectDefinition("Cinematic Zoom", "visual", "Cinematic Zoom", "Slow cinematic zoom", {}, _build_cinematic_zoom, priority=10),
        # Color (priority 20)
        EffectDefinition("Vignette", "visual", "Vignette", "Darken frame edges", {}, _build_vignette, priority=20),
        EffectDefinition("Warm Color Grade", "visual", "Warm Color Grade", "Warmer grade", {}, _build_warm_grade, priority=20),
        EffectDefinition("Reflection Enhancement", "visual", "Reflection Enhancement", "Subtle clarity boost", {}, _build_reflection, priority=20),
        EffectDefinition("Brightness", "visual", "Brightness", "Adjust brightness", {"brightness": 0.0}, _build_brightness, priority=20),
        EffectDefinition("Contrast", "visual", "Contrast", "Adjust contrast", {"contrast": 1.0}, _build_contrast, priority=20),
        # Hold frame (priority 25)
        EffectDefinition("Hold Frame", "visual", "Hold Frame", "Freeze final frame", {}, _build_hold, priority=25),
        # Overlay (priority 30)
        EffectDefinition("Text Overlay", "visual", "Text Overlay", "Draw text over the frame", {"text": "Hello World", "font_size": 48, "color": "white", "position": "center", "fontfile": "C:/Windows/Fonts/arial.ttf"}, _build_text_overlay, priority=30),
    ]
    for d in definitions:
        registry[d.effect_type] = d
