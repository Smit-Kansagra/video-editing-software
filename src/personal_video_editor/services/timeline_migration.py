"""Migration of the legacy flat operation list into a multi-track timeline.

The legacy model is a single track: every :class:`EditOperation` is a segment of
the main source video, with any Text Overlay baked into its visual effects and
any audio effects baked into its audio. Migration splits each op by *effect
ownership* so a track owns its effects and nothing is double-applied:

- **VIDEO track**: one clone per op holding only the non-Text visual effects
  (geometry/color/timing). The source video + its inherent audio render here.
- **TEXT track**: clones of ops that had a Text Overlay, holding only that effect.
- **AUDIO track**: clones of ops with audio effects, holding only those.

Clones in the VIDEO track keep their original ``id`` so a VIDEO-only timeline
renders identically to the legacy path; TEXT/AUDIO clones get suffixed ids so
they are distinct across layers.
"""

from __future__ import annotations

from typing import List, Optional

from personal_video_editor.models.edit_operation import EditOperation
from personal_video_editor.models.timeline import Timeline, Track, TrackType

TEXT_EFFECT_TYPE = "Text Overlay"


def _clone(
    op: EditOperation,
    visual_effects: List,
    audio_effects: List,
    id_suffix: str = "",
) -> EditOperation:
    """Copy an operation with a chosen effect set, preserving its clip fields."""
    return EditOperation(
        id=op.id + id_suffix,
        enabled=op.enabled,
        start_ms=op.start_ms,
        end_ms=op.end_ms,
        scene_label=op.scene_label,
        visual_effects=list(visual_effects),
        audio_effects=list(audio_effects),
        preserve_segment_duration=op.preserve_segment_duration,
        raw_visual_instruction=op.raw_visual_instruction,
        raw_audio_instruction=op.raw_audio_instruction,
        inferred_fields=list(op.inferred_fields),
        status=op.status,
        warning_messages=list(op.warning_messages),
    )


def migrate_operations_to_timeline(
    operations: List[EditOperation], duration_ms: int = 0
) -> Timeline:
    """Build a multi-track Timeline from the legacy flat operation list."""
    timeline = Timeline(duration_ms=duration_ms)

    video_ops: List[EditOperation] = []
    text_ops: List[EditOperation] = []
    audio_ops: List[EditOperation] = []

    for op in operations:
        non_text = [ve for ve in op.visual_effects if ve.effect_type != TEXT_EFFECT_TYPE]
        text = [ve for ve in op.visual_effects if ve.effect_type == TEXT_EFFECT_TYPE]
        # Every op is a main-timeline video segment (non-Text visual effects,
        # audio effects stripped so the AUDIO track owns them).
        video_ops.append(_clone(op, non_text, []))
        if text:
            text_ops.append(_clone(op, text, [], id_suffix=":text"))
        if op.audio_effects:
            audio_ops.append(_clone(op, [], op.audio_effects, id_suffix=":audio"))

    if video_ops:
        timeline.add_track(TrackType.VIDEO, video_ops, name="Main Video", track_id="track_video")
    if text_ops:
        timeline.add_track(TrackType.TEXT, text_ops, name="Text", track_id="track_text")
    if audio_ops:
        timeline.add_track(TrackType.AUDIO, audio_ops, name="Audio", track_id="track_audio")

    return timeline


def timeline_ui_data(timeline: Timeline) -> List[dict]:
    """Return the Track-bar data structure for the timeline UI (STEP 5).

    Each entry is ``{id, type, name, enabled, source_path, operations:[card_dicts]}``.
    This is pure data for rendering track lanes; editing is a later phase.
    """
    from personal_video_editor.parser.edit_plan_parser import to_card_dict

    return [
        {
            "id": track.id,
            "type": track.type.value,
            "name": track.name,
            "enabled": track.enabled,
            "source_path": track.source_path,
            "operations": [to_card_dict(op) for op in track.operations],
        }
        for track in timeline.tracks
    ]


def has_multi_layer(timeline: Timeline) -> bool:
    """True when the timeline has layers beyond the main VIDEO track."""
    return len(timeline.video_tracks()) > 1 or any(
        t.type in (TrackType.TEXT, TrackType.IMAGE) for t in timeline.tracks
    )


def main_video_track(timeline: Timeline) -> Optional[Track]:
    """Return the first VIDEO track (the compositing base)."""
    tracks = timeline.video_tracks()
    return tracks[0] if tracks else None
