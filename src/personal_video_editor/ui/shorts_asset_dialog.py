"""Reusable Shorts asset manager dialog."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QListWidget,
    QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from personal_video_editor.shorts.assets import ASSET_CATEGORIES, ShortsAssetManager


class ShortsAssetDialog(QDialog):
    def __init__(self, manager: ShortsAssetManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Shorts Asset Manager")
        self.resize(680, 470)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("SHORTS ASSET MANAGER"))
        rights = QLabel("Only use music, video clips, stickers, fonts and sound effects that you own or have permission to use commercially.")
        rights.setWordWrap(True)
        rights.setStyleSheet("color: #D29922;")
        layout.addWidget(rights)
        row = QHBoxLayout()
        self.category = QComboBox()
        self.category.addItems(ASSET_CATEGORIES)
        self.category.currentTextChanged.connect(self.refresh)
        row.addWidget(QLabel("Category"))
        row.addWidget(self.category, 1)
        layout.addLayout(row)
        self.list_widget = QListWidget()
        layout.addWidget(self.list_widget, 1)
        buttons = QHBoxLayout()
        add = QPushButton("Add Asset")
        add.setObjectName("primaryButton")
        add.clicked.connect(self._add)
        remove = QPushButton("Remove from Library")
        remove.clicked.connect(self._remove)
        open_folder = QPushButton("Open Asset Folder")
        open_folder.clicked.connect(self._open_folder)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        for button in (add, remove, open_folder):
            buttons.addWidget(button)
        buttons.addStretch()
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.refresh()

    def refresh(self, *_args) -> None:
        self.list_widget.clear()
        self.list_widget.addItems(str(path) for path in self.manager.assets(self.category.currentText()))

    def _add(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Add Shorts Asset")
        if not path:
            return
        try:
            self.manager.add_asset(self.category.currentText(), Path(path))
            self.refresh()
        except OSError as exc:
            QMessageBox.warning(self, "Asset Could Not Be Added", str(exc))

    def _remove(self) -> None:
        item = self.list_widget.currentItem()
        if item is None:
            return
        self.manager.remove_from_library(self.category.currentText(), Path(item.text()))
        self.refresh()

    def _open_folder(self) -> None:
        directory = self.manager.category_dir(self.category.currentText())
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory)))
