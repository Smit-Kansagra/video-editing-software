"""Build full FFmpeg argument lists (no shell=True)."""

from __future__ import annotations

from pathlib import Path

from personal_video_editor.ffmpeg.graph_builder import (
    build_filtergraph_audit,
    timeline_effect_pipeline,
    timeline_segments,
)
from personal_video_editor.ffmpeg.multitrack_graph_builder import (
    build_multitrack_audit,
    collect_extra_inputs,
)
from personal_video_editor.models.edit_operation import EditOperation
from personal_video_editor.models.project import ExportSettings
from personal_video_editor.models.timeline import Timeline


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
    sfx_mappings: dict[str, str] | None = None,
) -> list[str]:
    """Build the ffmpeg argument list to render the edited video.

    When ``sfx_mappings`` is supplied, every enabled audio effect is resolved
    to its mapped local file, delayed to the operation start, trimmed to the
    operation range, and mixed over the video's original audio.  ``None``
    preserves the legacy graph-only behaviour for API compatibility.
    """
    target_w, target_h = resolve_resolution(export, source_w, source_h)
    filtergraph, enabled_c, converted_c, missing_ids, op_map = build_filtergraph_audit(
        operations, target_w, target_h, duration_ms
    )

    # Render verification: every enabled operation must reach FFmpeg. Stop and
    # surface an error if any enabled operation failed to produce filters.
    print("RENDER VERIFICATION")
    print(f"Total operations: {len(operations)}")
    print(f"Enabled: {enabled_c}")
    print(f"Converted to filters: {converted_c}")
    print(f"Missing: {len(missing_ids)}")
    print("Operations sent to renderer:")
    for op in operations:
        info = op_map.get(op.id)
        if not op.enabled:
            print(f"- {op.scene_label or op.id}: (disabled, skipped)")
        elif info is None:
            print(f"- {op.scene_label or op.id}: MISSING (no filter generated)")
        else:
            vf = ", ".join(info["video"]) or "(trim only)"
            af = ", ".join(info["audio"]) or "anull"
            print(f"- {op.scene_label or op.id}: video=[{vf}] audio=[{af}]")

    # Timeline compositing report: the exact boundary-split segments rendered.
    print("TIMELINE COMPOSITING REPORT")
    print("Original operations:")
    for op in operations:
        if (
            op.enabled
            and op.start_ms is not None
            and op.end_ms is not None
            and op.end_ms > op.start_ms
        ):
            print(f"{op.scene_label or op.id} {op.start_ms / 1000.0:g}-{op.end_ms / 1000.0:g}")
    print("Generated segments:")
    for start, end, active in timeline_segments(operations, duration_ms):
        active_str = " + ".join(active) if active else "(no effects)"
        if end is None:
            print(f"{start / 1000.0:g}-end: {active_str}")
        else:
            print(f"{start / 1000.0:g}-{end / 1000.0:g}: {active_str}")
    print(f"Total segments: {len(timeline_segments(operations, duration_ms))}")

    # Effect pipeline audit: per-segment ordered effect execution.
    print("EFFECT PIPELINE")
    for idx, (start, end, effects) in enumerate(
        timeline_effect_pipeline(operations, duration_ms), 1
    ):
        if end is None:
            span = f"{start / 1000.0:g}-end sec"
        else:
            span = f"{start / 1000.0:g}-{end / 1000.0:g} sec"
        print(f"Segment {idx}:")
        print(span)
        print("Effects:")
        if not effects:
            print("  (none)")
        for i, (name, priority) in enumerate(effects, 1):
            print(f"{i}. {name}")
            print(f"   priority {priority}")
        print()

    if missing_ids:
        raise ValueError(
            "Render verification failed: "
            f"{len(missing_ids)} enabled operation(s) did not produce FFmpeg "
            f"filters: {', '.join(missing_ids)}"
        )

    sfx_inputs: list[tuple[Path, EditOperation, object]] = []
    if sfx_mappings is not None:
        missing_sfx: set[str] = set()
        for op in operations:
            if not op.enabled or op.end_ms <= op.start_ms:
                continue
            for effect in op.audio_effects:
                raw_path = sfx_mappings.get(effect.effect_type, "")
                path = Path(raw_path) if raw_path else None
                if path is None or not path.is_file():
                    missing_sfx.add(effect.effect_type)
                else:
                    sfx_inputs.append((path, op, effect))
        if missing_sfx:
            names = ", ".join(sorted(missing_sfx))
            raise ValueError(
                f"Missing SFX file mapping(s): {names}. "
                "Open Edit > SFX Library and choose an audio file for each effect."
            )

    cmd = [
        str(ffmpeg_path),
        "-y",
        "-progress", "pipe:1",
        "-nostats",
        "-i", str(source),
    ]

    for path, _op, _effect in sfx_inputs:
        cmd += ["-i", str(path)]

    audio_output = "[aout]"
    if sfx_inputs:
        sfx_chains: list[str] = []
        sfx_labels: list[str] = []
        for index, (_path, op, effect) in enumerate(sfx_inputs, 1):
            span_s = (op.end_ms - op.start_ms) / 1000.0
            volume = max(0.0, float(getattr(effect, "parameters", {}).get("volume", 1.0)))
            label = f"[sfx{index}]"
            sfx_labels.append(label)
            sfx_chains.append(
                f"[{index}:a]atrim=start=0:duration={span_s:.3f},"
                f"asetpts=PTS-STARTPTS,volume={volume:.3f},"
                f"adelay={op.start_ms}:all=1{label}"
            )
        sfx_chains.append(
            f"[aout]{''.join(sfx_labels)}"
            f"amix=inputs={len(sfx_labels) + 1}:normalize=0:duration=first[audiofinal]"
        )
        filtergraph = ";".join([filtergraph, *sfx_chains])
        audio_output = "[audiofinal]"

    if filtergraph:
        cmd += ["-filter_complex", filtergraph]
        if duration_ms is not None:
            # Cap the overall output at the source duration so stray trailing
            # frames from tpad/zoompan don't extend the video.
            cmd += ["-t", f"{duration_ms / 1000.0:.3f}"]

    codec = "libx264" if not export.hardware_acceleration else "h264_nvenc"
    cmd += [
        "-map", "[vout]",
        "-map", audio_output,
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


def build_multitrack_render_command(
    ffmpeg_path: Path,
    main_source: Path,
    output: Path,
    timeline: Timeline,
    export: ExportSettings,
    source_w: int = 1920,
    source_h: int = 1080,
    duration_ms: int | None = None,
) -> list[str]:
    """Build the ffmpeg argument list to render a multi-track timeline.

    Adds an extra ``-i`` (with ``-loop 1`` for images) per track-owned source,
    then maps the composited ``[vout]``/``[aout]``. The legacy
    :func:`build_render_command` is untouched, so single-track rendering and the
    existing render-verification tests are unaffected.
    """
    target_w, target_h = resolve_resolution(export, source_w, source_h)
    graph, enabled_c, converted_c, missing_ids, op_map, extra = build_multitrack_audit(
        timeline, target_w, target_h, duration_ms
    )

    print("MULTI-TRACK RENDER VERIFICATION")
    print(f"Tracks: {len(timeline.tracks)}  Enabled ops: {enabled_c}  Converted: {converted_c}")
    for track in timeline.tracks:
        print(
            f"- [{track.type.value}] {track.name}: "
            f"{len(track.operations)} op(s) enabled={track.enabled} source={track.source_path or 'main'}"
        )
    if missing_ids:
        raise ValueError(
            "Multi-track render verification failed: "
            f"{len(missing_ids)} operation(s) did not produce FFmpeg filters: "
            f"{', '.join(missing_ids)}"
        )

    cmd = [str(ffmpeg_path), "-y", "-progress", "pipe:1", "-nostats"]
    cmd += ["-i", str(main_source)]
    for spec in extra:  # order matches [{n}:v] / [{n}:a] labels in the graph
        if spec.get("loop"):
            cmd += ["-loop", "1"]
        cmd += ["-i", spec["path"]]

    if graph:
        cmd += ["-filter_complex", graph]
        if duration_ms is not None:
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
