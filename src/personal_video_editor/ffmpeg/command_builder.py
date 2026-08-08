"""Build full FFmpeg argument lists (no shell=True)."""

from __future__ import annotations

from pathlib import Path

from personal_video_editor.ffmpeg.graph_builder import build_filtergraph
from personal_video_editor.models.edit_operation import EditOperation
from personal_video_editor.models.project import ExportSettings


def resolve_resolution(export: ExportSettings, source_w: int, source_h: int) -> tuple[int, int]:
    """Return (width, height) for the chosen export preset."""
    if export.resolution == "1080p":
        return 1920, 1080
    if export.resolution == "720p":
        return 1280, 720
    if export.resolution == "4K":
        return 3840, 2160
    # Source
    if source_w and source_h:
        return int(source_w), int(source_h)
    return 1920, 1080


def build_render_command(
    ffmpeg_path: Path,
    source: Path,
    output: Path,
    operations: list[EditOperation],
    export: ExportSettings,
    source_w: int = 1920,
    source_h: int = 1080,
    duration_ms: int | None = None,
) -> list[str]:
    """Build the ffmpeg argument list to render the edited video."""
    target_w, target_h = resolve_resolution(export, source_w, source_h)
    filtergraph = build_filtergraph(operations, target_w, target_h, duration_ms)

    cmd = [
        str(ffmpeg_path),
        "-y",
        "-progress", "pipe:1",
        "-nostats",
        "-i", str(source),
    ]

    if filtergraph:
        cmd += ["-filter_complex", filtergraph]
        if duration_ms is not None:
            # Cap the overall output at the source duration so stray trailing
            # frames from tpad/zoompan don't extend the video.
            cmd += ["-t", f"{duration_ms / 1000.0:.3f}"]

    codec = "libx264" if not export.hardware_acceleration else "h264_nvenc"
    cmd += [
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", codec,
        "-preset", "medium",
        "-crf", str(export.crf),
        "-c:a", "aac",
        "-b:a", export.audio_bitrate,
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(output),
    ]
    return cmd


def build_proxy_command(
    ffmpeg_path: Path, source: Path, output: Path, max_w: int = 960
) -> list[str]:
    """Build a lightweight H.264 proxy command (for playback of unsupported codecs)."""
    return [
        str(ffmpeg_path),
        "-y",
        "-progress", "pipe:1",
        "-nostats",
        "-i", str(source),
        "-vf", f"scale='min({max_w},iw)':-2",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "28",
        "-c:a", "aac",
        "-b:a", "128k",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(output),
    ]


def build_remux_command(ffmpeg_path: Path, source: Path, output: Path) -> list[str]:
    """Build a fast stream-copy remux that rewrites a clean moov atom.

    The input is not re-encoded, so this is quick. Useful when the source
    MP4 is not streamable/playable (e.g. a YouTube download whose moov atom
    is missing or not faststarted).
    """
    return [
        str(ffmpeg_path),
        "-y",
        "-progress", "pipe:1",
        "-nostats",
        "-i", str(source),
        "-map", "0:v:0",
        "-map", "0:a:0?",
        "-c", "copy",
        "-movflags", "+faststart",
        str(output),
    ]
