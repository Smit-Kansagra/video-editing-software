"""Export settings dialog."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QComboBox,
    QSpinBox,
    QCheckBox,
    QPushButton,
    QFileDialog,
    QLineEdit,
    QMessageBox,
)

from personal_video_editor.models.project import ExportSettings
from personal_video_editor.services.export_manager import (
    ExportPresets,
    default_output_path,
    validate_export,
)


class ExportDialog(QDialog):
    """Configure export settings and the destination path."""

    def __init__(
        self, settings: ExportSettings, source: Path | None = None, parent=None
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._source = source
        self.setWindowTitle("Export Video")
        self.setMinimumWidth(440)
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)

        # Resolution
        res_row = QHBoxLayout()
        res_row.addWidget(QLabel("Resolution:"))
        self.res_combo = QComboBox()
        self.res_combo.addItems(list(ExportPresets.PRESETS.keys()))
        if self._settings.resolution in ExportPresets.PRESETS:
            self.res_combo.setCurrentText(self._settings.resolution)
        res_row.addWidget(self.res_combo, stretch=1)
        layout.addLayout(res_row)

        # CRF
        crf_row = QHBoxLayout()
        crf_row.addWidget(QLabel("CRF (quality):"))
        self.crf_spin = QSpinBox()
        self.crf_spin.setRange(0, 51)
        self.crf_spin.setValue(self._settings.crf)
        crf_row.addWidget(self.crf_spin, stretch=1)
        layout.addLayout(crf_row)

        # Audio bitrate
        ab_row = QHBoxLayout()
        ab_row.addWidget(QLabel("Audio bitrate:"))
        self.abr_combo = QComboBox()
        self.abr_combo.addItems(["128k", "192k", "256k", "320k"])
        self.abr_combo.setCurrentText(self._settings.audio_bitrate)
        ab_row.addWidget(self.abr_combo, stretch=1)
        layout.addLayout(ab_row)

        # Hardware acceleration
        self.hw_check = QCheckBox("Hardware acceleration (NVENC)")
        self.hw_check.setChecked(self._settings.hardware_acceleration)
        layout.addWidget(self.hw_check)

        layout.addSpacing(8)

        # Output path
        out_row = QHBoxLayout()
        out_row.addWidget(QLabel("Output:"))
        self.out_edit = QLineEdit()
        self.out_edit.setText(
            str(default_output_path(self._source))
            if self._source
            else ""
        )
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse)
        out_row.addWidget(self.out_edit, stretch=1)
        out_row.addWidget(browse)
        layout.addLayout(out_row)

        # Buttons
        buttons = QHBoxLayout()
        ok_btn = QPushButton("Export")
        ok_btn.setObjectName("primaryButton")
        ok_btn.clicked.connect(self._on_export)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        buttons.addStretch()
        buttons.addWidget(ok_btn)
        buttons.addWidget(cancel_btn)
        layout.addLayout(buttons)

    def _browse(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Edited Video", self.out_edit.text() or "", "MP4 Video (*.mp4)"
        )
        if path:
            self.out_edit.setText(path)

    def _on_export(self) -> None:
        output = Path(self.out_edit.text().strip())
        self._settings.resolution = self.res_combo.currentText()
        self._settings.crf = self.crf_spin.value()
        self._settings.audio_bitrate = self.abr_combo.currentText()
        self._settings.hardware_acceleration = self.hw_check.isChecked()
        problems = validate_export(self._settings, output)
        if problems:
            QMessageBox.warning(self, "Invalid Export", "\n".join(problems))
            return
        self.output_path = output
        self.accept()
