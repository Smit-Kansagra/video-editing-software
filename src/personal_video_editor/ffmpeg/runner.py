"""Run an FFmpeg process, parse progress, and support cancellation.

Uses subprocess.Popen with an argument list (never shell=True). Progress is
parsed from `-progress pipe:1 -nostats` output. Cancellation follows the
terminate() -> timeout -> kill() escalation to match the spec's QProcess
semantics while remaining safe to run inside a worker thread.
"""

from __future__ import annotations

import subprocess
import threading
from pathlib import Path
from typing import Callable, Optional

ProgressCallback = Callable[[float], None]  # receives progress 0.0..1.0


class FFmpegRunError(Exception):
    """Raised when FFmpeg exits with a non-zero status."""


class FFmpegRunner:
    def __init__(self, args: list[str], duration_seconds: float | None = None) -> None:
        self._args = args
        self._duration_seconds = max(0.0, duration_seconds or 0.0)
        self._process: Optional[subprocess.Popen] = None
        self._cancelled = threading.Event()
        self._lock = threading.Lock()

    def run(
        self,
        on_progress: ProgressCallback | None = None,
        on_log: Callable[[str], None] | None = None,
    ) -> None:
        """Run FFmpeg to completion, invoking callbacks on the caller's thread."""
        with self._lock:
            if self._cancelled.is_set():
                return
            self._process = subprocess.Popen(
                self._args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )

        assert self._process is not None
        duration = self._duration_seconds or self._parse_duration(self._args)

        reader = threading.Thread(target=self._read_stdout, args=(on_progress, duration, on_log), daemon=True)
        stderr_thread = threading.Thread(target=self._read_stderr, args=(on_log,), daemon=True)
        reader.start()
        stderr_thread.start()

        self._process.wait()
        reader.join()
        stderr_thread.join()

        if self._process.returncode != 0:
            raise FFmpegRunError(f"FFmpeg exited with code {self._process.returncode}")

        # FFmpeg's last `out_time_ms` update is not guaranteed to be equal to
        # the requested output duration.  In particular, muxing/finalizing an
        # MP4 may happen after the final progress packet.  Always finish the
        # UI progress sequence when the process has exited successfully rather
        # than leaving it at the last reported value (commonly ~70%).
        if on_progress:
            on_progress(1.0)

    def cancel(self) -> None:
        """Cancel the running FFmpeg process (terminate -> timeout -> kill)."""
        self._cancelled.set()
        proc = self._process
        if proc is None or proc.poll() is not None:
            return
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass

    # ── Internals ───────────────────────────────────────────────────────

    @staticmethod
    def _parse_duration(args: list[str]) -> float:
        """Best-effort source duration from -t / known range of args (seconds)."""
        if "-t" in args:
            idx = args.index("-t")
            if idx + 1 < len(args):
                try:
                    return float(args[idx + 1])
                except ValueError:
                    pass
        return 0.0

    def _read_stdout(self, on_progress, duration: float, on_log) -> None:
        assert self._process is not None
        if self._process.stdout is None:
            return
        for raw in self._process.stdout:
            line = raw.strip()
            if not line:
                continue
            if line.startswith(("out_time_us=", "out_time_ms=")):
                try:
                    out_ms = int(line.split("=", 1)[1])
                    out_s = out_ms / 1_000_000.0
                    if duration > 0 and on_progress:
                        on_progress(min(max(out_s / duration, 0.0), 1.0))
                except ValueError:
                    pass
            elif line.startswith("out_time="):
                try:
                    hours, minutes, seconds = line.split("=", 1)[1].split(":")
                    out_s = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
                    if duration > 0 and on_progress:
                        on_progress(min(max(out_s / duration, 0.0), 1.0))
                except ValueError:
                    pass
            elif on_log:
                on_log(line)

    def _read_stderr(self, on_log) -> None:
        assert self._process is not None
        if self._process.stderr is None:
            return
        for raw in self._process.stderr:
            line = raw.strip()
            if line and on_log:
                on_log(line)
