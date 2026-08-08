"""QThread wrapper that renders a quick per-segment preview."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Signal

from personal_video_editor.ffmpeg.runner import FFmpegRunner
from personal_video_editor.models.edit_operation import EditOperation
from personal_video_editor.services.preview_manager import PreviewManager


class PreviewWorker(QThread):
    """Render a segment preview off the UI thread."""

    preview_ready = Signal(str)   # path to rendered preview
    failed = Signal(str)

    def __init__(
        self, ffmpeg_path: Path, source: Path, op: EditOperation, manager: PreviewManager
    ) -> None:
        super().__init__()
        self._ffmpeg = ffmpeg_path
        self._source = source
        self._op = op
        self._manager = manager
        self._runner: FFmpegRunner | None = None

    def run(self) -> None:
        cached = self._manager.cached_path(self._source, self._op)
        if cached is not None:
            self.preview_ready.emit(str(cached))
            return
        try:
            cmd = self._manager.build_preview_command(self._ffmpeg, self._source, self._op)
            self._runner = FFmpegRunner(cmd)
            self._runner.run()
            ready = self._manager.cached_path(self._source, self._op)
            if ready is not None:
                self.preview_ready.emit(str(ready))
            else:
                self.failed.emit("Preview render produced no output file.")
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))

    def cancel(self) -> None:
        if self._runner is not None:
            self._runner.cancel()
