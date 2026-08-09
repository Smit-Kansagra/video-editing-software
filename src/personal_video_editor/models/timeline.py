"""Multi-track timeline data model.

Upgrades the single flat ``operations`` list into a set of typed tracks
(VIDEO / AUDIO / TEXT / IMAGE) that are composited into one output. The
existing ``EditOperation`` model is reused verbatim as a track's clip, so the
effect/keyframe systems are untouched. Track order in the list is compositing
order (video first, overlay/text/image layers next, audio last).
"""

from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field

from personal_video_editor.models.edit_operation import EditOperation


class TrackType(str, Enum):
    VIDEO = "VIDEO"
    AUDIO = "AUDIO"
    TEXT = "TEXT"
    IMAGE = "IMAGE"


class Track(BaseModel):
    """A single timeline layer of a given type, holding its own clips.

    ``source_path`` lets VIDEO/IMAGE/AUDIO tracks own a separate media file; a
    ``None`` source (TEXT tracks, or the main VIDEO track) means the layer is
    composited from the shared main source.
    """

    id: str
    type: TrackType
    name: str = ""
    enabled: bool = True
    source_path: Optional[str] = None
    operations: List[EditOperation] = Field(default_factory=list)


class Timeline(BaseModel):
    """Ordered set of tracks plus the overall timeline duration."""

    tracks: List[Track] = Field(default_factory=list)
    duration_ms: int = 0

    # ── Track access ──────────────────────────────────────────────────
    def video_tracks(self) -> List[Track]:
        return [t for t in self.tracks if t.type == TrackType.VIDEO]

    def enabled_tracks(self) -> List[Track]:
        return [t for t in self.tracks if t.enabled]

    def track(self, track_id: str) -> Optional[Track]:
        return next((t for t in self.tracks if t.id == track_id), None)

    def add_track(
        self,
        type: TrackType,
        operations: Optional[List[EditOperation]] = None,
        *,
        name: str = "",
        source_path: Optional[str] = None,
        enabled: bool = True,
        track_id: Optional[str] = None,
    ) -> Track:
        """Append a track and return it (convenience builder)."""
        track = Track(
            id=track_id or f"track_{len(self.tracks)}",
            type=type,
            name=name or type.value,
            enabled=enabled,
            source_path=source_path,
            operations=list(operations or []),
        )
        self.tracks.append(track)
        return track

    # ── Operation resolution (STEP 4 preview feed) ────────────────────
    @staticmethod
    def _op_active(op: EditOperation, ms: int) -> bool:
        return (
            op.enabled
            and op.start_ms is not None
            and op.end_ms is not None
            and op.start_ms <= ms < op.end_ms
        )

    def active_operations(self, ms: int) -> List[EditOperation]:
        """Ops active at ``ms`` across enabled tracks, in track order."""
        out: List[EditOperation] = []
        for track in self.enabled_tracks():
            for op in track.operations:
                if self._op_active(op, ms):
                    out.append(op)
        return out

    def all_operations(self) -> List[EditOperation]:
        """All operations across enabled tracks, in track order."""
        out: List[EditOperation] = []
        for track in self.enabled_tracks():
            out.extend(track.operations)
        return out
