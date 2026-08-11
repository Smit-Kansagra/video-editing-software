"""Background worker for a complete Shorts render."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Signal

from personal_video_editor.shorts.config import ShortsRenderConfig
from personal_video_editor.shorts.renderer import ShortsRenderer


class ShortsRenderWorker(QThread):
    progress = Signal(float)
    stage = Signal(str)
    log = Signal(str)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, ffmpeg_path: Path, config: ShortsRenderConfig) -> None:
        super().__init__()
        self._renderer = ShortsRenderer(ffmpeg_path)
        self._config = config.model_copy(deep=True)
        self._cancelled = False

    def run(self) -> None:
        try:
            self.stage.emit("Validating Shorts project...")
            self._renderer.validate(self._config)
            self.stage.emit("Rendering vertical video, overlays and audio...")
            output = self._renderer.render(self._config, self.progress.emit, self.log.emit)
            self.finished_ok.emit(str(output))
        except Exception as exc:  # noqa: BLE001
            if self._cancelled:
                self.stage.emit("Render cancelled")
            else:
                self.failed.emit(str(exc))

    def cancel(self) -> None:
        self._cancelled = True
        self._renderer.cancel()
