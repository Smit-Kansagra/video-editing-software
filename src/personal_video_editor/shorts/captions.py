"""Caption validation and optional local transcription capability checks."""

from __future__ import annotations

import importlib.util
from pathlib import Path


def validate_caption_file(path: Path) -> None:
    if path.suffix.lower() not in {".srt", ".ass"}:
        raise ValueError("Captions must be an SRT or ASS file.")
    if not path.is_file():
        raise FileNotFoundError("Caption file does not exist.")
    if not path.read_text(encoding="utf-8-sig", errors="replace").strip():
        raise ValueError("Caption file is empty.")


def transcription_status() -> tuple[bool, str]:
    installed = importlib.util.find_spec("faster_whisper") is not None
    if installed:
        return True, "Local transcription is available (faster-whisper)."
    return False, "Automatic transcription is optional. Install faster-whisper, or import SRT/ASS captions."
