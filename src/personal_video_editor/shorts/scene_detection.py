"""Optional FFmpeg scene-boundary detection for future-aware smart scheduling."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path


def detect_scenes(ffmpeg_path: Path, source: Path, threshold: float = 0.35) -> list[float]:
    """Return scene-change timestamps; failure degrades to an empty list."""
    args = [
        str(ffmpeg_path), "-hide_banner", "-i", str(source),
        "-vf", f"select='gt(scene,{threshold})',showinfo", "-an", "-f", "null", "-",
    ]
    try:
        result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [float(value) for value in re.findall(r"pts_time:([0-9.]+)", result.stderr)]
