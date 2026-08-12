"""Synthetic end-to-end verification of the Shorts FFmpeg pipeline."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from personal_video_editor.shorts.config import CaptionConfig, ShortsKeepSegment, ShortsOverlay, ShortsRenderConfig, ShortsSFXEvent
from personal_video_editor.shorts.renderer import ShortsRenderer


@pytest.mark.integration
def test_synthetic_short_is_h264_aac_1080x1920(tmp_path: Path) -> None:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg/ffprobe are not installed")
    media_dir = tmp_path / "media with spaces"
    media_dir.mkdir()
    source = media_dir / "synthetic source.mp4"
    output = media_dir / "synthetic source_short.mp4"
    subprocess.run(
        [
            ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
            "-t", "1.2", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(source),
        ],
        check=True,
        capture_output=True,
    )
    config = ShortsRenderConfig(
        input_path=str(source), output_path=str(output), source_duration=1.2,
        start_time=0.0, end_time=1.0, resolution="1080x1920", layout_mode="Fill",
        hook_enabled=True, hook_duration=1.0, audio_enhancement="Normal",
    )
    ShortsRenderer(Path(ffmpeg)).render(config)
    result = subprocess.run(
        [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(output)],
        check=True, capture_output=True, text=True, encoding="utf-8",
    )
    data = json.loads(result.stdout)
    video = next(stream for stream in data["streams"] if stream["codec_type"] == "video")
    audio = next(stream for stream in data["streams"] if stream["codec_type"] == "audio")
    assert (video["width"], video["height"]) == (1080, 1920)
    assert video["codec_name"] == "h264"
    assert audio["codec_name"] == "aac"
    assert 0.8 <= float(data["format"]["duration"]) <= 1.2


@pytest.mark.integration
def test_combined_captions_sticker_chroma_voice_ducking_and_sfx(tmp_path: Path) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg is not installed")
    source = tmp_path / "source.mp4"
    voice = tmp_path / "voice.wav"
    sfx = tmp_path / "impact.wav"
    cta = tmp_path / "green cta.mp4"
    sticker = tmp_path / "sticker.png"
    captions = tmp_path / "captions with spaces.srt"
    output = tmp_path / "combined short.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=size=480x270:rate=30",
        "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000", "-t", "2",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(source),
    ], check=True, capture_output=True)
    for path, frequency in ((voice, 660), (sfx, 880)):
        subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", f"sine=frequency={frequency}:duration=0.7", str(path)], check=True, capture_output=True)
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "color=c=0x00FF00:size=240x120:rate=30:duration=0.8",
        "-vf", "drawbox=x=40:y=35:w=160:h=50:color=red:t=fill", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(cta),
    ], check=True, capture_output=True)
    image = Image.new("RGBA", (140, 140), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((10, 10, 130, 130), fill=(255, 210, 0, 230))
    image.save(sticker)
    captions.write_text("1\n00:00:00,100 --> 00:00:01,500\nCREATOR CAPTION\n", encoding="utf-8")
    config = ShortsRenderConfig(
        input_path=str(source), output_path=str(output), source_duration=2.0, end_time=1.8,
        resolution="720x1280", layout_mode="Fit", hook_enabled=True, hook_duration=1.0,
        captions=CaptionConfig(file_path=str(captions), font_size=38),
        voiceover_path=str(voice), voiceover_start=0.2, ducking_enabled=True,
        overlays=[
            ShortsOverlay(path=str(sticker), start_time=0.2, duration=1.0, position="Top Left"),
            ShortsOverlay(kind="cta", path=str(cta), start_time=0.5, duration=0.8, position="Bottom Center", chroma_key=True),
        ],
        sfx_events=[ShortsSFXEvent(path=str(sfx), category="Impact Hit", start_time=0.4, volume=0.5)],
    )
    ShortsRenderer(Path(ffmpeg)).render(config)
    assert output.is_file() and output.stat().st_size > 10_000


@pytest.mark.integration
def test_automated_keep_segments_render_as_one_short_with_continuous_audio(tmp_path: Path) -> None:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg/ffprobe are not installed")
    source = tmp_path / "long take.mp4"
    output = tmp_path / "jump cut short.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "3",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", str(source),
    ], check=True, capture_output=True)
    config = ShortsRenderConfig(
        input_path=str(source),
        output_path=str(output),
        source_duration=3.0,
        end_time=3.0,
        resolution="720x1280",
        hook_enabled=False,
        audio_enhancement="Off",
        keep_segments=[
            ShortsKeepSegment(source_start=0.2, source_end=0.8),
            ShortsKeepSegment(source_start=1.6, source_end=2.4),
        ],
    )
    ShortsRenderer(Path(ffmpeg)).render(config)
    result = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(output)],
        check=True, capture_output=True, text=True, encoding="utf-8",
    )
    rendered_duration = float(json.loads(result.stdout)["format"]["duration"])
    assert output.is_file() and output.stat().st_size > 10_000
    assert 1.25 <= rendered_duration <= 1.55
