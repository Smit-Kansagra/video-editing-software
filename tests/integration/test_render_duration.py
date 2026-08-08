"""Integration test: duration preservation doesn't shift timestamps.

Skips gracefully when FFmpeg is not installed on the machine.
"""

import subprocess
from pathlib import Path

import pytest

from personal_video_editor.ffmpeg.discovery import find_ffmpeg_binaries
from personal_video_editor.ffmpeg.runner import FFmpegRunner
from personal_video_editor.parser.edit_plan_parser import parse_edit_plan
from personal_video_editor.services.preview_manager import PreviewManager
from personal_video_editor.utils.time_utils import parse_time_to_ms

pytestmark = pytest.mark.integration


def _ffmpeg():
    ffmpeg, _ = find_ffmpeg_binaries()
    return ffmpeg


def _make_source(tmp_path: Path, seconds: int = 8) -> Path:
    src = tmp_path / "source.mp4"
    FFmpegRunner(
        [
            str(_ffmpeg()),
            "-y", "-f", "lavfi",
            "-i", f"testsrc=size=320x240:rate=30:duration={seconds}",
            "-f", "lavfi",
            "-i", "sine=frequency=440:duration={}".format(seconds),
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(src),
        ]
    ).run()
    return src


@pytest.mark.skipif(_ffmpeg() is None, reason="FFmpeg not installed")
def test_preserve_duration(tmp_path):
    src = _make_source(tmp_path, seconds=8)
    plan = (
        "00:02.000–00:06.000\n"
        "Scene par 0.5x slow-motion, duration preserve karo\n"
        "soft chime"
    )
    ops = parse_edit_plan(plan)

    output = tmp_path / "out.mp4"
    # Reuse the preview command path for a single op render via FFmpegRunner.
    manager = PreviewManager(cache_dir=tmp_path / "previews")
    cmd = manager.build_preview_command(_ffmpeg(), src, ops[0])
    # Point output at our explicit path.
    cmd[-1] = str(output)
    FFmpegRunner(cmd).run()

    probe = _ffprobe_duration(output)
    assert 3.8 <= probe <= 4.4, f"Expected ~4s preserved segment, got {probe:.2f}s"


def _ffprobe_duration(path: Path) -> float:
    _, ffprobe = find_ffmpeg_binaries()
    result = subprocess.run(
        [str(ffprobe), "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(result.stdout.strip())
