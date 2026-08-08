"""Registry-driven effect system.

Central store mapping canonical effect_type names to their EffectDefinitions,
and building FFmpeg filter fragments for a given operation.
"""

from __future__ import annotations

from typing import Iterable

from personal_video_editor.effects.audio_effects import register_audio_effects
from personal_video_editor.effects.visual_effects import register_visual_effects
from personal_video_editor.models.effects import EffectDefinition
from personal_video_editor.models.edit_operation import (
    AudioEffect,
    EditOperation,
    VisualEffect,
)


class EffectRegistry:
    """Registry of all effect definitions with build helpers."""

    def __init__(self) -> None:
        self._definitions: dict[str, EffectDefinition] = {}
        register_visual_effects(self._definitions)
        register_audio_effects(self._definitions)

    def get(self, effect_type: str) -> EffectDefinition | None:
        return self._definitions.get(effect_type)

    def has(self, effect_type: str) -> bool:
        return effect_type in self._definitions

    def categories(self) -> set[str]:
        return {d.category for d in self._definitions.values()}

    def names(self, category: str | None = None) -> list[str]:
        names = [
            name
            for name, d in self._definitions.items()
            if category is None or d.category == category
        ]
        return sorted(names)

    def build_visual_filter(self, effect: VisualEffect, duration_ms: int) -> str:
        """Return an FFmpeg filter fragment for a visual effect."""
        definition = self._definitions.get(effect.effect_type)
        if definition is None or definition.builder is None:
            return ""
        params = dict(definition.default_params)
        params.update(effect.parameters or {})
        return definition.builder(params, duration_ms)

    def build_audio_filter(self, effect: AudioEffect, duration_ms: int) -> str:
        """Return an FFmpeg filter fragment for an audio effect."""
        definition = self._definitions.get(effect.effect_type)
        if definition is None or definition.builder is None:
            return "anull"
        params = dict(definition.default_params)
        params.update(effect.parameters or {})
        return definition.builder(params, duration_ms)

    def effects_for_operation(self, op: EditOperation) -> tuple[list[str], list[str]]:
        """Return (video_filter_fragments, audio_filter_fragments) for an operation."""
        duration_ms = max(op.end_ms - op.start_ms, 1)
        video_parts = [self.build_visual_filter(v, duration_ms) for v in op.visual_effects]
        audio_parts = [self.build_audio_filter(a, duration_ms) for a in op.audio_effects]
        return [p for p in video_parts if p], [p for p in audio_parts if p]


_default_registry: EffectRegistry | None = None


def get_registry() -> EffectRegistry:
    """Return the process-wide default effect registry (lazy singleton)."""
    global _default_registry
    if _default_registry is None:
        _default_registry = EffectRegistry()
    return _default_registry
