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
