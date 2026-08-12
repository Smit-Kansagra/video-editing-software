"""One-paste ChatGPT director-plan dialog for Shorts Studio."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from personal_video_editor.shorts.asset_catalog import LocalAsset, local_asset
from personal_video_editor.shorts.automation_plan import automated_analysis_template
from personal_video_editor.shorts.config import ShortsRenderConfig
from personal_video_editor.ui.hyperframes_dialog import HyperFramesDialog


class AIAutoEditDialog(QDialog):
    """Collect one strict JSON edit plan created in ChatGPT on the web."""

    def __init__(
        self,
        catalog: list[LocalAsset],
        config: ShortsRenderConfig,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.catalog = catalog
        self.config = config
        self._export_after_apply = False
        self.setWindowTitle("AI Director - One-Paste Automated Edit")
        self.resize(980, 860)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        title = QLabel("ONE ANALYSIS → FULL AUTOMATED SHORT")
        title.setStyleSheet("font-size: 15pt; font-weight: 800; color: #D8C4FF;")
        layout.addWidget(title)

        self.tabs = QTabWidget()
        plan_tab = QWidget()
        automation_layout = QVBoxLayout(plan_tab)
        intro = QLabel(
            "Optional: create and render branded motion graphics in the HYPERFRAMES tab first. "
            "Then copy the analysis prompt, upload your complete raw video to ChatGPT on the web, "
            "and paste its JSON response here. The software builds cuts, captions, effects, SFX, "
            "B-roll, and HyperFrames graphics in one automated timeline."
        )
        intro.setWordWrap(True)
        automation_layout.addWidget(intro)

        template_row = QHBoxLayout()
        copy_template = QPushButton("COPY FULL-VIDEO ANALYSIS PROMPT")
        copy_template.setObjectName("primaryButton")
        copy_template.clicked.connect(self._copy_template)
        template_help = QLabel(
            "The prompt includes the exact JSON schema and only assets currently available on this computer."
        )
        template_help.setWordWrap(True)
        template_help.setStyleSheet("color: #8B949E;")
        template_row.addWidget(copy_template)
        template_row.addWidget(template_help, 1)
        automation_layout.addLayout(template_row)

        plan_group = QGroupBox("PASTE JSON DIRECTOR PLAN")
        plan_group_layout = QVBoxLayout(plan_group)
        self.plan_edit = QPlainTextEdit()
        self.plan_edit.setObjectName("automatedDirectorPlan")
        self.plan_edit.setPlaceholderText(
            '{"schema_version":1,"title":"My Short","keep_segments":[...],"captions":[...],...}'
        )
        self.plan_edit.setPlainText(self.config.pasted_automation_plan)
        plan_group_layout.addWidget(self.plan_edit)
        automation_layout.addWidget(plan_group, 1)

        self.assets_group = QGroupBox()
        assets_layout = QVBoxLayout(self.assets_group)
        self.asset_list = QListWidget()
        self.asset_list.setMaximumHeight(125)
        assets_layout.addWidget(self.asset_list)
        automation_layout.addWidget(self.assets_group)
        self._refresh_assets()

        warning = QLabel(
            "Monetization cannot be guaranteed by software. Copyright, commercial rights, watermark status, "
            "original contribution, and final human review must still be confirmed by you."
        )
        warning.setWordWrap(True)
        warning.setStyleSheet("color: #D29922;")
        automation_layout.addWidget(warning)

        self.tabs.addTab(plan_tab, "AUTOMATION PLAN")
        self.hyperframes = HyperFramesDialog(self, embedded=True)
        self.hyperframes.clip_ready.connect(self._hyperframes_clip_ready)
        self.tabs.addTab(self.hyperframes, "HYPERFRAMES MOTION GRAPHICS")
        layout.addWidget(self.tabs, 1)

        buttons = QHBoxLayout()
        apply_button = QPushButton("BUILD TIMELINE")
        apply_button.clicked.connect(self._apply)
        export_button = QPushButton("BUILD & EXPORT")
        export_button.setObjectName("accentGreenButton")
        export_button.clicked.connect(self._apply_and_export)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addStretch()
        buttons.addWidget(apply_button)
        buttons.addWidget(export_button)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)

    def _refresh_assets(self) -> None:
        self.assets_group.setTitle(f"ALLOW-LISTED LOCAL ASSETS ({len(self.catalog)})")
        self.asset_list.clear()
        for asset in self.catalog:
            suffix = " - full-screen" if asset.kind == "broll" else " - chroma key" if asset.chroma_key else ""
            self.asset_list.addItem(f"{asset.kind.upper()}: {asset.name} [{asset.asset_id}]{suffix}")
        if not self.catalog:
            self.asset_list.addItem(
                "No assets available. Cuts, captions, and effects still work; add B-roll/SFX assets for richer edits."
            )

    def _hyperframes_clip_ready(self, output: str, target: str) -> None:
        path = Path(output)
        kind = "sticker" if target == "ai-overlay" else "broll"
        try:
            asset = local_asset(kind, f"HyperFrames {path.stem}", path)
        except FileNotFoundError as exc:
            QMessageBox.warning(self, "HyperFrames Asset Missing", str(exc))
            return
        duplicate = next(
            (
                item for item in self.catalog
                if item.kind == asset.kind and Path(item.path).resolve() == path.resolve()
            ),
            None,
        )
        if duplicate is None:
            self.catalog.append(asset)
            self.catalog.sort(key=lambda item: (item.kind, item.name.casefold(), item.asset_id))
        else:
            asset = duplicate
        self._refresh_assets()
        self.tabs.setCurrentIndex(0)
        QMessageBox.information(
            self,
            "HyperFrames Added to AI Auto Edit",
            f"{path.name} is now allow-listed as {kind}. Copy the analysis prompt now so ChatGPT can place asset_id:\n{asset.asset_id}",
        )

    def _copy_template(self) -> None:
        QApplication.clipboard().setText(automated_analysis_template(self.catalog))

    def _apply(self) -> None:
        self._export_after_apply = False
        self.accept()

    def _apply_and_export(self) -> None:
        self._export_after_apply = True
        self.accept()

    def plan_text(self) -> str:
        return self.plan_edit.toPlainText().strip()

    def has_plan(self) -> bool:
        return bool(self.plan_text())

    def export_after_apply(self) -> bool:
        return self._export_after_apply

    def done(self, result: int) -> None:
        self.hyperframes.shutdown()
        super().done(result)
