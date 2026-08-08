"""Cached segment previews (proxy render of a single operation)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Optional

from personal_video_editor.ffmpeg.graph_builder import build_video_segment_chain
from personal_video_editor.models.edit_operation import EditOperation
from personal_video_editor.utils.time_utils import format_seconds


class PreviewManager:
    """Renders and caches per-segment preview clips.

    Cache key is a hash of the source file identity plus the operation's
    serialized content, so edits invalidate the cache automatically.
    """

    def __init__(self, cache_dir: Optional[Path] = None) -> None:
        self._cache_dir = cache_dir or (Path.home() / ".personal_video_editor" / "previews")
        self._cache_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _source_fingerprint(source: Path) -> str:
        try:
            stat = source.stat()
            return f"{source.name}:{stat.st_size}:{stat.st_mtime_ns}"
        except OSError:
            return source.name

    @staticmethod
    def _op_fingerprint(op: EditOperation) -> str:
        payload = op.model_dump_json()
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def cache_key(self, source: Path, op: EditOperation) -> str:
        """Return a stable cache key for a source/operation pair."""
        raw = f"{self._source_fingerprint(source)}::{self._op_fingerprint(op)}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def cached_path(self, source: Path, op: EditOperation) -> Optional[Path]:
        """Return the cached preview path for a source/operation, if present."""
        path = self._cache_dir / f"{self.cache_key(source, op)}.mp4"
        return path if path.exists() else None

    def build_preview_command(
        self, ffmpeg_path: Path, source: Path, op: EditOperation
    ) -> list[str]:
        """Build an ffmpeg command that renders a single segment as a proxy."""
        output = self._cache_dir / f"{self.cache_key(source, op)}.mp4"
        start_s = format_seconds(op.start_ms)
        end_s = format_seconds(op.end_ms)
        # build_video_segment_chain(op, 0, ...) already ends with "[v0]".
        video_chain = build_video_segment_chain(op, 0, 960, 540)

        cmd = [
            str(ffmpeg_path),
            "-y",
            "-progress", "pipe:1",
            "-nostats",
            "-i", str(source),
            "-filter_complex",
            f"[0:a]atrim=start={start_s}:end={end_s},asetpts=PTS-STARTPTS[aout];"
            f"{video_chain.replace('[v0]', '[vout]')}",
            "-map", "[vout]",
            "-map", "[aout]",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "26",
            "-c:a", "aac",
            "-b:a", "128k",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(output),
        ]
        return cmd
