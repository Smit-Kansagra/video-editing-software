"""Keyframe evaluation and FFmpeg-expression generation for animated effects.

A keyframed effect carries a ``keyframes`` list in its parameters. Each entry is
a dict (``{timestamp_ms, value}`` — ``time`` is also accepted as an alias) or a
:class:`Keyframe`. This module normalizes that list, evaluates the interpolated
value at a timestamp, substitutes it into the preview parameters, and generates
a time-varying FFmpeg expression for export.

Timestamps are relative to the start of the operation (elapsed ms), which
matches both the preview's ``elapsed_in_op_ms`` and the export segment's local
clock after ``setpts=PTS-STARTPTS``.
"""

from __future__ import annotations

from typing import Any, Iterable, Optional

from personal_video_editor.models.keyframes import Keyframe


def normalize_keyframes(raw: Any) -> list[Keyframe]:
    """Coerce a ``keyframes`` parameter into sorted Keyframe objects.

    Accepts a list of dicts (``{timestamp_ms|time, value, interpolation}``),
    Keyframe objects, or ``None``. Returns an empty list when nothing valid is
    present.
    """
    if not raw:
        return []
    out: list[Keyframe] = []
    for item in raw:
        if isinstance(item, Keyframe):
            out.append(item)
            continue
        if not isinstance(item, dict):
            continue
        ts = item.get("timestamp_ms")
        if ts is None:
            ts = item.get("time")  # tolerate the shorthand used in examples
        if ts is None:
            continue
        out.append(
            Keyframe(
                timestamp_ms=int(ts),
                value=float(item.get("value", 0.0)),
                interpolation=item.get("interpolation", "linear"),
            )
        )
    out.sort(key=lambda k: k.timestamp_ms)
    return out


def keyframes_present(params: dict) -> bool:
    """True when ``params`` carries at least one usable keyframe."""
    return bool(normalize_keyframes(params.get("keyframes")))


def _ease(interpolation: str, t: float) -> float:
    """Map a normalized [0,1] fraction through the segment's easing curve."""
    t = max(0.0, min(t, 1.0))
    if interpolation == "ease_in":
        return t * t
    if interpolation == "ease_out":
        return 1.0 - (1.0 - t) * (1.0 - t)
    if interpolation == "bezier":
        # Cubic ease-in-out placeholder (smoothstep); a full Bezier control
        # curve can be layered in later without changing the public API.
        return t * t * (3.0 - 2.0 * t)
    return t  # linear


def evaluate(keyframes: Iterable[Keyframe], timestamp_ms: float) -> Optional[float]:
    """Interpolate the keyframed value at ``timestamp_ms``.

    - no keyframes          -> ``None``
    - single keyframe       -> its value
    - before the first      -> the first value (clamped)
    - after the last        -> the last value (clamped)
    - between two keyframes -> interpolated (using the upper keyframe's easing)
    """
    kfs = list(keyframes)
    if not kfs:
        return None
    if len(kfs) == 1:
        return kfs[0].value
    t = float(timestamp_ms)
    if t <= kfs[0].timestamp_ms:
        return kfs[0].value
    if t >= kfs[-1].timestamp_ms:
        return kfs[-1].value
    for i in range(len(kfs) - 1):
        a, b = kfs[i], kfs[i + 1]
        if a.timestamp_ms <= t <= b.timestamp_ms:
            span = b.timestamp_ms - a.timestamp_ms
            if span <= 0:
                return b.value
            frac = (t - a.timestamp_ms) / span
            eased = _ease(b.interpolation, frac)
            return a.value + (b.value - a.value) * eased
    return kfs[-1].value


def evaluate_params(raw_keyframes: Any, timestamp_ms: float) -> Optional[float]:
    """Convenience wrapper: normalize then evaluate a raw ``keyframes`` value."""
    return evaluate(normalize_keyframes(raw_keyframes), timestamp_ms)


# ── Preview parameter substitution ────────────────────────────────────
# Which parameter each effect's keyframe value animates. For the zoom family the
# keyframe value is a *scale* (1.0 = no zoom, 2.0 = 2x) and is injected under
# ``_scale`` so the existing zoom handler can pick it up; for color effects it
# overwrites the static parameter directly.
KEYFRAME_PARAM: dict[str, str] = {
    "Snap Zoom": "_scale",
    "Tracking Zoom": "_scale",
    "Punch-In": "_scale",
    "Gentle Zoom": "_scale",
    "Push-In": "_scale",
    "Cinematic Zoom": "_scale",
    "Brightness": "brightness",
    "Contrast": "contrast",
}


def apply_keyframes_to_params(
    effect_type: str, params: dict, elapsed_ms: float
) -> dict:
    """Return ``params`` with the keyframed parameter replaced by its value.

    Returns the original dict unchanged (no allocation) when the effect is not
    keyframable or has no keyframes, preserving static behavior exactly.
    """
    target = KEYFRAME_PARAM.get(effect_type)
    if target is None or not keyframes_present(params):
        return params
    value = evaluate_params(params.get("keyframes"), elapsed_ms)
    if value is None:
        return params
    out = dict(params)
    out[target] = float(value)
    return out


# ── FFmpeg export expression ──────────────────────────────────────────
def build_zoompan_expression(
    keyframes: Iterable[Keyframe], fps: float = 30
) -> Optional[str]:
    """Build a piecewise ``if()`` expression over zoompan's ``on`` variable.

    ``on`` is the output frame index (0-based), so each keyframe timestamp is
    converted to a frame number. The result is a nested ``if(lt(on,T_i), seg,
    ...)`` that holds the static value of the last keyframe once it is reached.
    Values are clamped to a small positive floor so zoompan never tries to
    divide by a zero zoom.
    """
    kfs = list(keyframes)
    if len(kfs) < 2:
        return None
    on_pts = [int(round(k.timestamp_ms / 1000.0 * fps)) for k in kfs]
    vals = [k.value for k in kfs]

    expr = f"{vals[-1]:.4f}"
    for i in range(len(kfs) - 2, -1, -1):
        t0, t1 = on_pts[i], on_pts[i + 1]
        v0, v1 = vals[i], vals[i + 1]
        if t1 > t0:
            seg = (
                f"{v0:.4f}+({v1:.4f}-{v0:.4f})"
                f"*min(max(on-{t0},0),{t1 - t0})/{t1 - t0}"
            )
        else:
            seg = f"{v1:.4f}"
        expr = f"if(lt(on,{t1}),{seg},{expr})"
    return f"max({expr},0.001)"


# ── Timeline marker data (STEP 6: data support only) ──────────────────
def keyframe_markers(params: dict) -> list[tuple[int, float]]:
    """Return ``[(timestamp_ms, value), ...]`` for a keyframed parameter."""
    return [(k.timestamp_ms, k.value) for k in normalize_keyframes(params.get("keyframes"))]


def timeline_keyframe_data(operation: Any) -> list[dict]:
    """Return per-effect keyframe marker data for a timeline effect bar.

    Each entry is ``{"effect_type", "markers": [(ts, value), ...]}``. This is a
    pure data structure for the timeline to render ``◆──◆──◆`` markers; the UI
    editing of keyframes is intentionally left to a later phase.
    """
    out: list[dict] = []
    for ve in getattr(operation, "visual_effects", []):
        markers = keyframe_markers(ve.parameters)
        if markers:
            out.append({"effect_type": ve.effect_type, "markers": markers})
    return out
