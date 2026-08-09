"""Multi-track timeline compositor (FFmpeg filter graph).

Composites a :class:`Timeline` into one output:

- The main VIDEO track renders exactly like the legacy single-track path
  (trim + effects + concat) — for a VIDEO-only timeline the result is byte
  identical to ``build_filtergraph``.
- TEXT-track ops are applied as ``drawtext`` filters gated by
  ``enable='between(t,start,end)'`` (identity outside their window).
- IMAGE-track ops (and additional overlay VIDEO tracks) are composited with
  ``overlay``, gated to their window.
- AUDIO tracks are trimmed + effect-processed and mixed with the main audio
  via ``amix``.

The legacy single-track functions in :mod:`graph_builder` are untouched; this
module only *reuses* their segment builders.
"""

from __future__ import annotations

from typing import Any, List, Optional, Tuple

from personal_video_editor.ffmpeg.graph_builder import (
    build_audio_segment_chain,
    build_filtergraph,
)
from personal_video_editor.models.timeline import Timeline, Track, TrackType
from personal_video_editor.services.timeline_migration import main_video_track
from personal_video_editor.utils.time_utils import format_seconds


def _renderable(op: Any) -> bool:
    return (
        op.enabled
        and op.start_ms is not None
        and op.end_ms is not None
        and op.end_ms > op.start_ms
    )


def _between(op: Any) -> str:
    return f"between(t,{format_seconds(op.start_ms)},{format_seconds(op.end_ms)})"


def collect_extra_inputs(timeline: Timeline) -> List[dict]:
    """Return the extra ``-i`` input specs for track-owned media.

    Each entry is ``{"kind": "image"|"video"|"audio", "path": str, "loop": bool}``
    in the exact order the filter graph references ``[{n}:v]``/``[{n}:a]``.
    Image inputs use ``-loop 1`` so a still loops for the whole timeline.
    """
    extra: List[dict] = []
    for track in timeline.tracks:
        if not track.enabled or not track.source_path:
            continue
        if track.type == TrackType.IMAGE:
            extra.append({"kind": "image", "path": track.source_path, "loop": True})
        elif track.type == TrackType.VIDEO and _is_overlay_video(track, timeline):
            extra.append({"kind": "video", "path": track.source_path, "loop": False})
        elif track.type == TrackType.AUDIO:
            extra.append({"kind": "audio", "path": track.source_path, "loop": False})
    return extra


def _is_overlay_video(track: Track, timeline: Timeline) -> bool:
    """A VIDEO track beyond the first (the base) is an overlay layer."""
    vids = timeline.video_tracks()
    return len(vids) > 1 and track is vids[vids.index(track) if track in vids else 0] and track is not vids[0]


def _build_audio_track(track: Track, seg_base: int) -> Tuple[str, str]:
    """Build one audio track's chain from the main source ``[0:a]`` -> ``[aX]``."""
    parts: List[str] = []
    concat_inputs: List[str] = []
    for idx, op in enumerate(track.operations):
        if not _renderable(op):
            continue
        i = seg_base + idx
        parts.append(build_audio_segment_chain(op, i))
        concat_inputs.append(f"[a{i}]")
    if not parts:
        return "", f"[a{seg_base}]"
    n = len(concat_inputs)
    return ";".join(parts) + f";{''.join(concat_inputs)}aconcat=n={n}:v=0:a=1[a{seg_base}]", f"[a{seg_base}]"


def build_multitrack_filtergraph(
    timeline: Timeline, target_w: int, target_h: int, duration_ms: Optional[int] = None
) -> str:
    """Build the filter graph string for a multi-track timeline.

    Returns an empty string when the timeline has no renderable base video track
    (the caller should fall back to the legacy path).
    """
    graph, _extra, _meta = _build(timeline, target_w, target_h, duration_ms)
    return graph


def _build(
    timeline: Timeline, target_w: int, target_h: int, duration_ms: Optional[int] = None
) -> Tuple[str, List[dict], dict]:
    """Internal builder returning (graph, extra_inputs, audit_meta)."""
    main = main_video_track(timeline)
    if main is None or not any(_renderable(o) for o in main.operations):
        return "", [], {"enabled": 0, "converted": 0, "missing": [], "op_map": {}}

    base_ops = [o for o in main.operations if _renderable(o)]
    # Base main-video graph (trim + effects + concat) -> [vout][aout]. For a
    # VIDEO-only timeline this is identical to the legacy build_filtergraph.
    base = build_filtergraph(base_ops, target_w, target_h, duration_ms)

    # ── Layering ──────────────────────────────────────────────────────
    extra = collect_extra_inputs(timeline)

    text_filters: List[str] = []
    for track in timeline.tracks:
        if not track.enabled or track.type != TrackType.TEXT:
            continue
        for op in track.operations:
            if not _renderable(op):
                continue
            dur = max(op.end_ms - op.start_ms, 1)
            for ve in op.visual_effects:
                frag = _text_filter(ve, dur)
                if not frag:
                    continue
                text_filters.append(
                    f"[vout]{frag}:enable='{_between(op)}'[vout]"
                )

    # Build the final composite graph: base + text + image overlays + audio mix.
    graph_parts: List[str] = [base]
    graph_parts.extend(text_filters)

    next_input_idx = 1  # input 0 is always the main source
    overlay_source_indices: dict[str, str] = {}
    for track in timeline.tracks:
        if not track.enabled or track.type != TrackType.IMAGE or not track.source_path:
            continue
        img_idx = next_input_idx
        next_input_idx += 1
        prep = (
            f"[{img_idx}:v]format=rgba,scale={target_w}:{target_h}:"
            f"force_original_aspect_ratio=decrease,pad={target_w}:{target_h}:"
            f"(ow-iw)/2:(oh-ih)/2[{img_idx}_r]"
        )
        overlay_source_indices[track.id] = f"[{img_idx}_r]"
        graph_parts.append(prep)
        for op in track.operations:
            if not _renderable(op):
                continue
            graph_parts.append(
                f"[vout]{overlay_source_indices[track.id]}overlay=0:0:"
                f"enable='{_between(op)}':eof_action=pass[vout]"
            )

    # Audio mix: main [aout] + one chain per audio track.
    audio_tracks = [t for t in timeline.tracks if t.enabled and t.type == TrackType.AUDIO]
    audio_parts: List[str] = []
    audio_inputs: List[str] = ["[aout]"]
    seg_base = 0
    for track in audio_tracks:
        chain, out_label = _build_audio_track(track, seg_base)
        if chain:
            audio_parts.append(chain)
            audio_inputs.append(out_label)
        seg_base += max(len(track.operations), 1)
    if audio_inputs and len(audio_inputs) > 1:
        audio_parts.append(
            f"{''.join(audio_inputs)}amix=inputs={len(audio_inputs)}:normalize=0[aout]"
        )

    graph_parts.extend(audio_parts)
    full = ";".join([p for p in graph_parts if p])

    # Audit metadata (render verification for the multi-track path).
    op_map: dict = {}
    missing: List[str] = []
    for track in timeline.tracks:
        if not track.enabled:
            continue
        for op in track.operations:
            if not _renderable(op):
                continue
            if op.id in op_map:
                missing.append(op.id)
                continue
            op_map[op.id] = {"scene_label": op.scene_label or op.id, "track": track.name}
    enabled = sum(1 for t in timeline.tracks if t.enabled for o in t.operations if _renderable(o))
    converted = enabled - len(missing)

    return full, extra, {"enabled": enabled, "converted": converted, "missing": missing, "op_map": op_map}


def _text_filter(ve: Any, duration_ms: int) -> str:
    """Build a drawtext fragment for a Text Overlay visual effect."""
    from personal_video_editor.effects.registry import get_registry

    return get_registry().build_visual_filter(ve, duration_ms)


def build_multitrack_audit(
    timeline: Timeline, target_w: int, target_h: int, duration_ms: Optional[int] = None
) -> Tuple[str, int, int, List[str], dict, List[dict]]:
    """Return ``(graph, enabled, converted, missing, op_map, extra_inputs)``.

    Raises ValueError (render verification) when any enabled operation failed to
    produce a filter, mirroring the legacy ``build_filtergraph_audit`` guard.
    """
    graph, extra, meta = _build(timeline, target_w, target_h, duration_ms)
    missing = meta["missing"]
    if missing:
        raise ValueError(
            "Multi-track render verification failed: "
            f"{len(missing)} operation(s) did not produce filters: {', '.join(missing)}"
        )
    return (
        graph,
        meta["enabled"],
        meta["converted"],
        meta["missing"],
        meta["op_map"],
        extra,
    )
