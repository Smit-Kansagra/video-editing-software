import json
from pathlib import Path

import pytest

from personal_video_editor.services.asset_library import AssetLibrary
from personal_video_editor.shorts.asset_catalog import LocalAsset, build_asset_catalog
from personal_video_editor.shorts.assets import ShortsAssetManager
from personal_video_editor.shorts.automation_plan import automated_analysis_template, import_automated_plan
from personal_video_editor.shorts.config import ShortsRenderConfig
from personal_video_editor.shorts.pasted_plan import (
    PastedPlanError,
    chatgpt_plan_template,
    import_pasted_plan,
    parse_timestamp,
)


def _asset(tmp_path: Path, kind: str, name: str, filename: str) -> LocalAsset:
    path = tmp_path / filename
    path.write_bytes(b"asset")
    return LocalAsset(asset_id=f"{kind}-{name}", kind=kind, name=name, path=str(path), chroma_key=kind == "cta")


def test_catalog_contains_only_existing_local_assets(tmp_path: Path) -> None:
    sticker = tmp_path / "surprised sticker.png"; sticker.write_bytes(b"png")
    cta = tmp_path / "subscribe green.mp4"; cta.write_bytes(b"video")
    broll = tmp_path / "product demo.mp4"; broll.write_bytes(b"video")
    impact = tmp_path / "impact.wav"; impact.write_bytes(b"audio")
    manager = ShortsAssetManager(tmp_path / "managed")
    manager._assets["Stickers"] = [str(sticker), str(tmp_path / "missing.png")]
    manager._assets["Subscribe CTA"] = [str(cta)]
    manager._assets["B-Roll"] = [str(broll)]
    library = AssetLibrary(tmp_path / "sfx.json")
    library.set_mapping("Impact Hit", str(impact))
    catalog = build_asset_catalog(manager, library)
    assert {item.kind for item in catalog} == {"sticker", "cta", "broll", "sfx"}
    assert all(Path(item.path).is_file() for item in catalog)
    assert next(item for item in catalog if item.kind == "cta").chroma_key is True


def test_chatgpt_template_lists_local_assets_without_paths(tmp_path: Path) -> None:
    asset = _asset(tmp_path, "sfx", "Impact Hit", "private-impact.wav")
    text = chatgpt_plan_template([asset])
    assert "Impact Hit" in text
    assert str(tmp_path) not in text
    assert "OPENAI_API_KEY" not in text


def test_parse_timestamp_accepts_seconds_and_clock_values() -> None:
    assert parse_timestamp("2.5") == 2.5
    assert parse_timestamp("01:02.50") == 62.5
    assert parse_timestamp("1:01:02") == 3662.0


def test_import_pasted_plan_creates_timed_events_with_exact_position(tmp_path: Path) -> None:
    catalog = [
        _asset(tmp_path, "sfx", "Impact Hit", "impact.wav"),
        _asset(tmp_path, "sticker", "Surprised Sticker", "surprised.png"),
        _asset(tmp_path, "cta", "Subscribe CTA", "subscribe.mp4"),
    ]
    config = ShortsRenderConfig(source_duration=15, end_time=15)
    updated, counts = import_pasted_plan(
        config,
        "00:02.50 | Impact Hit | 75% | punchline",
        "4 | surprised | x=120,y=350 | 2.5 | reaction",
        "8 | Subscribe CTA | Bottom Center | 3 | call to action",
        catalog,
    )
    assert counts.total == 3
    assert updated.sfx_events[0].start_time == 2.5
    assert updated.sfx_events[0].volume == 0.75
    assert (updated.overlays[0].x, updated.overlays[0].y) == (120, 350)
    assert updated.overlays[1].chroma_key is True
    assert updated.pasted_green_screen_prompt.startswith("8 |")


def test_import_rejects_unknown_or_out_of_range_assets(tmp_path: Path) -> None:
    config = ShortsRenderConfig(source_duration=5, end_time=5)
    with pytest.raises(PastedPlanError, match="unavailable"):
        import_pasted_plan(config, "1 | Invented Boom | 75% | reason", "", "", [])
    sticker = _asset(tmp_path, "sticker", "Reaction", "reaction.png")
    with pytest.raises(PastedPlanError, match="beyond"):
        import_pasted_plan(config, "", "4 | Reaction | Center | 2 | too late", "", [sticker])


def test_one_paste_automated_plan_builds_complete_remapped_timeline(tmp_path: Path) -> None:
    catalog = [
        _asset(tmp_path, "sfx", "Impact Hit", "impact.wav"),
        _asset(tmp_path, "broll", "Dashboard", "dashboard.mp4"),
    ]
    plan = {
        "schema_version": 1,
        "title": "Tight automated short",
        "editorial_summary": "Removed the repeated middle section.",
        "keep_segments": [
            {"source_start": "00:01.000", "source_end": "00:03.000", "reason": "hook"},
            {"source_start": "00:05.000", "source_end": "00:08.000", "reason": "payoff"},
        ],
        "captions": [
            {"source_start": "00:01.200", "source_end": "00:02.000", "text": "KEEP THIS TIGHT"},
        ],
        "effects": [
            {"source_time": "00:05.200", "effect_type": "Punch Zoom", "duration": 0.35, "intensity": "Balanced", "reason": "payoff"},
        ],
        "sfx": [
            {"source_time": "00:05.500", "asset_id": catalog[0].asset_id, "volume": 0.7, "reason": "impact"},
        ],
        "overlays": [
            {"source_time": "00:06.000", "asset_id": catalog[1].asset_id, "mode": "broll", "duration": 1.5, "position": "Center", "scale": 1.0, "opacity": 1.0, "reason": "visual proof"},
        ],
        "settings": {
            "layout_mode": "Smart Center",
            "caption_style": "Bold Shorts",
            "caption_position": "Bottom",
            "caption_font": "Arial",
            "caption_font_size": 54,
            "caption_highlight_words": True,
            "audio_enhancement": "Normal",
            "source_volume": 1.0,
        },
    }
    original = ShortsRenderConfig(source_duration=10, end_time=10)
    updated, counts = import_automated_plan(
        original,
        json.dumps(plan),
        catalog,
        tmp_path / "generated captions",
    )
    assert updated.duration == 5.0
    assert updated.caption_cues[0].start_time == pytest.approx(0.2)
    assert updated.effects[0].start_time == pytest.approx(2.2)
    assert updated.sfx_events[0].start_time == pytest.approx(2.5)
    assert updated.overlays[0].start_time == pytest.approx(3.0)
    assert updated.overlays[0].kind == "broll"
    assert Path(updated.captions.file_path).is_file()
    assert counts.keep_segments == 2 and counts.output_duration == 5.0
    assert updated.source_rights_confirmed is False
    assert updated.asset_rights_confirmed is False
    assert updated.reviewed_before_upload is False


def test_automated_plan_rejects_events_inside_removed_footage(tmp_path: Path) -> None:
    plan = {
        "schema_version": 1,
        "keep_segments": [{"source_start": 0, "source_end": 2}],
        "effects": [{"source_time": 3, "effect_type": "Punch Zoom"}],
    }
    with pytest.raises(PastedPlanError, match="removed"):
        import_automated_plan(
            ShortsRenderConfig(source_duration=5, end_time=5),
            json.dumps(plan),
            [],
            tmp_path,
        )


def test_automated_analysis_template_never_exposes_local_paths(tmp_path: Path) -> None:
    asset = _asset(tmp_path, "broll", "Product Demo", "private-demo.mp4")
    prompt = automated_analysis_template([asset])
    assert asset.asset_id in prompt
    assert "Product Demo" in prompt
    assert str(tmp_path) not in prompt
    assert "Return ONLY one valid JSON" in prompt
    assert "monetization approval" in prompt
