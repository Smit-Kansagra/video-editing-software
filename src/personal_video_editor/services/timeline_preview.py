"""Preview resolver for a multi-track timeline.

The :class:`EffectProcessor` already combines all active effects at a timestamp
with priority ordering; multi-track preview simply feeds it the operations that
are active across enabled tracks, in track order. For a single VIDEO track this
is identical to the previous single-track preview.
"""

from __future__ import annotations

from personal_video_editor.models.timeline import Timeline
from personal_video_editor.services.effect_processor import EffectProcessor


class TimelinePreviewResolver:
    """Wraps a :class:`Timeline` + :class:`EffectProcessor` for preview frames."""

    def __init__(
        self, timeline: Timeline, target_w: int = 960, target_h: int = 540
    ) -> None:
        self.timeline = timeline
        self.processor = EffectProcessor(target_w, target_h)

    def active_operations(self, ms: int):
        """Operations active at ``ms`` across enabled tracks (track order)."""
        return self.timeline.active_operations(ms)

    def active_effects_at(self, ms: int):
        """Return ``(active, skipped)`` resolved from the timeline's active ops."""
        return self.processor.active_effects_at(ms, self.active_operations(ms))

    def process_frame(self, frame, ms: int):
        """Apply the timeline's active effects to a decoded source frame."""
        return self.processor.process_frame(frame, ms, self.active_operations(ms))
