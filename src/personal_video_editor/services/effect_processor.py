"""Shared preview effect processor.

Resolves which effects are active at a given timeline timestamp (respecting
enabled state, start/end bounds, and priority) and applies them to a PIL frame
in software. This is the *preview* half of the shared effect layer; the export
half remains the FFmpeg graph. Both read the same registry so the effect order
and parameters match.
"""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image

from personal_video_editor.effects.preview_effects import (
    PREVIEW_EFFECTS,
    SPEED_EFFECTS,
    EffectContext,
    Handler,
    resolved_params,
)
from personal_video_editor.effects.registry import get_registry
from personal_video_editor.models.edit_operation import EditOperation
from personal_video_editor.services.keyframe_engine import apply_keyframes_to_params


@dataclass
class ActiveEffect:
    """One effect active at a preview timestamp, ordered for execution."""

    effect_type: str
    priority: int
    params: dict
    op: EditOperation
    elapsed_in_op_ms: float


class EffectProcessor:
    """Pure, headless effect resolution + application (no Qt, no ffmpeg)."""

    def __init__(self, target_w: int = 960, target_h: int = 540) -> None:
        self.target_w = target_w
        self.target_h = target_h

    # ── Active-effect resolution ─────────────────────────────────────
    def active_effects_at(
        self, preview_ms: int, operations: list[EditOperation]
    ) -> tuple[list[ActiveEffect], list[str]]:
        """Return (active_effects, skipped_types) at ``preview_ms``.

        An operation contributes effects only when it is enabled and
        ``start_ms <= preview_ms < end_ms`` (half-open, matching the timeline
        segmentation engine). Effects that have no software implementation are
        collected into ``skipped_types``.
        """
        active: list[ActiveEffect] = []
        skipped: list[str] = []
        for op in operations:
            if not op.enabled:
                continue
            if op.start_ms is None or op.end_ms is None:
                continue
            if not (op.start_ms <= preview_ms < op.end_ms):
                continue
            for ve in op.visual_effects:
                priority = get_registry().priority_for(ve.effect_type)
                if ve.effect_type in PREVIEW_EFFECTS:
                    params = resolved_params(ve.effect_type, ve.parameters)
                    params["_type"] = ve.effect_type
                    active.append(
                        ActiveEffect(
                            effect_type=ve.effect_type,
                            priority=priority,
                            params=params,
                            op=op,
                            elapsed_in_op_ms=float(preview_ms - op.start_ms),
                        )
                    )
                else:
                    skipped.append(ve.effect_type)
        active.sort(key=lambda e: (e.priority, e.op.id, e.effect_type))
        return active, skipped

    # ── Application ───────────────────────────────────────────────────
    def process_frame(
        self, pil: Image.Image, preview_ms: int, operations: list[EditOperation]
    ) -> Image.Image:
        """Downscale the source frame to the target canvas and apply active effects."""
        frame = pil.convert("RGB")
        if frame.size != (self.target_w, self.target_h):
            frame = frame.resize((self.target_w, self.target_h), Image.LANCZOS)

        active, _ = self.active_effects_at(preview_ms, operations)
        for eff in active:
            handler: Handler | None = PREVIEW_EFFECTS.get(eff.effect_type)
            if handler is None:
                continue
            # Keyframes animate a parameter over the operation; evaluate at the
            # frame's elapsed time and substitute the animated value in place.
            params = apply_keyframes_to_params(
                eff.effect_type, eff.params, eff.elapsed_in_op_ms
            )
            ctx = EffectContext(
                params=params,
                elapsed_in_op_ms=eff.elapsed_in_op_ms,
                op_duration_ms=max(eff.op.end_ms - eff.op.start_ms, 1),
            )
            try:
                frame = handler(frame, ctx)
            except Exception:  # noqa: BLE001 - one failing effect must not kill preview
                continue
        return frame

    # ── Time mapping (speed / hold) ───────────────────────────────────
    def _speed_factor(self, op: EditOperation) -> float:
        for ve in op.visual_effects:
            if ve.effect_type in SPEED_EFFECTS:
                try:
                    return float(ve.parameters.get("factor", 1.0) or 1.0)
                except (TypeError, ValueError):
                    return 1.0
        return 1.0

    def source_timestamp_ms(self, preview_ms: int, op: EditOperation) -> float:
        """Map a preview timestamp to the source timestamp to decode.

        Mirrors ffmpeg ``setpts={1/factor}*PTS``: when a speed effect is active,
        source advances ``1/factor`` ms per preview ms. Clamped to the source
        segment so a hold frame / end bounds never decode past the operation.
        """
        factor = self._speed_factor(op)
        source_t = op.start_ms + (preview_ms - op.start_ms) / factor
        source_t = max(source_t, float(op.start_ms))
        source_t = min(source_t, float(op.end_ms))
        return source_t

    # ── Audit ────────────────────────────────────────────────────────
    def audit(self, preview_ms: int, active: list[ActiveEffect], skipped: list[str]) -> None:
        """Print the PREVIEW PIPELINE block for the current timestamp."""
        print("PREVIEW PIPELINE")
        print(f"timestamp: {preview_ms} ms")
        print("active effects:")
        if not active:
            print("  none")
        for eff in active:
            print(f"  [x] {eff.effect_type} (priority {eff.priority})")
        print("skipped:")
        if not skipped:
            print("  none")
        else:
            for name in dict.fromkeys(skipped):
                print(f"  [ ] {name} (no software implementation)")