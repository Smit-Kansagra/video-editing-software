"""Integration tests for the Phase 9 multi-track FFmpeg compositor.

These assert the FFmpeg filter graph and render command produced for timelines
with video, text, image, and audio layers, and that a VIDEO-only timeline is
byte-identical to the legacy single-track compositor.
"""

from pathlib import Path

from personal_video_editor.ffmpeg.command_builder import build_multitrack_render_command
from personal_video_editor.ffmpeg.graph_builder import build_filtergraph
from personal_video_editor.ffmpeg.multitrack_graph_builder import (
    build_multitrack_audit,
    build_multitrack_filtergraph,
)
from personal_video_editor.models.edit_operation import (
    AudioEffect,
    EditOperation,
    VisualEffect,
)
from personal_video_editor.models.project import ExportSettings
from personal_video_editor.models.timeline import Timeline, TrackType


def _ve(effect_type, **params):
    return VisualEffect(effect_type=effect_type, parameters=params)


def _ae(effect_type):
    return AudioEffect(effect_type=effect_type)


def _op(op_id, start_ms, end_ms, **kw):
    return EditOperation(
        id=op_id,
        start_ms=start_ms,
        end_ms=end_ms,
        visual_effects=kw.get("ves", []),
        audio_effects=kw.get("aes", []),
    )


# ── 1. Single video track renders same as before ──────────────────────
def test_single_video_track_equals_legacy():
    ops = [
        _op("a", 0, 5000, ves=[_ve("Tracking Zoom")]),
        _op("b", 5000, 10000, ves=[_ve("Brightness", brightness=0.2)]),
    ]
    legacy = build_filtergraph(ops, 320, 240, 10000)

    tl = Timeline(duration_ms=10000)
    tl.add_track(TrackType.VIDEO, ops, name="Main Video", track_id="track_video")

    assert build_multitrack_filtergraph(tl, 320, 240, 10000) == legacy


# ── 2. Video + text overlay ───────────────────────────────────────────
def test_video_plus_text_overlay():
    video_ops = [_op("a", 0, 10000, ves=[_ve("Tracking Zoom")])]
    text_ops = [_op("t", 2000, 8000, ves=[_ve("Text Overlay", text="Hello")])]

    tl = Timeline(duration_ms=10000)
    tl.add_track(TrackType.VIDEO, video_ops, name="Main Video", track_id="track_video")
    tl.add_track(TrackType.TEXT, text_ops, name="Text", track_id="track_text")

    graph = build_multitrack_filtergraph(tl, 320, 240, 10000)
    assert "drawtext=" in graph
    assert "enable='between(t,2.000,8.000)'" in graph

    # The base video segment owns no text (ownership stripped) — the legacy
    # build of just the video ops has no drawtext.
    assert "drawtext=" not in build_filtergraph(video_ops, 320, 240, 10000)


# ── 3. Video + image overlay ──────────────────────────────────────────
def test_video_plus_image_overlay():
    video_ops = [_op("a", 0, 10000, ves=[_ve("Tracking Zoom")])]
    image_ops = [_op("i", 1000, 9000)]

    tl = Timeline(duration_ms=10000)
    tl.add_track(TrackType.VIDEO, video_ops, name="Main Video", track_id="track_video")
    tl.add_track(
        TrackType.IMAGE, image_ops, name="Images", track_id="track_image",
        source_path="overlay.png",
    )

    graph = build_multitrack_filtergraph(tl, 320, 240, 10000)
    assert "overlay=0:0:" in graph
    assert "[1:v]" in graph
    assert "enable='between(t,1.000,9.000)'" in graph

    cmd = build_multitrack_render_command(
        Path("ffmpeg"), Path("main.mp4"), Path("out.mp4"),
        tl, ExportSettings(), 320, 240, 10000,
    )
    assert "-loop" in cmd and "1" in cmd
    assert "overlay.png" in cmd
    assert "main.mp4" in cmd


# ── 4. Two audio tracks mix ───────────────────────────────────────────
def test_two_audio_tracks_mix():
    video_ops = [_op("a", 0, 10000, ves=[_ve("Tracking Zoom")])]
    tl = Timeline(duration_ms=10000)
    tl.add_track(TrackType.VIDEO, video_ops, name="Main Video", track_id="track_video")
    tl.add_track(TrackType.AUDIO, [_op("m", 0, 10000, aes=[_ae("Suspense Drone")])], name="Music", track_id="track_music")
    tl.add_track(TrackType.AUDIO, [_op("d", 0, 10000, aes=[_ae("Suspense Drone")])], name="Drone", track_id="track_drone")

    graph = build_multitrack_filtergraph(tl, 320, 240, 10000)
    # main [aout] + two audio tracks -> amix inputs=3.
    assert "amix=inputs=3:normalize=0" in graph
    assert "aconcat=" in graph


# ── 5. Old project migration (unit file covers model; here: graph renders) ─
def test_migrated_timeline_renders():
    from personal_video_editor.models.project import Project
    from personal_video_editor.services.timeline_migration import main_video_track

    op = _op(
        "op1", 0, 10000,
        ves=[_ve("Tracking Zoom"), _ve("Text Overlay", text="Hi")],
        aes=[_ae("Suspense Drone")],
    )
    project = Project(operations=[op])
    tl = project.timeline
    assert main_video_track(tl) is not None
    graph, enabled, converted, missing, _op_map, extra = build_multitrack_audit(
        tl, 320, 240, 10000
    )
    assert "drawtext=" in graph
    assert "amix=" in graph
    assert enabled == 3 and converted == 3 and missing == []
