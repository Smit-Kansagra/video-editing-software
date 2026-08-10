"""Video Player Panel implementation for Personal AI Video Editor."""

from pathlib import Path
from typing import Optional
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QFrame,
    QPushButton,
    QSlider,
    QComboBox,
    QProgressBar,
    QStackedLayout,
    QSplitter,
    QScrollBar,
)
from PySide6.QtCore import Qt, Signal, QUrl, QSize
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget

class VideoPanel(QWidget):
    """Left-hand panel displaying the video player, controls, and progress details."""
    
    video_dropped = Signal(str)
    position_changed = Signal(int)  # ms
    duration_changed = Signal(int)  # ms
    playback_state_changed = Signal(bool)  # is_playing
    playback_error = Signal(str, str)  # (source_path, error_message)
    seek_requested = Signal(int)  # ms - UI wants a software-processed preview frame

    def minimumSizeHint(self) -> QSize:
        """Keep the monitor usable without letting transport controls dominate the splitter."""
        return QSize(640, 560)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self._video_path: Optional[Path] = None
        self._preview_engine = None
        self._preview_mode = False
        
        # Initialize Qt Multimedia Player elements
        self.player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.player.setAudioOutput(self.audio_output)
        
        self._init_ui()
        self._connect_signals()

    def _init_ui(self) -> None:
        # Main layout of the panel
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(2, 2, 2, 0)
        main_layout.setSpacing(0)

        # Let the preview and its lower editing controls be resized without
        # affecting the right-hand edit-plan panel.
        self.video_splitter = QSplitter(Qt.Orientation.Vertical)
        self.video_splitter.setObjectName("videoPanelSplitter")
        self.video_splitter.setChildrenCollapsible(False)
        self.video_splitter.setHandleWidth(8)
        main_layout.addWidget(self.video_splitter, stretch=1)

        # 1. Program monitor
        monitor_panel = QWidget()
        monitor_layout = QVBoxLayout(monitor_panel)
        monitor_layout.setContentsMargins(0, 0, 0, 0)
        monitor_layout.setSpacing(0)
        monitor_header = QFrame()
        monitor_header.setObjectName("panelHeader")
        monitor_header_layout = QHBoxLayout(monitor_header)
        monitor_header_layout.setContentsMargins(12, 0, 8, 0)
        monitor_header_layout.addWidget(QLabel("PROGRAM MONITOR"))
        monitor_header_layout.addStretch()
        monitor_meta = QLabel("Sequence 01   •   Fit")
        monitor_meta.setObjectName("panelMeta")
        monitor_header_layout.addWidget(monitor_meta)
        monitor_layout.addWidget(monitor_header)

        self.video_container = QFrame()
        self.video_container.setObjectName("videoDisplayFrame")
        self.video_stack = QStackedLayout(self.video_container)

        # Placeholder Widget
        self.placeholder_widget = QWidget()
        placeholder_layout = QVBoxLayout(self.placeholder_widget)
        placeholder_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video_placeholder_label = QLabel("🎬\n\nDrop video here or use File → Import Video")
        self.video_placeholder_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video_placeholder_label.setObjectName("dropPlaceholder")
        placeholder_layout.addWidget(self.video_placeholder_label)
        self.video_stack.addWidget(self.placeholder_widget)

        # QVideoWidget
        self.video_widget = QVideoWidget()
        self.video_widget.setObjectName("videoWidget")
        self.video_stack.addWidget(self.video_widget)
        self.player.setVideoOutput(self.video_widget)

        # Software-processed preview frame (index 2). Shown on seek so the user
        # sees the exact frame the effect pipeline renders, matching export.
        self.preview_label = QLabel()
        self.preview_label.setObjectName("previewFrame")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setScaledContents(True)
        self.preview_label.setStyleSheet("background-color: #000000;")
        self.video_stack.addWidget(self.preview_label)

        # Show placeholder initially
        self.video_stack.setCurrentIndex(0)
        monitor_layout.addWidget(self.video_container, 1)
        self.video_splitter.addWidget(monitor_panel)

        self.lower_panel = QWidget()
        lower_layout = QVBoxLayout(self.lower_panel)
        lower_layout.setContentsMargins(0, 0, 0, 0)
        lower_layout.setSpacing(0)
        self.video_splitter.addWidget(self.lower_panel)
        self.video_splitter.setStretchFactor(0, 2)
        self.video_splitter.setStretchFactor(1, 1)
        self.video_splitter.setSizes([500, 320])

        # 2. Player Controls Bar
        controls_bar = QFrame()
        controls_bar.setObjectName("transportBar")
        controls_layout = QHBoxLayout(controls_bar)
        controls_layout.setContentsMargins(10, 5, 10, 5)
        controls_layout.setSpacing(6)

        self.play_button = QPushButton("▶")
        self.play_button.setToolTip("Play/Pause (Space)")
        self.play_button.setFixedWidth(40)

        self.stop_button = QPushButton("⏹")
        self.stop_button.setToolTip("Stop")
        self.stop_button.setFixedWidth(40)

        self.time_label = QLabel("00:00.000")
        self.time_label.setToolTip("Current Playback Position")
        self.time_label.setStyleSheet("font-family: Consolas, monospace; color: #8B949E;")

        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 1000)
        self.seek_slider.setValue(0)
        self.seek_slider.setToolTip("Seek position")

        self.duration_label = QLabel("00:00.000")
        self.duration_label.setToolTip("Total Duration")
        self.duration_label.setStyleSheet("font-family: Consolas, monospace; color: #8B949E;")

        self.mute_button = QPushButton("🔊")
        self.mute_button.setToolTip("Mute/Unmute")
        self.mute_button.setFixedWidth(40)

        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(70)
        self.volume_slider.setFixedWidth(80)
        self.volume_slider.setToolTip("Volume Slider")
        self.audio_output.setVolume(0.7)

        self.speed_combo = QComboBox()
        self.speed_combo.addItems(["0.25x", "0.5x", "0.75x", "1.0x", "1.25x", "1.5x", "2.0x"])
        self.speed_combo.setCurrentText("1.0x")
        self.speed_combo.setFixedWidth(75)
        self.speed_combo.setToolTip("Playback Speed")

        self.fullscreen_button = QPushButton("⛶")
        self.fullscreen_button.setToolTip("Toggle Fullscreen Mode")
        self.fullscreen_button.setFixedWidth(40)

        controls_layout.addWidget(self.play_button)
        controls_layout.addWidget(self.stop_button)
        controls_layout.addWidget(self.time_label)
        controls_layout.addWidget(self.seek_slider, stretch=1)
        controls_layout.addWidget(self.duration_label)
        controls_layout.addWidget(self.mute_button)
        controls_layout.addWidget(self.volume_slider)
        controls_layout.addWidget(self.speed_combo)
        controls_layout.addWidget(self.fullscreen_button)
        lower_layout.addWidget(controls_bar)

        # 3. Interactive Timeline (Phase 4)
        self.timeline_frame = QFrame()
        self.timeline_frame.setObjectName("timelineFrame")
        # This bottom editing area is conventionally called the timeline.
        # Give tracks enough vertical room and let the splitter resize it.
        self.timeline_frame.setMinimumHeight(240)
        timeline_layout = QVBoxLayout(self.timeline_frame)
        timeline_layout.setContentsMargins(0, 0, 0, 0)
        timeline_layout.setSpacing(0)

        timeline_header = QFrame()
        timeline_header.setObjectName("panelHeader")
        timeline_header_layout = QHBoxLayout(timeline_header)
        timeline_header_layout.setContentsMargins(12, 0, 8, 0)
        timeline_header_layout.addWidget(QLabel("TIMELINE  •  Sequence 01"))
        timeline_header_layout.addStretch()
        timeline_meta = QLabel("V  Selection     C  Razor     Scroll  Zoom")
        timeline_meta.setObjectName("panelMeta")
        timeline_header_layout.addWidget(timeline_meta)
        timeline_layout.addWidget(timeline_header)

        from personal_video_editor.ui.timeline_widget import TimelineWidget

        self.timeline = TimelineWidget()
        timeline_layout.addWidget(self.timeline)
        self.timeline_scrollbar = QScrollBar(Qt.Orientation.Horizontal)
        self.timeline_scrollbar.setObjectName("timelineScrollBar")
        self.timeline_scrollbar.setRange(0, 0)
        self.timeline_scrollbar.setSingleStep(24)
        self.timeline_scrollbar.setToolTip("Scroll left and right through the zoomed timeline")
        timeline_layout.addWidget(self.timeline_scrollbar)
        lower_layout.addWidget(self.timeline_frame)

        # 4. Progress Section (initially hidden)
        self.progress_container = QFrame()
        self.progress_container.setObjectName("panelFrame")
        progress_layout = QHBoxLayout(self.progress_container)
        progress_layout.setContentsMargins(10, 8, 10, 8)
        progress_layout.setSpacing(10)

        self.stage_label = QLabel("Processing stage...")
        self.stage_label.setStyleSheet("font-weight: bold; color: #58A6FF;")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.eta_label = QLabel("ETA: --:--")
        self.eta_label.setStyleSheet("color: #8B949E;")
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setObjectName("accentRedButton")
        self.cancel_button.setToolTip("Cancel render process")
        self.cancel_button.setFixedWidth(80)

        progress_layout.addWidget(self.stage_label)
        progress_layout.addWidget(self.progress_bar, stretch=1)
        progress_layout.addWidget(self.eta_label)
        progress_layout.addWidget(self.cancel_button)
        lower_layout.addWidget(self.progress_container)
        self.progress_container.setVisible(False)

        # 5. Download / Export Section (initially hidden)
        self.download_container = QFrame()
        self.download_container.setObjectName("panelFrame")
        download_layout = QVBoxLayout(self.download_container)
        download_layout.setContentsMargins(10, 10, 10, 10)
        download_layout.setSpacing(8)

        btn_layout = QHBoxLayout()
        self.download_button = QPushButton("Download Edited Video")
        self.download_button.setObjectName("accentGreenButton")
        self.download_button.setToolTip("Download the finalized edited video to your local filesystem")

        self.open_folder_button = QPushButton("Open Export Folder")
        self.open_folder_button.setToolTip("Open folder containing exported files in File Explorer")

        self.render_again_button = QPushButton("Render Again")
        self.render_again_button.setToolTip("Restart the rendering pipeline")

        btn_layout.addWidget(self.download_button, stretch=2)
        btn_layout.addWidget(self.open_folder_button, stretch=1)
        btn_layout.addWidget(self.render_again_button, stretch=1)

        self.file_info_label = QLabel("File Info: Path/to/video, Size: 0 MB, Duration: 00:00")
        self.file_info_label.setStyleSheet("color: #8B949E; font-size: 9pt;")

        download_layout.addLayout(btn_layout)
        download_layout.addWidget(self.file_info_label)
        lower_layout.addWidget(self.download_container)
        self.download_container.setVisible(False)

        # Keep reference to controls
        self.player_controls = [
            self.play_button,
            self.stop_button,
            self.seek_slider,
            self.mute_button,
            self.volume_slider,
            self.speed_combo,
            self.fullscreen_button,
        ]

        # Disable controls initially
        self.set_controls_enabled(False)

    def _connect_signals(self) -> None:
        # Player state & tracking
        self.player.positionChanged.connect(self._on_player_position_changed)
        self.player.durationChanged.connect(self._on_player_duration_changed)
        self.player.playbackStateChanged.connect(self._on_player_state_changed)
        self.player.errorOccurred.connect(self._on_player_error)
        self.player.mediaStatusChanged.connect(self._on_media_status_changed)

        # Playback buttons
        self.play_button.clicked.connect(self.toggle_play)
        self.stop_button.clicked.connect(self.stop)
        self.mute_button.clicked.connect(self.toggle_mute)
        
        # Sliders and Combos
        self.seek_slider.sliderMoved.connect(self._on_slider_seek)
        self.volume_slider.valueChanged.connect(self._on_volume_changed)
        self.speed_combo.currentTextChanged.connect(self._on_speed_changed)
        self.fullscreen_button.clicked.connect(self._on_fullscreen_clicked)
        self.timeline_scrollbar.valueChanged.connect(self.timeline.set_scroll_offset)
        self.timeline.scroll_metrics_changed.connect(self._update_timeline_scrollbar)

    def _update_timeline_scrollbar(self, maximum: int, value: int) -> None:
        """Synchronize the native scrollbar with timeline zoom and panning."""
        self.timeline_scrollbar.blockSignals(True)
        self.timeline_scrollbar.setRange(0, maximum)
        self.timeline_scrollbar.setPageStep(max(40, self.timeline.width() - 60))
        self.timeline_scrollbar.setValue(value)
        self.timeline_scrollbar.blockSignals(False)

    # ── Player Operations ─────────────────────────────────────────
    
    def set_video_source(self, path: Path) -> None:
        """Load a video file into the player and show the QVideoWidget."""
        self._video_path = path
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.video_stack.setCurrentIndex(1)  # Switch from placeholder to QVideoWidget
        self.set_controls_enabled(True)
        self.video_placeholder_label.setText(f"🎬\n\nActive Video:\n{path.name}")
        
    def clear_video_source(self) -> None:
        """Clear active source and restore placeholder."""
        self.player.stop()
        self._video_path = None
        self.player.setSource(QUrl())
        self.video_stack.setCurrentIndex(0)
        self.set_controls_enabled(False)
        self.video_placeholder_label.setText("🎬\n\nDrop video here or use File → Import Video")
        self.time_label.setText("00:00.000")
        self.duration_label.setText("00:00.000")
        self.seek_slider.setValue(0)

    def show_processed_frame(self, qimage: QImage) -> None:
        """Display a software-processed preview frame (overrides the player)."""
        self.preview_label.setPixmap(QPixmap.fromImage(qimage))
        self.video_stack.setCurrentIndex(2)

    def show_video_playback(self) -> None:
        """Return to the QVideoWidget playback layer."""
        self.video_stack.setCurrentIndex(1)

    def attach_preview_engine(self, engine) -> None:
        """Give the panel the effect-playback engine to drive during play."""
        self._preview_engine = engine

    def set_preview_mode(self, enabled: bool) -> None:
        """Enable/disable software-processed frame display during playback."""
        self._preview_mode = enabled
        if not enabled:
            self.show_video_playback()

    def toggle_play(self) -> None:
        """Toggle between play and pause states."""
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def stop(self) -> None:
        """Stop playback and reset to start of video."""
        self.player.stop()
        self.player.setPosition(0)

    def toggle_mute(self) -> None:
        """Toggle mute state of audio output."""
        is_muted = self.audio_output.isMuted()
        self.audio_output.setMuted(not is_muted)
        self.mute_button.setText("🔇" if not is_muted else "🔊")

    # ── Event Callbacks ───────────────────────────────────────────
    
    def _on_player_position_changed(self, position: int) -> None:
        """Handle internal player position update."""
        self.seek_slider.setValue(position)
        self.time_label.setText(self._format_time(position))
        self.position_changed.emit(position)
        state = self.player.playbackState()
        # While playing in preview mode, stream the frame for this position.
        if (
            self._preview_mode
            and self._preview_engine is not None
            and state == QMediaPlayer.PlaybackState.PlayingState
        ):
            self._preview_engine.request_frame(position)
        # While paused, a position change is a seek -> ask for a processed frame.
        elif state == QMediaPlayer.PlaybackState.PausedState:
            self.seek_requested.emit(position)

    def _on_player_duration_changed(self, duration: int) -> None:
        """Handle internal player duration update."""
        self.seek_slider.setRange(0, duration)
        self.duration_label.setText(self._format_time(duration))
        self.duration_changed.emit(duration)

    def _on_player_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        """Handle internal player state changes (playing, paused, stopped)."""
        is_playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play_button.setText("⏸" if is_playing else "▶")
        self.playback_state_changed.emit(is_playing)
        if is_playing:
            if self._preview_mode and self._preview_engine is not None:
                # Stay on the processed-frame layer and stream frames from the
                # engine (the hidden player provides audio + the clock).
                self._preview_engine.resume()
                self._preview_engine.request_frame(self.player.position())
                if self.video_stack.currentIndex() != 2:
                    self.video_stack.setCurrentIndex(2)
            else:
                # Plain playback: show the live player layer.
                self.show_video_playback()
        else:
            if self._preview_engine is not None:
                self._preview_engine.pause()

    def _on_player_error(self, error: QMediaPlayer.Error, error_string: str) -> None:
        """Emit a playback error so the app can fall back to a proxy."""
        if error != QMediaPlayer.Error.NoError and self._video_path is not None:
            self.playback_error.emit(str(self._video_path), error_string)

    def _on_media_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        """Detect an unplayable/invalid source and emit a playback error."""
        if status == QMediaPlayer.MediaStatus.InvalidMedia and self._video_path is not None:
            self.playback_error.emit(str(self._video_path), "Media could not be opened")

    def _on_slider_seek(self, position: int) -> None:
        """Seek player when progress slider is manually moved."""
        self.player.setPosition(position)

    def _on_volume_changed(self, value: int) -> None:
        """Change player volume (0.0 to 1.0 mapping)."""
        self.audio_output.setVolume(value / 100.0)

    def _on_speed_changed(self, speed_str: str) -> None:
        """Change player speed multiplier."""
        try:
            factor = float(speed_str.replace("x", ""))
            self.player.setPlaybackRate(factor)
        except ValueError:
            self.player.setPlaybackRate(1.0)

    def _on_fullscreen_clicked(self) -> None:
        """Requests custom parent window fullscreen toggle."""
        # Bubble up to MainWindow
        window = self.window()
        if window and hasattr(window, "isFullScreen"):
            if window.isFullScreen():
                window.showNormal()
            else:
                window.showFullScreen()

    def _format_time(self, ms: int) -> str:
        """Convert milliseconds into a formatted string (MM:SS.mmm)."""
        seconds = (ms // 1000) % 60
        minutes = (ms // 60000) % 60
        hours = (ms // 3600000)
        millis = ms % 1000
        
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"
        else:
            return f"{minutes:02d}:{seconds:02d}.{millis:03d}"

    # ── Drag & Drop Overrides ─────────────────────────────────────
    
    def dragEnterEvent(self, event) -> None:
        """Check if dragged item is a local video file."""
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    path = Path(url.toLocalFile())
                    if path.suffix.lower() in (".mp4", ".avi", ".mkv", ".mov", ".wmv"):
                        event.acceptProposedAction()
                        return
        event.ignore()

    def dropEvent(self, event) -> None:
        """Parse dragged file URL and emit video dropped signal."""
        for url in event.mimeData().urls():
            if url.isLocalFile():
                file_path = url.toLocalFile()
                self.video_dropped.emit(file_path)
                break

    # ── UI State Control ──────────────────────────────────────────
    
    def set_controls_enabled(self, enabled: bool) -> None:
        """Enable or disable all player-specific control inputs."""
        for control in self.player_controls:
            control.setEnabled(enabled)

    def show_progress_section(self, visible: bool) -> None:
        """Toggle the visibility of the render progress section."""
        self.progress_container.setVisible(visible)

    def show_download_section(self, visible: bool) -> None:
        """Toggle the visibility of the download / completed export section."""
        self.download_container.setVisible(visible)
