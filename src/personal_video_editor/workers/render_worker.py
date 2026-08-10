"""QThread wrapper that renders a full video using the FFmpeg runner."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Signal

from personal_video_editor.ffmpeg.command_builder import build_render_command
from personal_video_editor.ffmpeg.runner import FFmpegRunner
from personal_video_editor.models.edit_operation import EditOperation
from personal_video_editor.models.project import ExportSettings


class RenderWorker(QThread):
    """Run the FFmpeg render pipeline off the UI thread."""

    progress = Signal(float)       # 0.0 .. 1.0
    stage = Signal(str)            # human-readable stage label
    log = Signal(str)              # FFmpeg stdout/stderr lines
    finished_ok = Signal(str)      # output path on success
    failed = Signal(str)           # error message on failure

    def __init__(
        self,
        ffmpeg_path: Path,
        source: Path,
        output: Path,
        operations: list[EditOperation],
        export: ExportSettings,
        source_w: int = 1920,
        source_h: int = 1080,
        duration_ms: int | None = None,
        sfx_mappings: dict[str, str] | None = None,
    ) -> None:
        super().__init__()
        self._runner: FFmpegRunner | None = None
        self._build = lambda: build_render_command(
            ffmpeg_path, source, output, operations, export, source_w, source_h,
            duration_ms, sfx_mappings
        )

    def run(self) -> None:
        try:
            self.stage.emit("Building filter graph...")
            args = self._build()
            self.stage.emit("Rendering frames & merging audio...")
            self._runner = FFmpegRunner(args)
            self._runner.run(on_progress=self._on_progress, on_log=self.log.emit)
            self.finished_ok.emit(args[-1])
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))

    def cancel(self) -> None:
        """Cancel the active FFmpeg process if running."""
        if self._runner is not None:
            self._runner.cancel()

    def _on_progress(self, value: float) -> None:
        self.progress.emit(value)
