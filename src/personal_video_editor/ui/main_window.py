"""MainWindow implementation for Personal AI Video Editor."""

from pathlib import Path

from PySide6.QtCore import Qt, QSettings, QUrl
from PySide6.QtGui import QAction, QKeySequence, QDesktopServices
from PySide6.QtWidgets import (
    QMainWindow,
    QSplitter,
    QMenuBar,
    QStatusBar,
    QFileDialog,
    QMessageBox,
    QWidget,
)

from personal_video_editor.ffmpeg.discovery import find_ffmpeg_binaries
from personal_video_editor.parser.edit_plan_parser import parse_edit_plan, to_card_dict
from personal_video_editor.services.asset_library import AssetLibrary
from personal_video_editor.services.export_manager import default_output_path
from personal_video_editor.services.project_manager import ProjectManager
from personal_video_editor.services.preview_manager import PreviewManager
from personal_video_editor.ui.video_panel import VideoPanel
from personal_video_editor.ui.edit_plan_panel import EditPlanPanel
from personal_video_editor.ui.export_dialog import ExportDialog
from personal_video_editor.ui.settings_dialog import SettingsDialog
from personal_video_editor.ui.sfx_library_dialog import SfxLibraryDialog
from personal_video_editor.workers.probe_worker import ProbeWorker
from personal_video_editor.workers.render_worker import RenderWorker
from personal_video_editor.workers.preview_worker import PreviewWorker
from personal_video_editor.workers.proxy_worker import ProxyWorker
from personal_video_editor.models.edit_operation import EditOperation


class MainWindow(QMainWindow):
    """The primary desktop window organizing video playback and edit plan list."""

    def __init__(self) -> None:
        super().__init__()
        self.video_path: str = ""
        self.project_path: str = ""
        self.last_output_path: Path | None = None

        self.project_manager = ProjectManager()
        self.asset_library = AssetLibrary()
        self.preview_manager = PreviewManager()

        self.ffmpeg_path, self.ffprobe_path = find_ffmpeg_binaries()

        self._probe_worker: ProbeWorker | None = None
        self._render_worker: RenderWorker | None = None
        self._preview_worker: PreviewWorker | None = None
        self._proxy_worker: ProxyWorker | None = None
        self._proxy_in_progress = False
        self._using_proxy = False
        self._loaded_source = ""
        self._card_models: list[EditOperation] = []

        self._init_ui()
        self._load_settings()
        self._connect_signals()

    def _init_ui(self) -> None:
        self.setWindowTitle("Personal AI Video Editor")
        self.setMinimumSize(1000, 700)

        # Central widget: horizontal splitter
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setObjectName("mainSplitter")

        self.video_panel = VideoPanel(self)
        self.edit_panel = EditPlanPanel(self)

        self.splitter.addWidget(self.video_panel)
        self.splitter.addWidget(self.edit_panel)
        self.setCentralWidget(self.splitter)

        self._create_menus()
        self._create_status_bar()
        self._update_ffmpeg_status()

    # ── Menus ───────────────────────────────────────────────────────────
    def _create_menus(self) -> None:
        menubar = self.menuBar()

        file_menu = menubar.addMenu("&File")
        file_menu.addAction(self._act("&New Project", self.on_new_project, QKeySequence.StandardKey.New))
        file_menu.addAction(self._act("&Open Project...", self.on_open_project, QKeySequence.StandardKey.Open))
        file_menu.addAction(self._act("&Save Project", self.on_save_project, QKeySequence.StandardKey.Save))
        file_menu.addAction(self._act("Save As...", self.on_save_project_as, QKeySequence.StandardKey.SaveAs))
        file_menu.addSeparator()
        file_menu.addAction(self._act("&Import Video...", self.on_import_video, QKeySequence("Ctrl+I")))
        file_menu.addAction(self._act("&Export Video...", self.on_export, QKeySequence("Ctrl+E")))
        file_menu.addSeparator()
        file_menu.addAction(self._act("&Exit", self.close, QKeySequence("Alt+F4")))

        edit_menu = menubar.addMenu("&Edit")
        edit_menu.addAction(self._act("&Undo", self.on_undo, QKeySequence.StandardKey.Undo))
        edit_menu.addAction(self._act("&Redo", self.on_redo, QKeySequence.StandardKey.Redo))
        edit_menu.addSeparator()
        edit_menu.addAction(self._act("&Settings...", self.on_settings))
        edit_menu.addAction(self._act("SFX &Library...", self.on_sfx_library))

        view_menu = menubar.addMenu("&View")
        view_menu.addAction(self._act("Toggle &Layout", self.toggle_layout, QKeySequence("Ctrl+L")))
        self.fullscreen_act = self._act("&Fullscreen", self.on_toggle_fullscreen, QKeySequence("F11"), checkable=True)
        view_menu.addAction(self.fullscreen_act)

        help_menu = menubar.addMenu("&Help")
        help_menu.addAction(self._act("&About", self.on_about))
        help_menu.addAction(self._act("&User Guide", self.on_user_guide, QKeySequence.StandardKey.HelpContents))

    def _act(self, text: str, slot, shortcut=None, checkable: bool = False) -> QAction:
        action = QAction(text, self)
        action.setCheckable(checkable)
        action.triggered.connect(slot)
        if shortcut is not None:
            action.setShortcut(shortcut)
        return action

    def _create_status_bar(self) -> None:
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.set_status("Ready")

    def _connect_signals(self) -> None:
        # Edit panel
        self.edit_panel.save_project_btn.clicked.connect(self.on_save_project)
        self.edit_panel.load_project_btn.clicked.connect(self.on_open_project)
        self.edit_panel.implement_all_btn.clicked.connect(self.on_implement_all_edits)
        self.edit_panel.implement_selected_btn.clicked.connect(self.on_implement_selected_edits)
        self.edit_panel.parse_completed.connect(self.on_plan_parsed)
        self.edit_panel.operation_preview_clicked.connect(self.on_preview_operation)

        # Video panel
        self.video_panel.video_dropped.connect(self._load_video)
        self.video_panel.playback_error.connect(self._on_playback_error)
        self.video_panel.cancel_button.clicked.connect(self.on_cancel_render)
        self.video_panel.render_again_button.clicked.connect(self.on_implement_all_edits)
        self.video_panel.download_button.clicked.connect(self.on_download)
        self.video_panel.open_folder_button.clicked.connect(self.on_open_export_folder)
        self.video_panel.position_changed.connect(self.video_panel.timeline.set_playhead)
        self.video_panel.timeline.playhead_moved.connect(self._on_timeline_seek)

    # ── Status / FFmpeg ─────────────────────────────────────────────────
    def set_status(self, message: str, timeout_ms: int = 5000) -> None:
        self.status_bar.showMessage(message, timeout_ms)

    def _update_ffmpeg_status(self) -> None:
        if self.ffmpeg_path and self.ffprobe_path:
            self.set_status("FFmpeg detected", 4000)
        else:
            self.set_status("FFmpeg not found — install it to render (winget install FFmpeg)", 8000)

    def _require_ffmpeg(self) -> bool:
        if not self.ffmpeg_path:
            QMessageBox.warning(
                self,
                "FFmpeg Not Found",
                "FFmpeg is required for rendering.\n\n"
                "Install it with:  winget install FFmpeg\n"
                "or download from https://ffmpeg.org and add it to your PATH, "
                "then restart the app.",
            )
            return False
        return True

    # ── Layout / settings persistence ───────────────────────────────────
    def toggle_layout(self) -> None:
        cur = self.splitter.orientation()
        self.splitter.setOrientation(
            Qt.Orientation.Vertical if cur == Qt.Orientation.Horizontal else Qt.Orientation.Horizontal
        )
        self.set_status("Layout toggled")

    def _load_settings(self) -> None:
        settings = QSettings("PersonalVideoEditor", "MainWindow")
        geometry = settings.value("geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)
        else:
            self.resize(1500, 900)
        splitter_state = settings.value("splitter_state")
        if splitter_state is not None:
            self.splitter.restoreState(splitter_state)
        else:
            self.splitter.setSizes([900, 600])

    def closeEvent(self, event) -> None:
        settings = QSettings("PersonalVideoEditor", "MainWindow")
        settings.setValue("geometry", self.saveGeometry())
        settings.setValue("splitter_state", self.splitter.saveState())
        self.project_manager.autosave()

        # Gracefully stop any running workers to avoid thread-destroyed warnings.
        for worker in (self._probe_worker, self._render_worker, self._preview_worker, self._proxy_worker):
            if worker is not None and worker.isRunning():
                cancel = getattr(worker, "cancel", None)
                if cancel is not None:
                    try:
                        cancel()
                    except Exception:  # noqa: BLE001
                        pass
                worker.wait(3000)

        super().closeEvent(event)

    # ── Video loading / probing ─────────────────────────────────────────
    def on_import_video(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Import Source Video", "", "Video Files (*.mp4 *.mkv *.avi *.mov *.wmv)"
        )
        if file_path:
            self._load_video(file_path)

    def _load_video(self, file_path: str) -> None:
        self.video_path = file_path
        self._loaded_source = file_path
        self._using_proxy = False
        self._proxy_in_progress = False
        self.video_panel.set_video_source(Path(file_path))
        self.project_manager.project.source_video_path = file_path
        self.edit_panel.set_actions_enabled(True)
        self.set_status(f"Imported video: {file_path}")
        self._probe_metadata()

    def _probe_metadata(self) -> None:
        if not self.ffprobe_path:
            self.set_status("ffprobe not found; metadata unavailable", 8000)
            return
        # Avoid overwriting a still-running probe (prevents "QThread destroyed while running").
        if self._probe_worker is not None and self._probe_worker.isRunning():
            self._probe_worker.wait(1000)
        self._probe_worker = ProbeWorker(Path(self.video_path))
        self._probe_worker.finished.connect(self._on_probe_finished)
        self._probe_worker.finished.connect(self._probe_worker.deleteLater)
        self._probe_worker.error.connect(self._on_probe_error)
        self._probe_worker.start()

    def _on_probe_finished(self, metadata) -> None:
        self.project_manager.project.video_metadata = metadata
        self.video_panel.timeline.set_duration(metadata.duration_ms)
        self.video_panel.file_info_label.setText(
            f"{Path(self.video_path).name} | {metadata.width}x{metadata.height} "
            f"@ {metadata.fps:.2f}fps | {metadata.duration_ms // 1000}s"
        )
        self.set_status(f"Metadata loaded: {metadata.width}x{metadata.height}")

    def _on_probe_error(self, message: str) -> None:
        self.set_status(f"Probe failed: {message}", 10000)

    # ── Playback proxy fallback ─────────────────────────────────────────
    def _on_playback_error(self, source: str, message: str) -> None:
        """Generate a playable proxy when the player can't open the source."""
        if self._using_proxy:
            self.set_status(f"Playback error: {message}", 8000)
            return
        if not self._require_ffmpeg():
            return
        if self._proxy_in_progress:
            return

        self._proxy_in_progress = True
        proxy_dir = Path.home() / ".personal_video_editor" / "proxies"
        proxy_dir.mkdir(parents=True, exist_ok=True)
        output = proxy_dir / (Path(source).stem + "_proxy.mp4")

        if output.exists():
            self._load_proxy(output)
            return

        self.set_status("Source not playable — generating compatible proxy...", 10000)
        self._proxy_worker = ProxyWorker(self.ffmpeg_path, Path(source), output)
        self._proxy_worker.proxy_ready.connect(lambda p: self._load_proxy(Path(p)))
        self._proxy_worker.failed.connect(self._on_proxy_failed)
        self._proxy_worker.finished.connect(self._proxy_worker.deleteLater)
        self._proxy_worker.start()

    def _load_proxy(self, proxy: Path) -> None:
        self._proxy_in_progress = False
        self._using_proxy = True
        self.video_panel.set_video_source(proxy)
        self.set_status(f"Loaded compatible proxy for playback: {proxy.name}", 8000)

    def _on_proxy_failed(self, message: str) -> None:
        self._proxy_in_progress = False
        QMessageBox.warning(
            self,
            "Playback Unavailable",
            "The video could not be played and a compatible proxy could not be "
            f"generated.\n\n{message}",
        )

    # ── Plan parsing → timeline ─────────────────────────────────────────
    def on_plan_parsed(self, card_dicts: list[dict]) -> None:
        text = self.edit_panel.get_edit_text()
        self._card_models = parse_edit_plan(text)
        self.video_panel.timeline.set_operations(card_dicts)
        self.project_manager.project.operations = self._card_models
        self.set_status(f"Parsed {len(card_dicts)} edit(s)")

    # ── Project save/load ───────────────────────────────────────────────
    def on_new_project(self) -> None:
        self.project_manager.new_project()
        self.project_path = ""
        self.video_path = ""
        self.edit_panel.clear_cards()
        self.video_panel.clear_video_source()
        self.video_panel.timeline.set_operations([])
        self.set_status("Created new editing project.")

    def on_open_project(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Open Project", "", "Project Files (*.json)"
        )
        if not file_path:
            return
        try:
            project = self.project_manager.load_project(Path(file_path))
            self.project_path = file_path
            card_dicts = [to_card_dict(op) for op in project.operations]
            self._card_models = project.operations
            self.edit_panel.populate_cards(card_dicts)
            self.video_panel.timeline.set_operations(card_dicts)
            if project.source_video_path and Path(project.source_video_path).exists():
                self._load_video(project.source_video_path)
            elif project.video_metadata.duration_ms:
                self.video_panel.timeline.set_duration(project.video_metadata.duration_ms)
            self.set_status(f"Loaded project: {file_path}")
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Load Failed", str(e))

    def on_save_project(self) -> None:
        if not self.project_path:
            self.on_save_project_as()
            return
        try:
            self._sync_operations_from_panel()
            self.project_manager.save_project(Path(self.project_path))
            self.set_status(f"Saved project: {self.project_path}")
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Save Failed", str(e))

    def on_save_project_as(self) -> None:
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save Project As", self.project_path or "", "Project Files (*.json)"
        )
        if not file_path:
            return
        self.project_path = file_path
        self.on_save_project()

    def _sync_operations_from_panel(self) -> None:
        """Re-parse current panel state into the project's operation list."""
        text = self.edit_panel.get_edit_text()
        if text.strip():
            self._card_models = parse_edit_plan(text)
        self.project_manager.project.operations = self._card_models

    # ── SFX / Settings / Export dialogs ─────────────────────────────────
    def on_sfx_library(self) -> None:
        SfxLibraryDialog(self.asset_library, self).exec()

    def on_settings(self) -> None:
        SettingsDialog(self.project_manager.project.settings, self).exec()

    def on_export(self) -> None:
        if not self.video_path:
            QMessageBox.warning(self, "No Video Loaded", "Please import a video first.")
            return
        dialog = ExportDialog(self.project_manager.project.export_settings, Path(self.video_path), self)
        if dialog.exec():
            self._render(dialog.output_path)

    # ── Rendering ───────────────────────────────────────────────────────
    def on_implement_all_edits(self) -> None:
        if not self.video_path:
            QMessageBox.warning(self, "No Video Loaded", "Please import a video first.")
            return
        self._sync_operations_from_panel()
        output = default_output_path(Path(self.video_path))
        self._render(output)

    def on_implement_selected_edits(self) -> None:
        self.set_status("Implement Selected: run 'Implement All' to render the full plan (selected-only rendering is applied on render).")
        self.on_implement_all_edits()

    def _render(self, output: Path) -> None:
        if not self._require_ffmpeg():
            return
        if not self._card_models:
            self._sync_operations_from_panel()

        meta = self.project_manager.project.video_metadata
        self.last_output_path = output

        self.video_panel.show_download_section(False)
        self.video_panel.show_progress_section(True)
        self.video_panel.progress_bar.setValue(0)
        self.video_panel.stage_label.setText("Starting render...")
        self.set_status("Rendering...")

        self._render_worker = RenderWorker(
            self.ffmpeg_path,
            Path(self.video_path),
            output,
            self._card_models,
            self.project_manager.project.export_settings,
            source_w=meta.width or 1920,
            source_h=meta.height or 1080,
            duration_ms=meta.duration_ms or None,
        )
        self._render_worker.progress.connect(self._on_render_progress)
        self._render_worker.stage.connect(self._on_render_stage)
        self._render_worker.log.connect(self._on_render_log)
        self._render_worker.finished_ok.connect(self._on_render_finished)
        self._render_worker.failed.connect(self._on_render_failed)
        self._render_worker.start()

    def _on_render_progress(self, value: float) -> None:
        self.video_panel.progress_bar.setValue(int(value * 100))

    def _on_render_stage(self, stage: str) -> None:
        self.video_panel.stage_label.setText(stage)

    def _on_render_log(self, line: str) -> None:
        self.set_status(line[-120:], 3000)

    def _on_render_finished(self, output: str) -> None:
        self.video_panel.show_progress_section(False)
        self.video_panel.show_download_section(True)
        self.video_panel.file_info_label.setText(f"Output File: {output}")
        self.last_output_path = Path(output)
        # Load the edited output into the player so the applied edits are
        # immediately visible (the source path is left unchanged so that
        # "Implement" keeps rendering from the original).
        output_path = Path(output)
        if output_path.exists():
            self.video_panel.set_video_source(output_path)
            self.video_panel.player.pause()
            self.video_panel.player.setPosition(0)
        self.set_status("Rendering completed — edited video loaded!", 10000)

    def _on_render_failed(self, message: str) -> None:
        self.video_panel.show_progress_section(False)
        QMessageBox.critical(self, "Render Failed", message)
        self.set_status("Render failed")

    def on_cancel_render(self) -> None:
        if self._render_worker is not None:
            self._render_worker.cancel()
            self._render_worker.wait(1000)
        self.video_panel.show_progress_section(False)
        self.set_status("Rendering cancelled.")

    # ── Download / open folder ──────────────────────────────────────────
    def on_download(self) -> None:
        if self.last_output_path is None or not self.last_output_path.exists():
            QMessageBox.warning(self, "No Output", "No rendered output is available yet.")
            return
        dest, _ = QFileDialog.getSaveFileName(
            self, "Download Edited Video", self.last_output_path.name, "MP4 Video (*.mp4)"
        )
        if not dest:
            return
        try:
            import shutil
            shutil.copyfile(self.last_output_path, dest)
            self.set_status(f"Saved to: {dest}", 10000)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Save Failed", str(e))

    def on_open_export_folder(self) -> None:
        if self.last_output_path is None:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.last_output_path.parent)))

    # ── Preview ─────────────────────────────────────────────────────────
    def on_preview_operation(self, op_id: str) -> None:
        if not self.video_path:
            QMessageBox.warning(self, "No Video Loaded", "Please import a video first.")
            return
        if not self._require_ffmpeg():
            return
        model = next((op for op in self._card_models if op.id == op_id), None)
        if model is None:
            self.set_status("Preview: operation not found")
            return
        self.set_status("Generating preview...")
        self._preview_worker = PreviewWorker(self.ffmpeg_path, Path(self.video_path), model, self.preview_manager)
        self._preview_worker.preview_ready.connect(self._on_preview_ready)
        self._preview_worker.failed.connect(self._on_preview_failed)
        self._preview_worker.start()

    def _on_preview_ready(self, path: str) -> None:
        self.video_panel.set_video_source(Path(path))
        self.video_panel.play_button.setText("▶")
        self.set_status(f"Preview ready: {path}", 8000)

    def _on_preview_failed(self, message: str) -> None:
        QMessageBox.warning(self, "Preview Failed", message)

    # ── Timeline sync ───────────────────────────────────────────────────
    def _on_timeline_seek(self, ms: int) -> None:
        self.video_panel.player.setPosition(ms)

    # ── Menu stubs ──────────────────────────────────────────────────────
    def on_undo(self) -> None:
        self.set_status("Undo action triggered (Stub)")

    def on_redo(self) -> None:
        self.set_status("Redo action triggered (Stub)")

    def on_toggle_fullscreen(self, checked: bool) -> None:
        if checked:
            self.showFullScreen()
        else:
            self.showNormal()

    def on_about(self) -> None:
        QMessageBox.about(
            self,
            "About Personal AI Video Editor",
            "<h3>Personal AI Video Editor</h3>"
            "<p>A local-first, timestamp-based desktop editing application.</p>"
            "<p>Parse editing plans, build FFmpeg filter graphs, and render "
            "complex visual effects and audio overlays deterministically.</p>",
        )

    def on_user_guide(self) -> None:
        QMessageBox.information(
            self,
            "User Guide",
            "Quick User Guide:\n\n"
            "1. File -> Import Video to load source media.\n"
            "2. Paste plain-text timestamp instructions (Hinglish/English mixed) "
            "in the edit plan area.\n"
            "3. Click Parse Edit Plan to review structured visual/audio segments.\n"
            "4. Click Implement All Edits to render, then Download to save.",
        )
