"""Validation and rendering facade for Shorts exports."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from personal_video_editor.ffmpeg.runner import FFmpegRunner
from personal_video_editor.shorts.captions import validate_caption_file
from personal_video_editor.shorts.config import ShortsRenderConfig
from personal_video_editor.shorts.filters import build_shorts_command

logger = logging.getLogger(__name__)


class ShortsValidationError(ValueError):
    pass


class ShortsRenderer:
    def __init__(self, ffmpeg_path: Path) -> None:
        self.ffmpeg_path = ffmpeg_path
        self.runner: FFmpegRunner | None = None

    def validate(self, config: ShortsRenderConfig) -> list[str]:
        warnings: list[str] = []
        if not self.ffmpeg_path.is_file():
            raise ShortsValidationError("FFmpeg was not found.")
        if not config.input_path or not Path(config.input_path).is_file():
            raise ShortsValidationError("The selected input video does not exist.")
        if config.duration <= 0:
            raise ShortsValidationError("Trim start must be before trim end.")
        output = Path(config.output_path) if config.output_path else config.suggested_output_path()
        if output is None:
            raise ShortsValidationError("Choose an output file.")
        if output.resolve() == Path(config.input_path).resolve():
            raise ShortsValidationError("The output file must be different from the source video.")
        if not output.parent.is_dir():
            raise ShortsValidationError("The output folder does not exist.")
        if not os.access(output.parent, os.W_OK):
            raise ShortsValidationError("The output folder is not writable.")
        if config.captions.file_path:
            try:
                validate_caption_file(Path(config.captions.file_path))
            except (ValueError, OSError) as exc:
                raise ShortsValidationError(f"Caption file is invalid: {exc}") from exc
        optional = [config.voiceover_path, config.music_path]
        optional.extend(overlay.path for overlay in config.overlays if overlay.enabled)
        optional.extend(event.path for event in config.sfx_events if event.enabled)
        for raw in optional:
            if raw and not Path(raw).is_file():
                warnings.append(f"Optional asset was skipped because it is missing: {Path(raw).name}")
        return warnings

    def command(self, config: ShortsRenderConfig) -> list[str]:
        return build_shorts_command(self.ffmpeg_path, config)

    def render(self, config: ShortsRenderConfig, on_progress=None, on_log=None) -> Path:
        warnings = self.validate(config)
        for warning in warnings:
            logger.warning(warning)
            if on_log:
                on_log(warning)
        args = self.command(config)
        logger.info("Shorts render started: %s", config.output_path)
        logger.debug("FFmpeg Shorts command generated with %d arguments", len(args))
        # Pass the edited duration explicitly. Commands can contain multiple
        # input-level ``-t`` options, so deriving it from the argument list can
        # leave UI progress at zero on some Shorts configurations.
        self.runner = FFmpegRunner(args, duration_seconds=config.duration)
        self.runner.run(on_progress=on_progress, on_log=on_log)
        output = Path(args[-1])
        logger.info("Shorts render completed: %s", output)
        return output

    def cancel(self) -> None:
        if self.runner is not None:
            self.runner.cancel()
