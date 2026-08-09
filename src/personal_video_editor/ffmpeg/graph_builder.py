"""Build FFmpeg filter graphs from edit operations.

Produces a -filter_complex string that trims each enabled segment from the
source, applies its visual/audio effects, normalizes resolution, and
concatenates the segments back into a single timeline.
"""

from __future__ import annotations

import logging

from typing import Any

from personal_video_editor.effects.registry import get_registry
from personal_video_editor.models.edit_operation import EditOperation
from personal_video_editor.utils.time_utils import format_seconds

logger = logging.getLogger(__name__)


class _SpanOp:
    """Lightweight stand-in for an EditOperation exposing the fields that the
    per-segment chain builders read. Used to re-enter a (possibly overlap-merged)
    segment with combined effects and a clamped time span without rebuilding the
    model."""

    __slots__ = (
        "start_ms",
        "end_ms",
        "visual_effects",
        "audio_effects",
        "preserve_segment_duration",
    )

    def __init__(
        self,
        start_ms: int,
        end_ms: int,
        visual_effects,
        audio_effects,
        preserve_segment_duration: bool,
    ) -> None:
        self.start_ms = start_ms
        self.end_ms = end_ms
        self.visual_effects = visual_effects
        self.audio_effects = audio_effects
        self.preserve_segment_duration = preserve_segment_duration


def _scale_spec(target_w: int, target_h: int) -> str:
    return (
        f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
        f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2,setsar=1"
    )


def build_video_segment_chain(
    op: EditOperation, index: int, target_w: int, target_h: int
) -> str:
    """Return the filter chain fragment for one video segment, ending in [vi]."""
    if op.start_ms is None or op.end_ms is None:
        return ""
    start_s = format_seconds(op.start_ms)
    end_s = format_seconds(op.end_ms)
    registry = get_registry()
    video_filters, _ = registry.effects_for_operation(op)

    parts = [f"[0:v]trim=start={start_s}:end={end_s}", "setpts=PTS-STARTPTS"]
    parts.append(_scale_spec(target_w, target_h))
    parts.extend(video_filters)

    # Preserve-duration: after any speed change (setpts), re-trim to the
    # original source duration so the segment's on-screen time is unchanged.
    speed = next(
        (
            v.parameters.get("factor")
            for v in op.visual_effects
            if v.effect_type in ("Speed Ramp", "Speed Up", "Slow Motion")
            and v.parameters.get("factor")
        ),
        None,
    )
    if speed is not None and op.preserve_segment_duration:
        src_dur_s = format_seconds(op.end_ms - op.start_ms)
        parts.append(f"trim=duration={src_dur_s}")

    # Normalize to the target resolution last. Effect chains (zooms, shake)
    # can resize to their own hardcoded frame size; scaling all segments to the
    # same final size with SAR 1:1 keeps every concat input matching.
    parts.append(_scale_spec(target_w, target_h))

    return ",".join(parts) + f"[v{index}]"


def build_audio_segment_chain(op: EditOperation, index: int) -> str:
    """Return the filter chain fragment for one audio segment, ending in [ai]."""
    if op.start_ms is None or op.end_ms is None:
        return ""
    start_s = format_seconds(op.start_ms)
    end_s = format_seconds(op.end_ms)
    registry = get_registry()
    _, audio_filters = registry.effects_for_operation(op)

    parts = [f"[0:a]atrim=start={start_s}:end={end_s}", "asetpts=PTS-STARTPTS"]
    parts.extend(audio_filters or ["anull"])
    return ",".join(parts) + f"[a{index}]"


def _is_renderable(op: EditOperation) -> bool:
    """An operation is renderable only if enabled and has a positive span."""
    return (
        op.enabled
        and op.start_ms is not None
        and op.end_ms is not None
        and op.end_ms > op.start_ms
    )


def _segment_intervals(
    enabled: list[EditOperation],
    duration_ms: int | None,
) -> list[tuple[int, int | None, list[EditOperation]]]:
    """Split the timeline at every operation boundary.

    Produces non-overlapping intervals that exactly cover the source. Each
    interval is ``(start_ms, end_ms, active_ops)`` where ``active_ops`` are the
    operations active across the whole interval.

    Because every interval is bounded by the union of all operation start/end
    points, each operation is either fully active in an interval or absent from
    it — enabling true time-range compositing (an effect applies only where its
    operation is active, not for the whole merged span).

    ``end_ms`` is ``None`` for the final open-ended trailing region when the
    source duration is unknown.
    """
    if not enabled:
        return []

    boundaries: set[int] = {0}
    for op in enabled:
        boundaries.add(op.start_ms)
        boundaries.add(op.end_ms)
    if duration_ms is not None:
        boundaries.add(duration_ms)
    boundaries = sorted(boundaries)

    intervals: list[tuple[int, int | None, list[EditOperation]]] = []
    for i in range(len(boundaries) - 1):
        s, e = boundaries[i], boundaries[i + 1]
        if e <= s:
            continue
        active = [op for op in enabled if op.start_ms <= s and op.end_ms >= e]
        intervals.append((s, e, active))

    # When the source duration is unknown, keep trailing unedited footage by
    # extending an open-ended plain interval after the last operation.
    if duration_ms is None:
        intervals.append((boundaries[-1], None, []))

    return intervals


def _merge_visual_effects(ops: list[EditOperation]) -> list[Any]:
    return [ve for op in ops for ve in op.visual_effects]


def _merge_audio_effects(ops: list[EditOperation]) -> list[Any]:
    return [ae for op in ops for ae in op.audio_effects]


def build_filtergraph_audit(
    operations: list[EditOperation],
    target_w: int = 1920,
    target_h: int = 1080,
    duration_ms: int | None = None,
) -> tuple[str, int, int, list[str], dict[str, dict]]:
    """Build the filter graph and report per-operation filter coverage.

    Returns ``(filtergraph, enabled_count, converted_count, missing_ids, op_map)``:

    - ``enabled_count``: renderable enabled operations received.
    - ``converted_count``: operations that actually produced FFmpeg filters.
    - ``missing_ids``: enabled operations that produced no filter (should be []).
    - ``op_map[op.id]``: dict with ``scene_label``/``start_ms``/``end_ms`` plus the
      ``video``/``audio`` filter fragments generated for that operation.
    """
    enabled = sorted(
        (op for op in operations if _is_renderable(op)),
        key=lambda o: o.start_ms,
    )
    if not enabled:
        return "", 0, 0, [], {}

    registry = get_registry()
    op_map: dict[str, dict] = {}
    for op in enabled:
        video_frags, audio_frags = registry.effects_for_operation(op)
        op_map[op.id] = {
            "scene_label": op.scene_label or op.id,
            "start_ms": op.start_ms,
            "end_ms": op.end_ms,
            "video": video_frags,
            "audio": audio_frags,
        }
        logger.debug(
            "Operation %s (%s): [%d-%d] visual=%s audio=%s",
            op.id,
            op.scene_label,
            op.start_ms,
            op.end_ms,
            [v.effect_type for v in op.visual_effects],
            [a.effect_type for a in op.audio_effects],
        )

    intervals = _segment_intervals(enabled, duration_ms)
    placed_ids = {o.id for _, _, active in intervals for o in active}

    chains: list[str] = []
    concat_inputs: list[str] = []

    def add_plain_span(start_ms: int, end_ms: int | None) -> None:
        """Append an untouched pass-through span covering [start_ms, end_ms)."""
        nonlocal seg
        if end_ms is not None and end_ms <= start_ms:
            return
        start_s = format_seconds(start_ms)
        end_f = f"end={format_seconds(end_ms)}" if end_ms is not None else ""
        chains.append(
            f"[0:v]trim=start={start_s}:{end_f},setpts=PTS-STARTPTS,"
            f"{_scale_spec(target_w, target_h)}[v{seg}]"
        )
        chains.append(
            f"[0:a]atrim=start={start_s}:{end_f},asetpts=PTS-STARTPTS,anull[a{seg}]"
        )
        concat_inputs.append(f"[v{seg}][a{seg}]")
        seg += 1

    seg = 0  # input-pair index for the concat filter
    for start, end, active in intervals:
        if end is None:
            # Open-ended trailing pass-through (source duration unknown).
            add_plain_span(start, None)
            continue
        # One segment per timeline interval; only the operations active in this
        # interval contribute effects (true time-range compositing).
        span = _SpanOp(
            start_ms=start,
            end_ms=end,
            visual_effects=_merge_visual_effects(active),
            audio_effects=_merge_audio_effects(active),
            preserve_segment_duration=any(o.preserve_segment_duration for o in active),
        )
        chains.append(build_video_segment_chain(span, seg, target_w, target_h))
        chains.append(build_audio_segment_chain(span, seg))
        concat_inputs.append(f"[v{seg}][a{seg}]")
        seg += 1

    n = len(concat_inputs)
    chains.append(f"{''.join(concat_inputs)}concat=n={n}:v=1:a=1[vout][aout]")

    missing_ids = [op.id for op in enabled if op.id not in placed_ids]
    return ";".join(chains), len(enabled), len(enabled) - len(missing_ids), missing_ids, op_map


def build_filtergraph(
    operations: list[EditOperation],
    target_w: int = 1920,
    target_h: int = 1080,
    duration_ms: int | None = None,
) -> str:
    """Build the full -filter_complex string for the enabled operations.

    Returns an empty string when there are no enabled segments (meaning the
    renderer should fall back to a plain transcode).
    """
    filtergraph, *_ = build_filtergraph_audit(operations, target_w, target_h, duration_ms)
    return filtergraph


def timeline_segments(
    operations: list[EditOperation],
    duration_ms: int | None = None,
) -> list[tuple[int, int | None, list[str]]]:
    """Return the compositing segments for reporting.

    Each entry is ``(start_ms, end_ms, [active operation labels])``. This is the
    exact split the filter graph is built from, useful for the timeline
    compositing report shown before rendering.
    """
    enabled = sorted(
        (op for op in operations if _is_renderable(op)),
        key=lambda o: o.start_ms,
    )
    return [
        (s, e, [op.scene_label or op.id for op in active])
        for s, e, active in _segment_intervals(enabled, duration_ms)
    ]


def timeline_effect_pipeline(
    operations: list[EditOperation],
    duration_ms: int | None = None,
) -> list[tuple[int, int | None, list[tuple[str, int]]]]:
    """Return the per-segment effect pipeline for reporting.

    Each entry is ``(start_ms, end_ms, [(effect_type, priority), ...])`` where the
    effects are deduplicated and ordered by priority (the order they execute in
    the filter chain).
    """
    registry = get_registry()
    enabled = sorted(
        (op for op in operations if _is_renderable(op)),
        key=lambda o: o.start_ms,
    )
    result: list[tuple[int, int | None, list[tuple[str, int]]]] = []
    for start, end, active in _segment_intervals(enabled, duration_ms):
        seen: set[str] = set()
        effects: list[tuple[str, int]] = []
        for op in active:
            for ve in op.visual_effects:
                if ve.effect_type in seen:
                    continue
                seen.add(ve.effect_type)
                effects.append((ve.effect_type, registry.priority_for(ve.effect_type)))
        effects.sort(key=lambda e: e[1])
        result.append((start, end, effects))
    return result


def segment_count(operations: list[EditOperation]) -> int:
    """Count enabled operations with valid timestamps."""
    return sum(1 for op in operations if _is_renderable(op))
