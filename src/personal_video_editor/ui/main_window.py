"""MainWindow implementation for Personal AI Video Editor."""

from pathlib import Path

from PySide6.QtCore import Qt, QSettings, QUrl
from PySide6.QtGui import QAction, QKeySequence, QDesktopServices
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import (
    QMainWindow,
    QSplitter,
    QMenuBar,
    QStatusBar,
    QFileDialog,
    QMessageBox,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFrame,
    QButtonGroup,
    QStackedWidget,
)

from personal_video_editor.ffmpeg.discovery import find_ffmpeg_binaries
from personal_video_editor.parser.edit_plan_parser import (
    card_dict_to_edit_operation,
    to_card_dict,
)
from personal_video_editor.services.timeline_migration import (
    migrate_operations_to_timeline,
    timeline_ui_data,
)
from personal_video_editor.utils.time_utils import format_ms
from personal_video_editor.services.asset_library import AssetLibrary
from personal_video_editor.services.export_manager import default_output_path
from personal_video_editor.services.project_manager import ProjectManager
from personal_video_editor.services.preview_manager import PreviewManager
from personal_video_editor.services.preview_playback_engine import PreviewPlaybackEngine
from personal_video_editor.ui.video_panel import VideoPanel
from personal_video_editor.ui.edit_plan_panel import EditPlanPanel
from personal_video_editor.ui.export_dialog import ExportDialog
from personal_video_editor.ui.settings_dialog import SettingsDialog
from personal_video_editor.ui.sfx_library_dialog import SfxLibraryDialog
from personal_video_editor.ui.shorts_page import ShortsPage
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

        self._playback_engine: PreviewPlaybackEngine | None = None

        self._init_ui()
        self._load_settings()
        self._connect_signals()

    def _init_ui(self) -> None:
        self.setWindowTitle("Cutline — Video Editor")
        self.setMinimumSize(1180, 760)
        self.resize(1480, 900)

        root = QWidget()
        root.setObjectName("editorRoot")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        workspace_bar = QFrame()
        workspace_bar.setObjectName("workspaceBar")
        workspace_layout = QHBoxLayout(workspace_bar)
        workspace_layout.setContentsMargins(14, 0, 12, 0)
        workspace_layout.setSpacing(2)
        brand = QLabel("CL")
        brand.setObjectName("brandMark")
        brand.setFixedSize(30, 30)
        workspace_layout.addWidget(brand)
        project_title = QLabel("  Untitled Project")
        project_title.setObjectName("projectTitle")
        workspace_layout.addWidget(project_title)
        workspace_layout.addStretch()
        self.workspace_group = QButtonGroup(self)
        self.workspace_group.setExclusive(True)
        self.editor_workspace_btn = QPushButton("EDITOR")
        self.editor_workspace_btn.setObjectName("workspaceTab")
        self.editor_workspace_btn.setCheckable(True)
        self.editor_workspace_btn.setChecked(True)
        self.editor_workspace_btn.setToolTip("Open the normal full video editor")
        self.shorts_workspace_btn = QPushButton("SHORTS STUDIO")
        self.shorts_workspace_btn.setObjectName("shortsWorkspaceTab")
        self.shorts_workspace_btn.setCheckable(True)
        self.shorts_workspace_btn.setToolTip("Open the dedicated 9:16 Shorts editing workspace")
        self.workspace_group.addButton(self.editor_workspace_btn, 0)
        self.workspace_group.addButton(self.shorts_workspace_btn, 1)
        workspace_layout.addWidget(self.editor_workspace_btn)
        workspace_layout.addWidget(self.shorts_workspace_btn)
        sfx_nav = QPushButton("SFX LIBRARY")
        sfx_nav.setObjectName("workspaceTab")
        sfx_nav.clicked.connect(self.on_sfx_library)
        settings_nav = QPushButton("SETTINGS")
        settings_nav.setObjectName("workspaceTab")
        settings_nav.clicked.connect(self.on_settings)
        workspace_layout.addWidget(sfx_nav)
        workspace_layout.addWidget(settings_nav)
        workspace_layout.addStretch()
        self.quick_export_btn = QPushButton("Quick Export")
        self.quick_export_btn.setObjectName("quickExportButton")
        workspace_layout.addWidget(self.quick_export_btn)
        root_layout.addWidget(workspace_bar)

        content = QWidget()
        content_layout = QHBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        tool_rail = QFrame()
        tool_rail.setObjectName("toolRail")
        tool_layout = QVBoxLayout(tool_rail)
        tool_layout.setContentsMargins(5, 10, 5, 8)
        tool_layout.setSpacing(5)
        self.tool_group = QButtonGroup(self)
        for index, (label, tip) in enumerate((("V", "Selection tool (V)"), ("C", "Razor tool (C)"), ("T", "Type tool (T)"), ("H", "Hand tool (H)"), ("Z", "Zoom tool (Z)"))):
            button = QPushButton(label)
            button.setObjectName("toolButton")
            button.setCheckable(True)
            button.setChecked(index == 0)
            button.setToolTip(tip)
            button.setFixedSize(34, 34)
            self.tool_group.addButton(button)
            tool_layout.addWidget(button)
        tool_layout.addStretch()
        media_btn = QPushButton("+")
        media_btn.setObjectName("toolButton")
        media_btn.setToolTip("Import media (Ctrl+I)")
        media_btn.setFixedSize(34, 34)
        media_btn.clicked.connect(self.on_import_video)
        tool_layout.addWidget(media_btn)
        content_layout.addWidget(tool_rail)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setObjectName("mainSplitter")
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(2)

        self.video_panel = VideoPanel(self)
        self.edit_panel = EditPlanPanel(self)

        self.splitter.addWidget(self.video_panel)
        self.splitter.addWidget(self.edit_panel)
        self.splitter.setStretchFactor(0, 4)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([1080, 360])
        content_layout.addWidget(self.splitter, 1)
        self.workspace_stack = QStackedWidget()
        self.editor_workspace = content
        self.shorts_page = ShortsPage(
            self.ffmpeg_path, self.ffprobe_path, self.asset_library, self
        )
        self.shorts_page.status_changed.connect(self.set_status)
        self.shorts_page.config_changed.connect(self._on_shorts_config_changed)
        self.workspace_stack.addWidget(self.editor_workspace)
        self.workspace_stack.addWidget(self.shorts_page)
        self.workspace_group.idClicked.connect(self._switch_workspace)
        root_layout.addWidget(self.workspace_stack, 1)
        self.setCentralWidget(root)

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
        view_menu.addAction(self._act("Open &Shorts Studio", lambda: self._switch_workspace(1), QKeySequence("Ctrl+Shift+S")))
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
        self.quick_export_btn.clicked.connect(self.on_export)
        # Edit panel
        self.edit_panel.save_project_btn.clicked.connect(self.on_save_project)
        self.edit_panel.load_project_btn.clicked.connect(self.on_open_project)
        self.edit_panel.implement_all_btn.clicked.connect(self.on_implement_all_edits)
        self.edit_panel.implement_selected_btn.clicked.connect(self.on_implement_selected_edits)
        self.edit_panel.parse_completed.connect(self.on_plan_parsed)
        self.edit_panel.operation_preview_clicked.connect(self.on_preview_operation)

        # Keep the canonical model in lock-step with every card-level change so
        # the renderer always consumes exactly what the user sees in the panel.
        self.edit_panel.operation_toggled.connect(self._on_operation_changed)
        self.edit_panel.operation_deleted.connect(self._on_operation_changed)
        self.edit_panel.operation_duplicated.connect(self._on_operation_changed)
        self.edit_panel.operation_edit_clicked.connect(self._on_operation_changed)

        # Video panel
        self.video_panel.video_dropped.connect(self._load_video)
        self.video_panel.playback_error.connect(self._on_playback_error)
        self.video_panel.cancel_button.clicked.connect(self.on_cancel_render)
        self.video_panel.render_again_button.clicked.connect(self.on_implement_all_edits)
        self.video_panel.download_button.clicked.connect(self.on_download)
        self.video_panel.open_folder_button.clicked.connect(self.on_open_export_folder)
        self.video_panel.position_changed.connect(self.video_panel.timeline.set_playhead)
        self.video_panel.seek_requested.connect(self._render_software_preview)
        self.video_panel.playback_state_changed.connect(self._on_preview_playback_state)
        self.video_panel.timeline.playhead_moved.connect(self._on_timeline_seek)
        self.video_panel.timeline.range_changed.connect(self._on_operation_range_changed)

    def _switch_workspace(self, workspace_id: int) -> None:
        """Switch between the normal editor and dedicated Shorts Studio."""
        workspace_id = 1 if workspace_id == 1 else 0
        self.workspace_stack.setCurrentIndex(workspace_id)
        button = self.workspace_group.button(workspace_id)
        if button is not None:
            button.setChecked(True)
        self.quick_export_btn.setVisible(workspace_id == 0)
        self.set_status("Shorts Studio ready" if workspace_id else "Editor workspace ready")

    def _on_shorts_config_changed(self, config) -> None:
        self.project_manager.project.shorts_config = config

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
        # v2 uses the wider program-monitor / compact inspector composition.
        # A separate key prevents a legacy 50/50 layout from overriding it.
        splitter_state = settings.value("splitter_state_editor_v1")
        if splitter_state is not None:
            self.splitter.restoreState(splitter_state)
        else:
            self.splitter.setSizes([1040, 400])

    def closeEvent(self, event) -> None:
        settings = QSettings("PersonalVideoEditor", "MainWindow")
        settings.setValue("geometry", self.saveGeometry())
        settings.setValue("splitter_state_editor_v1", self.splitter.saveState())
        try:
            self.project_manager.project.shorts_config = self.shorts_page.to_config()
        except ValueError:
            # Preserve the last valid Shorts configuration when an unfinished
            # trim is on screen during shutdown.
            pass
        self.project_manager.autosave()
        self.shorts_page.shutdown()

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

        if self._playback_engine is not None and self._playback_engine.isRunning():
            self._playback_engine.shutdown()
            self._playback_engine.wait(3000)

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
        # The panel has already stored the parsed cards in operations_list;
        # rebuild all model/timeline/project state from that single source.
        self._sync_panel_state_to_project()
        self.set_status(f"Parsed {len(card_dicts)} edit(s)")

    # ── Project save/load ───────────────────────────────────────────────
    def on_new_project(self) -> None:
        self.project_manager.new_project()
        self.project_path = ""
        self.video_path = ""
        self.edit_panel.clear_cards()
        self.video_panel.clear_video_source()
        self.video_panel.timeline.set_operations([])
        self.shorts_page.set_config(self.project_manager.project.shorts_config)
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
            self.shorts_page.set_config(project.shorts_config)
            if project.timeline.tracks:
                self.video_panel.timeline.set_tracks(timeline_ui_data(project.timeline))
            else:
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
            self.project_manager.project.shorts_config = self.shorts_page.to_config()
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

    def _sync_panel_state_to_project(self) -> None:
        """Rebuild model, timeline, and project state from the canonical panel list.

        The EditPlanPanel.operations_list is the single source of truth for what
        the user sees (cards + timeline + enabled/disabled state). Converting it
        into EditOperation models (rather than re-parsing the raw text) guarantees
        the renderer consumes exactly the visible edit plan.
        """
        card_dicts = list(self.edit_panel.operations_list)
        self._card_models = [card_dict_to_edit_operation(c) for c in card_dicts]
        self.video_panel.timeline.set_operations(card_dicts)
        self.project_manager.project.operations = self._card_models
        self.project_manager.project.sfx_mappings = self.asset_library.mappings()
        # Keep the multi-track timeline in sync with the canonical panel state.
        self.project_manager.project.timeline = migrate_operations_to_timeline(
            self._card_models, self.project_manager.project.video_metadata.duration_ms
        )
        if self._playback_engine is not None:
            self._playback_engine.operations = self._card_models

    def _sync_operations_from_panel(self) -> None:
        """Backwards-compatible alias: sync the canonical panel state to the model."""
        self._sync_panel_state_to_project()

    def _on_operation_changed(self, *_args) -> None:
        """Card-level change (toggle/delete/duplicate/edit): refresh model state."""
        self._sync_panel_state_to_project()

    def _on_operation_range_changed(self, op_id: str, start_ms: int, end_ms: int) -> None:
        """A timeline range was dragged: push the new range back into the panel list."""
        for card in self.edit_panel.operations_list:
            if card.get("id") == op_id:
                card["start"] = format_ms(start_ms)
                card["end"] = format_ms(end_ms)
                break
        self._sync_panel_state_to_project()

    # ── SFX / Settings / Export dialogs ─────────────────────────────────
    def on_sfx_library(self) -> None:
        if SfxLibraryDialog(self.asset_library, self).exec():
            self.project_manager.project.sfx_mappings = self.asset_library.mappings()
            self.set_status("SFX Library mappings saved.", 4000)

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
        # Always sync from the panel so the renderer matches the visible plan,
        # even if _card_models already has content (it may be stale).
        self._sync_operations_from_panel()
        self._log_render_plan()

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
            sfx_mappings=self.asset_library.mappings(),
        )
        self._render_worker.progress.connect(self._on_render_progress)
        self._render_worker.stage.connect(self._on_render_stage)
        self._render_worker.log.connect(self._on_render_log)
        self._render_worker.finished_ok.connect(self._on_render_finished)
        self._render_worker.failed.connect(self._on_render_failed)
        self._render_worker.start()

    def _log_render_plan(self) -> None:
        """Debug: print the exact plan that will be handed to the renderer."""
        enabled = [op for op in self._card_models if op.enabled]
        disabled = [op for op in self._card_models if not op.enabled]
        print("RENDER PLAN VALIDATION")
        print(f"Visible operations: {len(self.edit_panel.operations_list)}")
        print(f"Enabled operations: {len(enabled)}")
        print(f"Disabled operations: {len(disabled)}")
        print("Operations sent to renderer:")
        for i, op in enumerate(enabled, 1):
            name = op.scene_label or op.id
            print(f"{i}. {name}")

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
        self._render_software_preview(ms)

    # ── Software preview (Phase 5) ────────────────────────────────────
    def _render_software_preview(self, ms: int) -> None:
        """Decode the source frame at 'ms', apply active effects, show the result.

        Falls back to the normal QVideoWidget when no effects are active at the
        timestamp (so plain footage still plays through the player).
        """
        if not self._ensure_playback_engine():
            return
        try:
            has_effects = self._playback_engine.has_effects_at(ms)
        except Exception:  # noqa: BLE001 - preview must never crash the UI
            return
        if not has_effects:
            self.video_panel.show_video_playback()
            return
        # The engine accepts one-shot requests while paused and drops stale
        # requests during rapid scrubbing, keeping the GUI responsive.
        self._playback_engine.request_frame(ms)

    # ── Effect playback (Phase 6) ────────────────────────────────────
    def _on_preview_frame_ready(self, _pos_ms: int, qimage) -> None:
        """Slot for the playback engine's ``(timestamp, QImage)`` signal."""
        # A paused seek may finish after playback has already resumed.  Never
        # let that stale still frame cover the live QVideoWidget, otherwise
        # audio continues while the picture appears frozen.
        if (
            qimage is not None
            and self.video_panel.player.playbackState()
            != QMediaPlayer.PlaybackState.PlayingState
        ):
            self.video_panel.show_processed_frame(qimage)

    def _ensure_playback_engine(self) -> bool:
        """Lazily create the effect-playback engine. True when ready."""
        if not self.video_path or not self.ffmpeg_path:
            return False
        if self._playback_engine is None:
            engine = PreviewPlaybackEngine(
                Path(self.ffmpeg_path),
                Path(self.video_path),
                self._card_models or [],
            )
            engine.frame_ready.connect(self._on_preview_frame_ready)
            self._playback_engine = engine
            self.video_panel.attach_preview_engine(engine)
            engine.start()
        else:
            self._playback_engine.operations = self._card_models or []
            source = Path(self.video_path)
            if not self._playback_engine.uses_source(source):
                self._playback_engine.set_source(source)
        return True

    def _on_preview_playback_state(self, is_playing: bool) -> None:
        """Keep playback fluid and reserve processed frames for paused seeks."""
        if not self._ensure_playback_engine():
            return
        if is_playing:
            # The native player owns moving playback.  Software effects are
            # still shown on paused seeks and in rendered exports, but must not
            # replace the video with a decode-bound still-image stream.
            self._playback_engine.pause()
            self.video_panel.set_preview_mode(False)
            self.video_panel.show_video_playback()
        else:
            self._playback_engine.pause()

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
