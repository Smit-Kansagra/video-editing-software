"""Keyframe data model for animated effects.

A keyframe pins a parameter's value at a point in time relative to the start of
its operation. Between keyframes the value is interpolated (linear by default,
or an easing curve). Keyframes are stored *inside* an effect's ``parameters``
under a ``keyframes`` key, so the ``EditOperation``/``VisualEffect`` model shape
is unchanged and static (non-keyframed) parameters keep working exactly as
before.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

InterpolationType = Literal["linear", "ease_in", "ease_out", "bezier"]


class Keyframe(BaseModel):
    """A single value at a point in time (milliseconds since operation start)."""

    timestamp_ms: int
    value: float
    interpolation: InterpolationType = "linear"
