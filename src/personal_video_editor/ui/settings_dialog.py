"""Application settings dialog."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QComboBox,
    QCheckBox,
    QPushButton,
)

from personal_video_editor.models.project import ProjectSettings


class SettingsDialog(QDialog):
    """Edit application-level project settings."""

    def __init__(self, settings: ProjectSettings, parent=None) -> None:
        super().__init__(parent)
        self._settings = settings
        self.setWindowTitle("Settings")
        self.setMinimumWidth(420)
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)

        # Proxy
        self.proxy_check = QCheckBox("Enable proxy generation for playback")
        self.proxy_check.setChecked(self._settings.proxy_enabled)
        layout.addWidget(self.proxy_check)

        proxy_q_row = QHBoxLayout()
        proxy_q_row.addWidget(QLabel("Proxy quality:"))
        self.proxy_q_combo = QComboBox()
        self.proxy_q_combo.addItems(["720p", "480p", "360p"])
        self.proxy_q_combo.setCurrentText(self._settings.proxy_quality)
        proxy_q_row.addWidget(self.proxy_q_combo, stretch=1)
        layout.addLayout(proxy_q_row)

        # Duration preservation strategy
        strat_row = QHBoxLayout()
        strat_row.addWidget(QLabel("Duration preservation:"))
        self.strat_combo = QComboBox()
        self.strat_combo.addItems(["remap", "adjacent"])
        self.strat_combo.setCurrentText(self._settings.duration_preservation_strategy)
        strat_row.addWidget(self.strat_combo, stretch=1)
        layout.addLayout(strat_row)

        # Theme
        theme_row = QHBoxLayout()
        theme_row.addWidget(QLabel("Theme:"))
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["dark", "light"])
        self.theme_combo.setCurrentText(self._settings.theme)
        theme_row.addWidget(self.theme_combo, stretch=1)
        layout.addLayout(theme_row)

        layout.addStretch()

        buttons = QHBoxLayout()
        save_btn = QPushButton("Save")
        save_btn.setObjectName("primaryButton")
        save_btn.clicked.connect(self._save)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        buttons.addStretch()
        buttons.addWidget(save_btn)
        buttons.addWidget(cancel_btn)
        layout.addLayout(buttons)

    def _save(self) -> None:
        self._settings.proxy_enabled = self.proxy_check.isChecked()
        self._settings.proxy_quality = self.proxy_q_combo.currentText()
        self._settings.duration_preservation_strategy = self.strat_combo.currentText()
        self._settings.theme = self.theme_combo.currentText()
        self.accept()
