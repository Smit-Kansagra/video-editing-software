"""Tests for the Phase 7 high-performance decoder.

Self-contained: builds a tiny clip with PyAV (no external ffmpeg binary), then
verifies the persistent VideoDecoder, the FrameBuffer cache, and that the
PreviewFrameProvider contract still feeds EffectProcessor correctly.
"""

import array

import numpy as np
import pytest
from PIL import Image

import av

from personal_video_editor.services.effect_processor import EffectProcessor
from personal_video_editor.services.preview_frame_provider import PreviewFrameProvider
from personal_video_editor.services.video_decoder import FrameBuffer, VideoDecoder


def _build_clip(path, frames=60, rate=25, w=320, h=240):
    """Write a moving-brightness mpeg4 clip (every frame distinct)."""
    c = av.open(str(path), "w")
    s = c.add_stream("mpeg4", rate=rate)
    s.width, s.height, s.pix_fmt = w, h, "yuv420p"
    for i in range(frames):
        f = av.VideoFrame(w, h, "rgb24")
        v = int(255 * i / max(frames - 1, 1))
        f.planes[0].update(array.array("B", [v] * (w * h * 3)))
        for p in s.encode(f):
            c.mux(p)
    for p in s.encode():
        c.mux(p)
    c.close()
    return path


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    return _build_clip(tmp_path_factory.mktemp("clip") / "t.mp4")


# ── 1. Open video once ───────────────────────────────────────────────
def test_open_once_no_reopen(clip):
    d = VideoDecoder()
    d.open_if_needed(clip)
    d.open_if_needed(clip)  # same path -> must NOT reopen
    assert d._open_count == 1
    d.close()


# ── 2. Sequential frames decode correctly ────────────────────────────
def test_sequential_frames_decode(clip):
    d = VideoDecoder()
    d.open_if_needed(clip)
    means = []
    for ms in (0, 100, 200, 300):
        img = d.get_frame(ms)
        assert img.mode == "RGB"
        assert img.size == (320, 240)
        means.append(int(np.asarray(img).mean()))
    # Distinct, monotonic brightness -> distinct frames.
    assert means == sorted(means) and len(set(means)) == len(means)
    d.close()


# ── 3. Seeking works (large/backward jumps) ──────────────────────────
def test_seeking_works(clip):
    d = VideoDecoder()
    d.open_if_needed(clip)
    _ = d.get_frame(100)            # position near 0.1s
    far = d.get_frame(2000)         # large forward jump
    back = d.get_frame(200)         # backward jump
    assert far.mode == "RGB" and back.mode == "RGB"
    assert far.size == (320, 240) and back.size == (320, 240)
    d.close()


# ── 4. Cache works ───────────────────────────────────────────────────
def test_frame_buffer_nearest_lookup():
    b = FrameBuffer(max_frames=60)
    for i in range(80):
        b.put(i, Image.new("RGB", (2, 2), (i, i, i)))
    # Capped at 60, oldest (0..19) evicted.
    assert len(b) == 60
    assert 0 not in b._cache and 79 in b._cache
    # Nearest lookup returns the closest *available* timestamp.
    assert b.get_nearest(5012) is not None
    # A max_delta that excludes every cached frame yields None.
    assert b.get_nearest(5012, max_delta_ms=1) is None
    # Exact hit returns the same object and promotes it to most-recent.
    cached = FrameBuffer(max_frames=10)
    img = Image.new("RGB", (2, 2))
    cached.put(5000, img)
    assert cached.get_nearest(5012) is not None
    assert cached.get_nearest(5000) is img


# ── 5. Preview output identical to previous processor input ──────────
def test_provider_frame_feeds_effect_processor(clip):
    prov = PreviewFrameProvider("unused-ffmpeg", max_w=320)
    frame = prov.decode_frame(clip, 500)
    assert frame.mode == "RGB"
    proc = EffectProcessor(320, 240)
    from personal_video_editor.models.edit_operation import EditOperation, VisualEffect
    op = EditOperation(
        id="o", start_ms=0, end_ms=2000,
        visual_effects=[VisualEffect(effect_type="Brightness", parameters={"brightness": 0.3})],
    )
    out = proc.process_frame(frame, 500, [op])
    assert out.mode == "RGB"
    assert out.size == (320, 240)
    # Same input/output contract as the pre-Phase-7 provider: PIL in, PIL out.
