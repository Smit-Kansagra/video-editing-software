"""Real-time effect preview playback engine.

When effects are active, the raw source isn't enough — the user wants to see the
effect-processed frames during playback too. This engine runs on a worker thread:
the UI feeds it the latest playback position (from QMediaPlayer, which keeps
audio + the clock), and it decodes the source frame at that position, applies the
active effects, and emits the processed frame back to the UI.

Frame skipping is inherent: it only ever processes the *latest* requested
position, so when decode is slower than the player clock it drops stale frames
rather than queueing them. A small LRU cache (last 30 frames) smooths seeks.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import QMutex, QThread, Signal
from PySide6.QtGui import QImage

from personal_video_editor.effects.preview_effects import PREVIEW_EFFECTS
from personal_video_editor.models.edit_operation import EditOperation
from personal_video_editor.services.effect_processor import EffectProcessor
from personal_video_editor.services.preview_frame_provider import PreviewFrameProvider


def pil_to_qimage(pil_image) -> QImage:
    """Convert a PIL RGB image to a QImage (RGB888)."""
    data = np.asarray(pil_image, dtype=np.uint8)  # H x W x 3
    h, w, _ = data.shape
    return QImage(data.data, w, h, data.strides[0], QImage.Format.Format_RGB888).copy()


class PreviewPlaybackEngine(QThread):
    """Decodes + processes frames for the player position, off the UI thread."""

    frame_ready = Signal(int, object)  # (timestamp_ms, QImage)
    CACHE_CAP = 30

    def __init__(
        self,
        ffmpeg_path: Path,
        source: Path,
        operations: list[EditOperation],
        target_w: int = 960,
        target_h: int = 540,
    ) -> None:
        super().__init__()
        self._provider = PreviewFrameProvider(ffmpeg_path, max_w=target_w)
        self._processor = EffectProcessor(target_w, target_h)
        self._source = source
        self.operations: list[EditOperation] = operations
        self._ffmpeg_path = ffmpeg_path

        self._mutex = QMutex()
        self._pending_pos = -1
        self._active = False
        self._stop = False

        self._cache: dict[int, QImage] = {}
        self._cache_keys: list[int] = []

        self._fps_frames = 0
        self._fps_elapsed_ms = 0
        self.measured_fps: float = 0.0

        self._decode_total_ms = 0.0
        self._effect_total_ms = 0.0
        self._frames_measured = 0
        self.avg_decode_ms: float = 0.0
        self.avg_effect_ms: float = 0.0
        self.avg_total_ms: float = 0.0
        self.decoded_fps: float = 0.0

    # ── Mode decision ────────────────────────────────────────────────
    def has_effects(self) -> bool:
        """True when any enabled operation has a software-implemented effect."""
        return any(
            op.enabled
            and any(ve.effect_type in PREVIEW_EFFECTS for ve in op.visual_effects)
            for op in self.operations
        )

    def has_effects_at(self, pos_ms: int) -> bool:
        """Return whether a processed preview is needed at this position."""
        active, _ = self._processor.active_effects_at(pos_ms, self.operations)
        return bool(active)

    # ── Controls (thread-safe) ───────────────────────────────────────
    def request_frame(self, pos_ms: int) -> None:
        """Feed the latest player position; the worker drops stale positions."""
        self._mutex.lock()
        self._pending_pos = int(pos_ms)
        self._mutex.unlock()

    def resume(self) -> None:
        self._mutex.lock()
        self._active = True
        self._mutex.unlock()

    def pause(self) -> None:
        self._mutex.lock()
        was_active = self._active
        self._active = False
        self._pending_pos = -1
        self._mutex.unlock()
        if was_active:
            self._print_performance()

    def _print_performance(self) -> None:
        """Print the PREVIEW PERFORMANCE audit (STEP 6)."""
        if self._frames_measured:
            self.avg_decode_ms = self._decode_total_ms / self._frames_measured
            self.avg_effect_ms = self._effect_total_ms / self._frames_measured
            self.avg_total_ms = self.avg_decode_ms + self.avg_effect_ms
        print("PREVIEW PERFORMANCE")
        print(f"Decoder FPS: {self.decoded_fps:.1f}")
        print(f"Effect Processing: {self.avg_effect_ms:.2f} ms")
        print(f"Total Frame Time: {self.avg_total_ms:.2f} ms")

    def stop(self) -> None:
        self.pause()
        self._cache.clear()
        self._cache_keys.clear()

    def set_source(self, source: Path) -> None:
        """Point the engine at a (new) source video; clears the frame cache."""
        self._source = source
        self._cache.clear()
        self._cache_keys.clear()

    def uses_source(self, source: Path) -> bool:
        """Return whether the engine is already decoding this source."""
        return self._source == source

    def shutdown(self) -> None:
        self._stop = True

    # ── Worker loop ──────────────────────────────────────────────────
    def run(self) -> None:
        self._fps_frames = 0
        self._fps_elapsed_ms = 0
        import time as _time
        start = _time.perf_counter()
        while not self._stop:
            self._mutex.lock()
            pos = self._pending_pos
            self._pending_pos = -1
            self._mutex.unlock()

            # A pending position can also be a one-shot paused seek.  Process
            # it even when continuous playback is inactive so decoding never
            # has to fall back to the GUI thread.
            if pos < 0:
                self.msleep(8)
                continue

            frame = self._process_at(pos)
            if frame is not None:
                self.frame_ready.emit(pos, frame)
                self._fps_frames += 1
                elapsed = (_time.perf_counter() - start) * 1000.0
                if elapsed > 0:
                    self.measured_fps = self._fps_frames / (elapsed / 1000.0)
            self.msleep(2)  # pace by wall clock; decode-bound anyway

    # ── Per-frame render ─────────────────────────────────────────────
    def _process_at(self, pos_ms: int) -> QImage | None:
        cached = self._cache.get(pos_ms)
        if cached is not None:
            self._touch(pos_ms)
            return cached

        import time as _time
        try:
            ops_active, _ = self._processor.active_effects_at(pos_ms, self.operations)
            if ops_active:
                primary = ops_active[0].op
                src_t = self._processor.source_timestamp_ms(pos_ms, primary)
            else:
                src_t = float(pos_ms)
            t0 = _time.perf_counter()
            pil = self._provider.decode_frame(self._source, src_t)
            decode_ms = (_time.perf_counter() - t0) * 1000.0
            t0 = _time.perf_counter()
            processed = self._processor.process_frame(pil, pos_ms, self.operations)
            effect_ms = (_time.perf_counter() - t0) * 1000.0
        except Exception:  # noqa: BLE001 - a bad frame must not kill playback
            return None

        image = pil_to_qimage(processed)
        self._store(pos_ms, image)

        # Accumulate decode/effect timing for the PREVIEW PERFORMANCE report.
        self._decode_total_ms += decode_ms
        self._effect_total_ms += effect_ms
        self._frames_measured += 1
        if decode_ms + effect_ms > 0:
            self.decoded_fps = 1000.0 / (decode_ms + effect_ms)
        return image

    # ── LRU cache (last 30 frames) ───────────────────────────────────
    def _store(self, pos_ms: int, image: QImage) -> None:
        if len(self._cache_keys) >= self.CACHE_CAP:
            old = self._cache_keys.pop(0)
            self._cache.pop(old, None)
        if pos_ms not in self._cache:
            self._cache_keys.append(pos_ms)
        self._cache[pos_ms] = image

    def _touch(self, pos_ms: int) -> None:
        if pos_ms in self._cache_keys:
            self._cache_keys.remove(pos_ms)
            self._cache_keys.append(pos_ms)

    # ── Frame skipping (pure, testable) ──────────────────────────────
    @staticmethod
    def should_skip(last_decoded_ms: float, now_ms: float, min_interval_ms: float) -> bool:
        """True when it is too soon to decode another frame (behind the clock)."""
        return (now_ms - last_decoded_ms) < min_interval_ms
