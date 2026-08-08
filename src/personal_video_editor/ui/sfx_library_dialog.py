"""SFX mapping dialog: map SFX categories to local audio files."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFileDialog,
    QScrollArea,
    QWidget,
    QLineEdit,
    QMessageBox,
)

from personal_video_editor.services.asset_library import AssetLibrary


class SfxLibraryDialog(QDialog):
    """Dialog that lets the user assign a local audio file to each SFX category."""

    def __init__(self, library: AssetLibrary, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._library = library
        self.setWindowTitle("SFX Library")
        self.resize(560, 460)
        self._rows: dict[str, QLineEdit] = {}
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)

        header = QLabel("Map SFX categories to local audio files")
        header.setStyleSheet("font-size: 13pt; font-weight: bold; color: #E6EDF3;")
        layout.addWidget(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        content_layout = QVBoxLayout(content)

        for category in AssetLibrary.DEFAULT_CATEGORIES:
            row = QHBoxLayout()
            label = QLabel(category)
            label.setFixedWidth(180)
            label.setStyleSheet("color: #BC8CFF; font-weight: 500;")
            edit = QLineEdit()
            mapped = self._library.get_mapping(category)
            if mapped:
                edit.setText(str(mapped))
            edit.setPlaceholderText("No file mapped")
            edit.setReadOnly(True)
            browse = QPushButton("Browse...")
            browse.clicked.connect(lambda _=False, cat=category, e=edit: self._browse(cat, e))
            clear = QPushButton("Clear")
            clear.clicked.connect(lambda _=False, cat=category, e=edit: self._clear(cat, e))

            row.addWidget(label)
            row.addWidget(edit, stretch=1)
            row.addWidget(browse)
            row.addWidget(clear)
            content_layout.addLayout(row)
            self._rows[category] = edit

        content_layout.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll, stretch=1)

        buttons = QHBoxLayout()
        save_btn = QPushButton("Save")
        save_btn.setObjectName("primaryButton")
        save_btn.clicked.connect(self._save)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.reject)
        buttons.addStretch()
        buttons.addWidget(save_btn)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)

    def _browse(self, category: str, edit: QLineEdit) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, f"Choose SFX for {category}", "", "Audio Files (*.mp3 *.wav *.ogg *.m4a *.flac)"
        )
        if path:
            edit.setText(path)

    def _clear(self, category: str, edit: QLineEdit) -> None:
        edit.clear()
        self._library.set_mapping(category, None)

    def _save(self) -> None:
        for category, edit in self._rows.items():
            text = edit.text().strip()
            if text:
                path = Path(text)
                if not path.exists():
                    QMessageBox.warning(
                        self, "Missing File", f"File does not exist: {text}"
                    )
                    return
                self._library.set_mapping(category, text)
            else:
                self._library.set_mapping(category, None)
        self._library.save()
        self.accept()
