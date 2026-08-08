"""Export presets, validation, and output path helpers."""

from __future__ import annotations

from pathlib import Path

from personal_video_editor.models.project import ExportSettings


class ExportPresets:
    """Available export presets and their resolution constraints."""

    PRESETS = {
        "Source": None,  # use source resolution
        "1080p": (1920, 1080),
        "720p": (1280, 720),
        "4K": (3840, 2160),
    }


def default_output_path(source: Path, suffix: str = "_edited.mp4") -> Path:
    """Derive a default output path next to the source file."""
    return source.with_name(source.stem + suffix)


def validate_export(export: ExportSettings, output: Path | None = None) -> list[str]:
    """Validate export settings, returning a list of problems (empty = ok)."""
    problems: list[str] = []
    if export.resolution not in ExportPresets.PRESETS:
        problems.append(f"Unknown resolution preset: {export.resolution}")
    if not (0 <= export.crf <= 51):
        problems.append("CRF must be between 0 and 51")
    if output is not None:
        parent = output.parent
        if parent and not parent.exists():
            problems.append(f"Output directory does not exist: {parent}")
    return problems


def is_writable_output(path: Path) -> bool:
    """Best-effort check that the output path is writable."""
    try:
        if not path.parent.exists():
            return False
        probe = path.parent / f".write_test_{path.stem}"
        probe.touch(exist_ok=True)
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False
