"""Software (Pillow/numpy) implementations of the visual effects for preview.

Each handler receives ``(frame, ctx)`` and returns a processed ``PIL.Image``.
This is the *preview* side of the shared effect layer: the registry still owns
the canonical parameter defaults and priorities (read-only here); this module
only supplies a software rendering path that mirrors what the FFmpeg filter
builders in :mod:`visual_effects` produce.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

from personal_video_editor.effects.registry import get_registry

# Zoom amount per zoom variant, matching the `_zoompan` builders in visual_effects.
ZOOM_AMOUNTS: dict[str, float] = {
    "Snap Zoom": 0.18,
    "Tracking Zoom": 0.10,
    "Punch-In": 0.06,
    "Gentle Zoom": 0.04,
    "Push-In": 0.05,
    "Cinematic Zoom": 0.09,
}

# Speed effects change the source-timestamp mapping, not pixels.
SPEED_EFFECTS = ("Slow Motion", "Speed Ramp", "Speed Up")


@dataclass
class EffectContext:
    """Per-application context for a preview effect."""

    params: dict
    elapsed_in_op_ms: float  # preview_ms - op.start_ms
    op_duration_ms: float    # op.end_ms - op.start_ms


Handler = Callable[[Image.Image, EffectContext], Image.Image]


def resolved_params(effect_type: str, parameters: dict) -> dict:
    """Merge the registry's default params with the operation's params (read-only)."""
    definition = get_registry().get(effect_type)
    params = dict(definition.default_params) if definition else {}
    params.update(parameters or {})
    return params


def _zoom_amount(effect_type: str, ctx: EffectContext) -> float:
    amount = ZOOM_AMOUNTS.get(effect_type, 0.08)
    progress = ctx.elapsed_in_op_ms / max(ctx.op_duration_ms, 1)
    progress = max(0.0, min(progress, 1.0))
    if effect_type == "Snap Zoom":
        progress = 1.0  # instant, full amount
    return 1.0 + amount * progress


def _apply_zoom(frame: Image.Image, ctx: EffectContext) -> Image.Image:
    """Center crop-then-resize, approximating ffmpeg zoompan's zoom-to-crop."""
    # A keyframed zoom injects an explicit per-frame scale under ``_scale``
    # (1.0 = no zoom); otherwise fall back to the static amount-based zoom.
    scale = ctx.params.get("_scale")
    if scale is None:
        scale = _zoom_amount(ctx.params.get("_type", ""), ctx)
    if scale <= 1.0:
        return frame
    w, h = frame.size
    crop_w = int(w / scale)
    crop_h = int(h / scale)
    left = (w - crop_w) // 2
    top = (h - crop_h) // 2
    cropped = frame.crop((left, top, left + crop_w, top + crop_h))
    return cropped.resize((w, h), Image.LANCZOS)


def _apply_shake(frame: Image.Image, ctx: EffectContext) -> Image.Image:
    amount = float(ctx.params.get("amount", 8.0))
    amount = max(amount, 1.0)
    t = ctx.elapsed_in_op_ms / 1000.0
    # Match `crop=iw-amount:ih-amount:x='mod(t*120,amount)':y='mod(t*120,amount)'`.
    offset = (t * 120.0) % amount
    w, h = frame.size
    cw, ch = int(w - amount), int(h - amount)
    cropped = frame.crop((int(offset), int(offset), int(offset) + cw, int(offset) + ch))
    return cropped.resize((w, h), Image.LANCZOS)


def _apply_brightness(frame: Image.Image, ctx: EffectContext) -> Image.Image:
    value = float(ctx.params.get("brightness", 0.0))
    return ImageEnhance.Brightness(frame).enhance(1.0 + value)


def _apply_contrast(frame: Image.Image, ctx: EffectContext) -> Image.Image:
    value = float(ctx.params.get("contrast", 1.0))
    return ImageEnhance.Contrast(frame).enhance(value)


def _text_position(position: str, tw: int, th: int, w: int, h: int) -> tuple[int, int]:
    pos = str(position).lower()
    x = (w - tw) // 2
    y = (h - th) // 2
    if "top" in pos:
        y = 10
    elif "bottom" in pos:
        y = h - th - 10
    if "left" in pos:
        x = 10
    elif "right" in pos:
        x = w - tw - 10
    return x, y


def _load_font(fontfile: str, font_size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(fontfile, font_size)
    except Exception:  # noqa: BLE001 - fall back to bundled default font
        return ImageFont.load_default()


def _apply_text_overlay(frame: Image.Image, ctx: EffectContext) -> Image.Image:
    text = str(ctx.params.get("text", "Hello World"))
    font_size = int(ctx.params.get("font_size", 48))
    color = str(ctx.params.get("color", "white"))
    fontfile = str(ctx.params.get("fontfile", "C:/Windows/Fonts/arial.ttf"))
    font = _load_font(fontfile, font_size)
    w, h = frame.size
    draw = ImageDraw.Draw(frame)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x, y = _text_position(ctx.params.get("position", "center"), tw, th, w, h)
    draw.text((x, y - bbox[1]), text, font=font, fill=color)
    return frame


def _apply_speed(frame: Image.Image, ctx: EffectContext) -> Image.Image:
    """Speed has no per-frame pixel effect; only the source-time mapping changes."""
    return frame


# effect_type -> software handler. Effects not listed here are reported as skipped.
PREVIEW_EFFECTS: dict[str, Handler] = {
    "Snap Zoom": _apply_zoom,
    "Tracking Zoom": _apply_zoom,
    "Punch-In": _apply_zoom,
    "Gentle Zoom": _apply_zoom,
    "Push-In": _apply_zoom,
    "Cinematic Zoom": _apply_zoom,
    "Camera Shake": _apply_shake,
    "Brightness": _apply_brightness,
    "Contrast": _apply_contrast,
    "Text Overlay": _apply_text_overlay,
    "Slow Motion": _apply_speed,
    "Speed Ramp": _apply_speed,
    "Speed Up": _apply_speed,
    "Hold Frame": _apply_speed,  # freeze handled by source-time clamping in processor
}
