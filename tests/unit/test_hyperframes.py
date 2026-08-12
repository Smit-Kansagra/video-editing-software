"""Unit coverage for the HyperFrames CLI integration."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from personal_video_editor.services.hyperframes import (
    HyperFramesEnvironment,
    default_render_path,
    init_args,
    node_major,
    process_command,
    render_args,
    studio_url,
    validate_project,
)
from personal_video_editor.shorts.automation_plan import automated_analysis_template
from personal_video_editor.shorts.config import ShortsRenderConfig
from personal_video_editor.ui.ai_edit_dialog import AIAutoEditDialog
from personal_video_editor.ui.hyperframes_dialog import HyperFramesDialog


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_node_major_parses_supported_version() -> None:
    assert node_major("v24.18.0\n") == 24
    assert node_major("not a version") is None


def test_project_validation_requires_composition_marker(tmp_path: Path) -> None:
    assert validate_project(tmp_path) == ["The folder does not contain index.html."]
    (tmp_path / "index.html").write_text("<html></html>", encoding="utf-8")
    assert validate_project(tmp_path) == [
        "index.html does not declare a data-composition-id."
    ]
    (tmp_path / "index.html").write_text(
        '<div data-composition-id="main"></div>', encoding="utf-8"
    )
    assert validate_project(tmp_path) == []


def test_init_and_render_commands_are_argument_lists(tmp_path: Path) -> None:
    project = tmp_path / "promo"
    assert init_args(project, "product-promo") == [
        "hyperframes",
        "init",
        str(project),
        "--example",
        "product-promo",
        "--non-interactive",
    ]
    output = project / "renders" / "promo.webm"
    command = render_args(output, quality="high", fps=60, output_format="webm")
    assert command[:2] == ["hyperframes", "render"]
    assert command[command.index("--output") + 1] == str(output)
    assert command[-1] == "--strict"


def test_invalid_render_options_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="quality"):
        render_args(tmp_path / "out.mp4", quality="ultra")
    with pytest.raises(ValueError, match="frame rate"):
        render_args(tmp_path / "out.mp4", fps=25)
    with pytest.raises(ValueError, match="format"):
        render_args(tmp_path / "out.mov", output_format="mov")


def test_output_and_studio_paths_follow_cli_contract(tmp_path: Path) -> None:
    project = tmp_path / "launch-promo"
    assert default_render_path(project) == project / "renders" / "launch-promo.mp4"
    assert studio_url(project, 3017) == (
        "http://localhost:3017/#project/launch-promo"
    )


def test_process_command_adds_noninteractive_npx_confirmation() -> None:
    environment = HyperFramesEnvironment(node="node", npx="npx")
    program, arguments = process_command(environment, ["hyperframes", "lint"])
    assert program == "npx"
    assert arguments == ["--yes", "hyperframes", "lint"]


def test_ai_auto_edit_embeds_hyperframes_as_a_regular_tab(app: QApplication) -> None:
    dialog = AIAutoEditDialog([], ShortsRenderConfig(source_duration=10, end_time=10))
    assert dialog.tabs.count() == 2
    assert dialog.tabs.tabText(1) == "HYPERFRAMES MOTION GRAPHICS"
    assert isinstance(dialog.hyperframes, HyperFramesDialog)
    assert dialog.hyperframes._embedded is True
    assert dialog.hyperframes.isWindow() is False
    assert [
        dialog.hyperframes.import_combo.itemData(index)
        for index in range(dialog.hyperframes.import_combo.count())
    ] == ["ai-broll", "ai-overlay"]


def test_rendered_hyperframes_clip_joins_ai_plan_asset_allowlist(
    app: QApplication,
    tmp_path: Path,
    monkeypatch,
) -> None:
    rendered = tmp_path / "motion title.mp4"
    rendered.write_bytes(b"rendered")
    catalog = []
    dialog = AIAutoEditDialog(catalog, ShortsRenderConfig(source_duration=10, end_time=10))
    monkeypatch.setattr(QMessageBox, "information", lambda *_args, **_kwargs: None)
    dialog._hyperframes_clip_ready(str(rendered), "ai-broll")
    assert len(catalog) == 1
    assert catalog[0].kind == "broll"
    assert catalog[0].name == "HyperFrames motion title"
    prompt = automated_analysis_template(catalog)
    assert catalog[0].asset_id in prompt
    assert str(tmp_path) not in prompt
