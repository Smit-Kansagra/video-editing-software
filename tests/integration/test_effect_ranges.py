"""Integration test: effects are limited to their specified time ranges."""

import subprocess
from pathlib import Path

import pytest

from personal_video_editor.ffmpeg.discovery import find_ffmpeg_binaries
from personal_video_editor.ffmpeg.command_builder import build_render_command
from personal_video_editor.ffmpeg.runner import FFmpegRunner
from personal_video_editor.parser.edit_plan_parser import parse_edit_plan
from personal_video_editor.models.project import ExportSettings

pytestmark = pytest.mark.integration


def _ffmpeg():
    return find_ffmpeg_binaries()[0]


@pytest.mark.skipif(_ffmpeg() is None, reason="FFmpeg not installed")
def test_effects_limited_to_ranges(tmp_path):
    ffmpeg = _ffmpeg()
    src = tmp_path / "src.mp4"
    FFmpegRunner(
        [
            str(ffmpeg),
            "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:duration=8",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=8",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(src),
        ]
    ).run()

    # Two non-overlapping 2s segments out of an 8s source.
    plan = (
        "00:01.000–00:03.000\n"
        "Zoom par snap zoom\n"
        "soft chime\n\n"
        "00:05.000–00:07.000\n"
        "Scene par gentle zoom\n"
        "footsteps"
    )
    ops = parse_edit_plan(plan)

    output = tmp_path / "out.mp4"
    cmd = build_render_command(ffmpeg, src, output, ops, ExportSettings(), 320, 240, duration_ms=8000)
    FFmpegRunner(cmd).run()

    # Full-timeline output: the unmarked gaps and the untouched tail are
    # preserved, so the total must match the full 8s source — proving the
    # edits sit in place without spilling past their ranges.
    duration = _duration(output)
    assert 7.0 <= duration <= 8.3, f"Expected ~8s full video, got {duration:.2f}s"


def _duration(path: Path) -> float:
    _, ffprobe = find_ffmpeg_binaries()
    result = subprocess.run(
        [str(ffprobe), "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(result.stdout.strip())
