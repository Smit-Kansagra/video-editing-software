"""Unit coverage for the integrated Shorts Studio pipeline."""

from pathlib import Path

import pytest

from personal_video_editor.models.project import Project
from personal_video_editor.services.project_manager import ProjectManager
from personal_video_editor.shorts.config import CaptionConfig, ShortsEffect, ShortsKeepSegment, ShortsOverlay, ShortsRenderConfig, ShortsSFXEvent
from personal_video_editor.shorts.filters import build_shorts_command
from personal_video_editor.shorts.presets import generate_smart_edit
from personal_video_editor.shorts.renderer import ShortsRenderer
from personal_video_editor.workers.shorts_render_worker import ShortsRenderWorker


def base_config(tmp_path: Path, **updates) -> ShortsRenderConfig:
    source = tmp_path / "source video.mp4"
    source.write_bytes(b"source")
    values = {
        "input_path": str(source),
        "output_path": str(tmp_path / "rendered short.mp4"),
        "source_duration": 10.0,
        "start_time": 1.0,
        "end_time": 8.0,
        "hook_enabled": False,
        "audio_enhancement": "Off",
    }
    values.update(updates)
    return ShortsRenderConfig(**values)


def command(config: ShortsRenderConfig) -> list[str]:
    return build_shorts_command(Path("ffmpeg"), config)


def graph(config: ShortsRenderConfig) -> str:
    args = command(config)
    return args[args.index("-filter_complex") + 1]


def test_config_serialization_round_trip(tmp_path: Path) -> None:
    config = base_config(tmp_path, layout_mode="Fit", preset="Story")
    restored = ShortsRenderConfig.model_validate_json(config.model_dump_json())
    assert restored == config


def test_vertical_9_16_and_fill_filter(tmp_path: Path) -> None:
    value = graph(base_config(tmp_path, resolution="1080x1920", layout_mode="Fill"))
    assert "scale=1080:1920:force_original_aspect_ratio=increase" in value
    assert "crop=1080:1920" in value


def test_fit_mode_uses_blurred_background(tmp_path: Path) -> None:
    value = graph(base_config(tmp_path, resolution="720x1280", layout_mode="Fit"))
    assert "boxblur" in value
    assert "force_original_aspect_ratio=decrease" in value
    assert "scale=720:1280" in value


def test_hook_filter_generation(tmp_path: Path) -> None:
    value = graph(base_config(tmp_path, hook_enabled=True, hook_duration=3.0))
    assert "overlay=(W-w)/2:(H-h)/2:enable='between(t,0.000,3.000)'" in value


def test_caption_path_with_spaces_is_escaped(tmp_path: Path) -> None:
    captions = tmp_path / "my captions.srt"
    captions.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n", encoding="utf-8")
    value = graph(base_config(tmp_path, captions=CaptionConfig(file_path=str(captions))))
    assert "subtitles=filename='" in value
    assert "my captions.srt" in value


def test_sticker_overlay_generation(tmp_path: Path) -> None:
    sticker = tmp_path / "sticker.png"; sticker.write_bytes(b"png")
    value = graph(base_config(tmp_path, overlays=[ShortsOverlay(path=str(sticker), start_time=2, duration=1)]))
    assert "colorchannelmixer=aa=" in value
    assert "between(t,2.000,3.000)" in value


def test_chroma_key_subscribe_overlay(tmp_path: Path) -> None:
    cta = tmp_path / "green subscribe.mp4"; cta.write_bytes(b"video")
    overlay = ShortsOverlay(kind="cta", path=str(cta), chroma_key=True)
    assert "chromakey=0x00FF00" in graph(base_config(tmp_path, overlays=[overlay]))


def test_voiceover_and_ducking_filters(tmp_path: Path) -> None:
    voice = tmp_path / "voice over.wav"; voice.write_bytes(b"audio")
    value = graph(base_config(tmp_path, voiceover_path=str(voice), ducking_enabled=True))
    assert "sidechaincompress" in value
    assert "amix=inputs=2" in value


def test_voiceover_without_ducking(tmp_path: Path) -> None:
    voice = tmp_path / "voice.wav"; voice.write_bytes(b"audio")
    value = graph(base_config(tmp_path, voiceover_path=str(voice), ducking_enabled=False))
    assert "sidechaincompress" not in value
    assert "amix=inputs=2" in value


def test_timed_sfx_placement(tmp_path: Path) -> None:
    sfx = tmp_path / "impact.wav"; sfx.write_bytes(b"audio")
    event = ShortsSFXEvent(path=str(sfx), category="Impact Hit", start_time=2.25)
    assert "adelay=delays=2250:all=1" in graph(base_config(tmp_path, sfx_events=[event]))


def test_invalid_trim_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="before"):
        base_config(tmp_path, start_time=4.0, end_time=3.0)


def test_missing_optional_asset_is_skipped_with_warning(tmp_path: Path) -> None:
    fake_ffmpeg = tmp_path / "ffmpeg.exe"; fake_ffmpeg.write_bytes(b"exe")
    config = base_config(tmp_path, music_path=str(tmp_path / "missing music.mp3"))
    warnings = ShortsRenderer(fake_ffmpeg).validate(config)
    assert warnings and "missing music.mp3" in warnings[0]
    assert "missing music.mp3" not in command(config)


def test_default_output_filename(tmp_path: Path) -> None:
    config = base_config(tmp_path, output_path="")
    assert config.suggested_output_path() == tmp_path / "source video_short.mp4"


def test_project_persists_shorts_configuration(tmp_path: Path) -> None:
    project_path = tmp_path / "project.json"
    manager = ProjectManager(autosave_dir=tmp_path / "autosaves")
    manager._current_project = Project(shorts_config=base_config(tmp_path, preset="Meme"))
    manager.save_project(project_path)
    loaded = manager.load_project(project_path)
    assert loaded.shorts_config.preset == "Meme"
    assert loaded.shorts_config.input_path.endswith("source video.mp4")


def test_smart_edit_is_deterministic_and_well_spaced(tmp_path: Path) -> None:
    config = base_config(tmp_path, start_time=0, end_time=10, hook_enabled=True)
    first = generate_smart_edit(config)
    second = generate_smart_edit(config)
    assert first.effects == second.effects
    times = [effect.start_time for effect in first.effects[1:]]
    assert all(b - a >= 3.0 for a, b in zip(times, times[1:]))


def test_silent_source_gets_generated_audio_input(tmp_path: Path) -> None:
    args = command(base_config(tmp_path, source_has_audio=False))
    assert "anullsrc=channel_layout=stereo:sample_rate=48000" in args
    assert "[1:a]atrim" in graph(base_config(tmp_path, source_has_audio=False))


def test_keep_segments_create_real_video_and_audio_jump_cuts(tmp_path: Path) -> None:
    config = base_config(
        tmp_path,
        start_time=0,
        end_time=10,
        keep_segments=[
            ShortsKeepSegment(source_start=0.5, source_end=2.0),
            ShortsKeepSegment(source_start=4.0, source_end=6.5),
        ],
    )
    args = command(config)
    value = graph(config)
    assert "-ss" not in args
    assert "[0:v]trim=start=0.500:end=2.000" in value
    assert "[0:v]trim=start=4.000:end=6.500" in value
    assert "concat=n=2:v=1:a=0[cutvideo]" in value
    assert "[0:a]atrim=start=0.500:end=2.000" in value
    assert "concat=n=2:v=0:a=1[cutaudio]" in value
    assert args[args.index("-t") + 1] == "4.000"


def test_keep_segment_time_mapping_uses_next_clip_at_cut_boundary(tmp_path: Path) -> None:
    config = base_config(
        tmp_path,
        start_time=0,
        end_time=10,
        keep_segments=[
            ShortsKeepSegment(source_start=1.0, source_end=3.0),
            ShortsKeepSegment(source_start=6.0, source_end=9.0),
        ],
    )
    assert config.duration == 5.0
    assert config.source_to_output_time(6.5) == 2.5
    assert config.source_to_output_time(4.0) is None
    assert config.output_to_source_time(2.0) == 6.0


def test_broll_overlay_is_prepared_as_full_frame(tmp_path: Path) -> None:
    broll = tmp_path / "context.mp4"; broll.write_bytes(b"video")
    overlay = ShortsOverlay(kind="broll", path=str(broll), start_time=1, duration=2, scale=1)
    value = graph(base_config(tmp_path, overlays=[overlay]))
    assert "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920" in value
    assert "between(t,1.000,3.000)" in value


def test_shorts_worker_cancel_reaches_renderer(tmp_path: Path, monkeypatch) -> None:
    worker = ShortsRenderWorker(tmp_path / "ffmpeg.exe", base_config(tmp_path))
    cancelled: list[bool] = []
    monkeypatch.setattr(worker._renderer, "cancel", lambda: cancelled.append(True))
    worker.cancel()
    assert worker._cancelled is True
    assert cancelled == [True]
