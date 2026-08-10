"""Regression tests for mapped sound-effect overlays in full renders."""

from pathlib import Path
from unittest.mock import patch

import pytest

from personal_video_editor.ffmpeg.command_builder import build_render_command
from personal_video_editor.models.edit_operation import AudioEffect, EditOperation
from personal_video_editor.models.project import ExportSettings


def _operation(*, enabled: bool = True, volume: float = 1.0) -> EditOperation:
    return EditOperation(
        id="sfx-op",
        enabled=enabled,
        start_ms=1500,
        end_ms=3500,
        audio_effects=[
            AudioEffect(effect_type="Impact Hit", parameters={"volume": volume})
        ],
    )


def _command(operation: EditOperation, mappings: dict[str, str]):
    return build_render_command(
        Path("ffmpeg"),
        Path("source.mp4"),
        Path("output.mp4"),
        [operation],
        ExportSettings(),
        source_w=320,
        source_h=240,
        duration_ms=5000,
        sfx_mappings=mappings,
    )


def test_mapped_sfx_is_timed_and_mixed():
    sfx = Path("impact.wav")
    with patch.object(Path, "is_file", return_value=True):
        cmd = _command(_operation(volume=0.4), {"Impact Hit": str(sfx)})
    graph = cmd[cmd.index("-filter_complex") + 1]

    assert str(sfx) in cmd
    assert "[1:a]atrim=start=0:duration=2.000" in graph
    assert "volume=0.400" in graph
    assert "adelay=1500:all=1[sfx1]" in graph
    assert "[aout][sfx1]amix=inputs=2:normalize=0:duration=first[audiofinal]" in graph
    assert cmd[cmd.index("-map", cmd.index("-map") + 1) + 1] == "[audiofinal]"


def test_missing_sfx_mapping_stops_render_with_actionable_message():
    with pytest.raises(ValueError, match=r"Missing SFX file mapping.*Impact Hit.*SFX Library"):
        _command(_operation(), {})


def test_disabled_sfx_does_not_require_mapping():
    cmd = _command(_operation(enabled=False), {})

    assert "[audiofinal]" not in cmd
    assert "impact.wav" not in cmd
