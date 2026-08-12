"""Tests for FFmpeg process progress handling."""

from __future__ import annotations

from unittest.mock import patch

from personal_video_editor.ffmpeg.runner import FFmpegRunner


class _FakePipe:
    def __init__(self, lines: list[str]) -> None:
        self._lines = lines

    def __iter__(self):
        return iter(self._lines)


class _FakeProcess:
    def __init__(self) -> None:
        # Simulate FFmpeg's final progress packet stopping at 70%.
        self.stdout = _FakePipe(["out_time_ms=7000000\n"])
        self.stderr = _FakePipe([])
        self.returncode = 0

    def wait(self, timeout=None) -> int:
        return self.returncode

    def poll(self):
        return self.returncode


class _AlternateProgressProcess(_FakeProcess):
    def __init__(self) -> None:
        self.stdout = _FakePipe([
            "out_time_us=2500000\n",
            "out_time=00:00:05.000000\n",
        ])
        self.stderr = _FakePipe([])
        self.returncode = 0


def test_successful_render_always_completes_progress() -> None:
    progress: list[float] = []
    with patch("personal_video_editor.ffmpeg.runner.subprocess.Popen", return_value=_FakeProcess()):
        FFmpegRunner(["ffmpeg", "-t", "10"]).run(on_progress=progress.append)

    assert progress == [0.7, 1.0]


def test_explicit_duration_and_alternate_ffmpeg_time_keys() -> None:
    progress: list[float] = []
    with patch("personal_video_editor.ffmpeg.runner.subprocess.Popen", return_value=_AlternateProgressProcess()):
        FFmpegRunner(["ffmpeg"], duration_seconds=10).run(on_progress=progress.append)

    assert progress == [0.25, 0.5, 1.0]
