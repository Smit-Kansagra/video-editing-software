"""Build FFmpeg filter graphs from edit operations.

Produces a -filter_complex string that trims each enabled segment from the
source, applies its visual/audio effects, normalizes resolution, and
concatenates the segments back into a single timeline.
"""

from __future__ import annotations

from personal_video_editor.effects.registry import get_registry
from personal_video_editor.models.edit_operation import EditOperation
from personal_video_editor.utils.time_utils import format_seconds


class _SpanOp:
    """Lightweight stand-in for an EditOperation exposing the fields that the
    per-segment chain builders read. Used to re-enter clips with a clamped
    (possibly overlap-trimmed) time span without rebuilding the model."""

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


def build_filtergraph(
    operations: list[EditOperation],
    target_w: int = 1920,
    target_h: int = 1080,
    duration_ms: int | None = None,
) -> str:
    """Build the full -filter_complex string for the enabled operations.

    Produces a complete output timeline: unmarked portions of the source pass
    through untouched, while each annotated range becomes an edited segment
    inserted in place. The result is the full source video (same length, edits
    applied in their original positions), not a montage of clips.

    duration_ms (optional) bounds the final pass-through span so a trailing
    zero-length fragment is never produced for an edit ending at the source's
    end.

    Returns an empty string when there are no enabled segments (meaning the
    renderer should fall back to a plain transcode).
    """
    enabled = sorted(
        (
            op
            for op in operations
            if op.enabled
            and op.start_ms is not None
            and op.end_ms is not None
            and op.end_ms > op.start_ms
        ),
        key=lambda o: o.start_ms,
    )
    if not enabled:
        return ""

    chains: list[str] = []
    concat_inputs: list[str] = []
    cursor_ms = 0  # end of the last emitted span in source time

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
    for op in enabled:
        start = max(op.start_ms, cursor_ms)
        end = op.end_ms
        if end <= cursor_ms:
            continue  # fully overlaps previous span
        if start > cursor_ms:
            add_plain_span(cursor_ms, start)  # untouched gap before this edit

        # Drop-in placeholder with the (clamped) span so the existing
        # segment chain builders stay untouched.
        span = _SpanOp(
            start_ms=start,
            end_ms=end,
            visual_effects=op.visual_effects,
            audio_effects=op.audio_effects,
            preserve_segment_duration=op.preserve_segment_duration,
        )
        chains.append(build_video_segment_chain(span, seg, target_w, target_h))
        chains.append(build_audio_segment_chain(span, seg))
        concat_inputs.append(f"[v{seg}][a{seg}]")
        seg += 1
        cursor_ms = end

    # Append a final pass-through span so the rest of the source (after the
    # last edit) is preserved. Bound it by the known source duration so a span
    # cannot be requested past the end (or produce an empty fragment).
    add_plain_span(cursor_ms, duration_ms if duration_ms is not None else None)

    n = len(concat_inputs)
    chains.append(f"{''.join(concat_inputs)}concat=n={n}:v=1:a=1[vout][aout]")
    return ";".join(chains)


def segment_count(operations: list[EditOperation]) -> int:
    """Count enabled operations with valid timestamps."""
    return sum(
        1
        for op in operations
        if op.enabled and op.start_ms is not None and op.end_ms is not None
    )
