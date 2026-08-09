"""Decode a source video frame at a timestamp as a PIL image.

Backed by a persistent in-memory :class:`VideoDecoder` (PyAV) instead of a
per-frame ffmpeg subprocess, plus a :class:`FrameBuffer` for fast replay while
scrubbing. The public API is unchanged from the previous subprocess-based
implementation so callers (PreviewPlaybackEngine, MainWindow) are untouched.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from personal_video_editor.services.video_decoder import DecoderError, FrameBuffer, VideoDecoder


class PreviewFrameProvider:
    """Decodes source frames by timestamp, caching the most recent ones."""

    def __init__(
        self, ffmpeg_path: Path, max_w: int = 960, cache_size: int = 60
    ) -> None:
        # ffmpeg_path is kept for signature compatibility; the high-performance
        # decoder uses PyAV directly and no longer shells out to ffmpeg.
        self._ffmpeg_path = ffmpeg_path
        self._max_w = max_w
        self._decoder = VideoDecoder()
        self._buffer = FrameBuffer(max_frames=cache_size)

    def decode_frame(self, source: Path, t_ms: float) -> Image.Image:
        """Return the source frame at ``t_ms`` as an RGB PIL image."""
        source = Path(source)
        cached = self._buffer.get_nearest(t_ms, max_delta_ms=40)
        if cached is not None:
            return cached
        self._decoder.open_if_needed(source)
        frame = self._decoder.get_frame(t_ms)
        frame = self._fit_width(frame, self._max_w)
        self._buffer.put(t_ms, frame)
        return frame

    @staticmethod
    def _fit_width(frame: Image.Image, max_w: int) -> Image.Image:
        if max_w and frame.width > max_w:
            h = max(int(frame.height * max_w / frame.width), 1)
            frame = frame.resize((max_w, h), Image.LANCZOS)
        return frame

    def close(self) -> None:
        self._decoder.close()
        self._buffer.clear()
