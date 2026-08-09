"""EffectDefinition type used by the registry-driven effect system."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

# A build function returns an FFmpeg filter fragment (a comma-joined chain)
# that operates on the incoming video (for visual) or audio (for audio) stream.
EffectBuilder = Callable[[dict, int], str]


@dataclass(frozen=True)
class EffectDefinition:
    effect_type: str
    category: str  # "visual" | "audio"
    label: str
    description: str = ""
    default_params: dict = field(default_factory=dict)
    builder: EffectBuilder | None = None
    # Execution order within a segment's filter chain. Lower runs first.
    # Convention: 1-9 timing, 10-19 geometry, 20-29 color, 30+ overlay.
    priority: int = 50
