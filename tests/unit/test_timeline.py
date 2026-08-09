"""Tests for the Phase 9 multi-track timeline model, migration, and preview.

Covers the Timeline/Track model, auto-migration from the legacy flat
``Project.operations``, track-ordered preview resolution, and the track-bar data
structure. Graph compositing is covered in tests/integration/test_multitrack_graph.py.
"""

from personal_video_editor.models.edit_operation import (
    AudioEffect,
    EditOperation,
    VisualEffect,
)
from personal_video_editor.models.project import Project
from personal_video_editor.models.timeline import Timeline, TrackType
from personal_video_editor.services.timeline_migration import (
    migrate_operations_to_timeline,
    timeline_ui_data,
)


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


# ── Model helpers ─────────────────────────────────────────────────────
def test_timeline_track_types_and_helpers():
    tl = Timeline()
    v = tl.add_track(TrackType.VIDEO, [_op("a", 0, 1000)], name="Main", track_id="v")
    tl.add_track(TrackType.TEXT, [_op("b", 0, 1000)], name="Text", track_id="t")
    assert tl.video_tracks() == [v]
    assert tl.track("v") is v
    assert tl.track("missing") is None
    assert v.type == TrackType.VIDEO


# ── 5. Old project migration ──────────────────────────────────────────
def test_old_project_auto_migrates_to_tracks():
    op = _op(
        "op1", 0, 10000,
        ves=[_ve("Tracking Zoom"), _ve("Text Overlay", text="Hi")],
        aes=[_ae("Suspense Drone")],
    )
    project = Project(operations=[op])
    tl = project.timeline
    assert tl.tracks  # auto-derived from operations

    video = tl.track("track_video")
    text = tl.track("track_text")
    audio = tl.track("track_audio")
    assert video is not None and text is not None and audio is not None

    # VIDEO track: original id kept, non-Text visual effects, audio stripped.
    vop = video.operations[0]
    assert vop.id == "op1"
    assert [e.effect_type for e in vop.visual_effects] == ["Tracking Zoom"]
    assert vop.audio_effects == []

    # TEXT track: only the Text Overlay, distinct id.
    top = text.operations[0]
    assert top.id == "op1:text"
    assert [e.effect_type for e in top.visual_effects] == ["Text Overlay"]

    # AUDIO track: only audio effects, distinct id.
    aop = audio.operations[0]
    assert aop.id == "op1:audio"
    assert aop.visual_effects == []
    assert [a.effect_type for a in aop.audio_effects] == ["Suspense Drone"]


def test_migration_keeps_operations_intact():
    ops = [_op("x", 0, 1000, ves=[_ve("Brightness", brightness=0.2)])]
    tl = migrate_operations_to_timeline(ops, 1000)
    assert [t.type for t in tl.tracks] == [TrackType.VIDEO]
    # The source list is unchanged by migration (no mutation).
    assert len(ops) == 1 and ops[0].id == "x"


# ── 6. Preview matches export track ordering ──────────────────────────
def test_preview_track_ordering_matches_compositor():
    tl = Timeline(duration_ms=10000)
    tl.add_track(TrackType.VIDEO, [_op("v", 0, 10000, ves=[_ve("Tracking Zoom")])], track_id="v")
    tl.add_track(TrackType.TEXT, [_op("t", 2000, 8000, ves=[_ve("Text Overlay", text="Sub")])], track_id="t")
    tl.add_track(TrackType.AUDIO, [_op("a", 0, 10000, aes=[_ae("Suspense Drone")])], track_id="a")

    active = tl.active_operations(5000)
    # Video track resolves first, matching the compositor applying video before overlay.
    assert [op.id for op in active] == ["v", "t", "a"]
    assert active[0].id == "v"

    # Outside the text window, only video + audio are active.
    active_outside = tl.active_operations(1000)
    assert [op.id for op in active_outside] == ["v", "a"]

    # Disabled track contributes nothing.
    tl.track("a").enabled = False
    assert [op.id for op in tl.active_operations(5000)] == ["v", "t"]


def test_timeline_preview_resolver_uses_active_ops():
    from personal_video_editor.services.timeline_preview import TimelinePreviewResolver

    tl = Timeline(duration_ms=10000)
    tl.add_track(TrackType.VIDEO, [_op("v", 0, 10000, ves=[_ve("Tracking Zoom")])], track_id="v")
    tl.add_track(TrackType.TEXT, [_op("t", 3000, 6000, ves=[_ve("Text Overlay", text="Hi")])], track_id="t")
    resolver = TimelinePreviewResolver(tl, 320, 240)
    active, skipped = resolver.active_effects_at(4000)
    assert [e.effect_type for e in active] == ["Tracking Zoom", "Text Overlay"]
    # Only video effect is active outside the text window.
    active2, _ = resolver.active_effects_at(2000)
    assert [e.effect_type for e in active2] == ["Tracking Zoom"]


# ── 5b. Timeline UI data (STEP 5) ─────────────────────────────────────
def test_timeline_ui_data_track_bars():
    tl = Timeline(duration_ms=10000)
    tl.add_track(TrackType.VIDEO, [_op("v", 0, 10000)], name="Main Video", track_id="v")
    tl.add_track(TrackType.AUDIO, [_op("a", 0, 10000, aes=[_ae("Suspense Drone")])], name="Audio", track_id="a")
    data = timeline_ui_data(tl)
    assert [t["name"] for t in data] == ["Main Video", "Audio"]
    assert data[0]["type"] == "VIDEO"
    assert data[0]["operations"][0]["id"] == "v"
    assert data[1]["operations"][0]["audio_effects"][0]["effect_type"] == "Suspense Drone"
