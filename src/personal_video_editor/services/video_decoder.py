"""Persistent, in-memory video decoder for high-performance preview.

Replaces the per-frame ffmpeg subprocess with a long-lived PyAV container that
is opened once and decodes/seeked in memory. Small forward timeline moves decode
sequentially; large or backward jumps issue a keyframe seek then decode forward.
A :class:`FrameBuffer` caches the most recent frames for instant replay while
scrubbing.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PIL import Image

try:  # PyAV is the only new runtime dependency for the high-performance decoder.
    import av
    _HAS_AV = True
except Exception:  # noqa: BLE001 - degrade to None; provider reports at call time.
    av = None
    _HAS_AV = False


class DecoderError(RuntimeError):
    """Raised when a frame cannot be decoded."""


class VideoDecoder:
    """Open a video once and decode frames on demand with minimal seeking."""

    # Forward-window in frames: moves within this many frames decode forward
    # instead of seeking (avoids re-seeking to a keyframe on small nudge).
    FORWARD_WINDOW_FRAMES = 30

    def __init__(self) -> None:
        self._container = None
        self._vstream = None
        self._path: Path | None = None
        self._time_base = None
        self._fps = 1.0
        self._gen = None
        self._current_pts: float | None = None
        self._open_count = 0

    # ── Open once ────────────────────────────────────────────────────
    def open_if_needed(self, path: Path) -> None:
        """Open the container for ``path`` unless it is already open for it."""
        if not _HAS_AV:
            raise DecoderError("PyAV is required for the high-performance decoder")
        path = Path(path)
        if self._container is not None and self._path == path:
            return
        self.close()
        try:
            self._container = av.open(str(path))
        except Exception as exc:  # noqa: BLE001
            raise DecoderError(f"Could not open video: {exc}") from exc
        vs = next((s for s in self._container.streams if s.type == "video"), None)
        if vs is None:
            self.close()
            raise DecoderError("No video stream found")
        self._vstream = vs
        self._time_base = vs.time_base
        try:
            self._fps = float(vs.average_rate) or (1.0 / vs.time_base)
        except Exception:  # noqa: BLE001
            self._fps = 1.0 / vs.time_base
        self._path = path
        self._current_pts = None
        self._open_count += 1

    def _to_pts(self, timestamp_ms: float) -> int:
        return int(timestamp_ms / 1000.0 / self._time_base)

    def _recreate_gen(self) -> None:
        self._gen = self._container.decode(self._vstream)

    # ── Frame access ─────────────────────────────────────────────────
    def get_frame(self, timestamp_ms: float) -> Image.Image:
        """Return the decoded frame at/after ``timestamp_ms`` as an RGB PIL image."""
        if self._container is None:
            raise DecoderError("Decoder is not open")
        target_pts = self._to_pts(timestamp_ms)
        window_pts = int(self.FORWARD_WINDOW_FRAMES / self._fps / self._time_base)

        # Seek when: no position yet, a backward jump, or a large forward jump.
        if (
            self._current_pts is None
            or target_pts < self._current_pts
            or (target_pts - self._current_pts) > window_pts
        ):
            self._container.seek(
                max(target_pts - int(self._fps / self._time_base), 0),
                stream=self._vstream,
                backward=True,
            )
            self._recreate_gen()
            self._current_pts = None

        last: Optional[Image.Image] = None
        for frame in self._gen:
            if frame.pts is None:
                continue
            self._current_pts = frame.pts
            try:
                last = frame.to_image().convert("RGB")
            except Exception:  # noqa: BLE001
                continue
            if frame.pts >= target_pts:
                return last
        if last is not None:
            return last
        raise DecoderError(f"No frame available at {timestamp_ms:.0f} ms")

    # ── Teardown ─────────────────────────────────────────────────────
    def close(self) -> None:
        if self._container is not None:
            try:
                self._container.close()
            except Exception:  # noqa: BLE001
                pass
        self._container = None
        self._vstream = None
        self._path = None
        self._gen = None
        self._current_pts = None


class FrameBuffer:
    """LRU cache of decoded frames, max 60, with nearest-timestamp lookup."""

    def __init__(self, max_frames: int = 60) -> None:
        self._max = max_frames
        self._cache: dict[int, Image.Image] = {}
        self._lru: list[int] = []

    def put(self, timestamp_ms: float, image: Image.Image) -> None:
        key = int(timestamp_ms)
        if len(self._lru) >= self._max:
            old = self._lru.pop(0)
            self._cache.pop(old, None)
        if key not in self._cache:
            self._lru.append(key)
        self._cache[key] = image

    def get_nearest(
        self, timestamp_ms: float, max_delta_ms: Optional[float] = None
    ) -> Image.Image | None:
        """Return the cached frame nearest ``timestamp_ms`` (or None)."""
        if not self._cache:
            return None
        key = int(timestamp_ms)
        if key in self._cache:
            self._touch(key)
            return self._cache[key]
        nearest = min(self._cache.keys(), key=lambda k: abs(k - key))
        if max_delta_ms is not None and abs(nearest - key) > max_delta_ms:
            return None
        self._touch(nearest)
        return self._cache[nearest]

    def _touch(self, key: int) -> None:
        if key in self._lru:
            self._lru.remove(key)
            self._lru.append(key)

    def __len__(self) -> int:
        return len(self._cache)

    def clear(self) -> None:
        self._cache.clear()
        self._lru.clear()
