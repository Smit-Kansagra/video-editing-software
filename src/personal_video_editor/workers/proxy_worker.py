"""QThread wrapper that generates a playable proxy for an unreadable source."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Signal

from personal_video_editor.ffmpeg.command_builder import (
    build_proxy_command,
    build_remux_command,
)
from personal_video_editor.ffmpeg.runner import FFmpegRunner


class ProxyWorker(QThread):
    """Generate a playable proxy off the UI thread.

    Tries a fast stream-copy remux first (rewrites a clean moov atom). If that
    fails — e.g. the source is truncated — falls back to a full re-encode proxy.
    """

    proxy_ready = Signal(str)
    failed = Signal(str)

    def __init__(self, ffmpeg_path: Path, source: Path, output: Path) -> None:
        super().__init__()
        self._ffmpeg = ffmpeg_path
        self._source = source
        self._output = output
        self._runner: FFmpegRunner | None = None

    def run(self) -> None:
        # 1) Fast stream-copy remux.
        try:
            self._runner = FFmpegRunner(build_remux_command(self._ffmpeg, self._source, self._output))
            self._runner.run()
            if self._output.exists() and self._output.stat().st_size > 0:
                self.proxy_ready.emit(str(self._output))
                return
        except Exception:  # noqa: BLE001
            pass  # fall through to re-encode

        # 2) Full re-encode proxy.
        try:
            self._runner = FFmpegRunner(build_proxy_command(self._ffmpeg, self._source, self._output))
            self._runner.run()
            if self._output.exists() and self._output.stat().st_size > 0:
                self.proxy_ready.emit(str(self._output))
                return
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))
            return

        self.failed.emit("Could not generate a playable proxy from the source.")

    def cancel(self) -> None:
        if self._runner is not None:
            self._runner.cancel()
