"""Dedicated Shorts Studio workspace integrated into the main application."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QSettings, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QProgressBar, QPushButton, QScrollArea, QScrollBar, QSlider, QSpinBox, QSplitter,
    QStackedLayout, QVBoxLayout, QWidget,
)

from personal_video_editor.ffmpeg.probe import probe_video
from personal_video_editor.services.asset_library import AssetLibrary
from personal_video_editor.shorts.assets import ShortsAssetManager
from personal_video_editor.shorts.asset_catalog import build_asset_catalog
from personal_video_editor.shorts.automation_plan import import_automated_plan
from personal_video_editor.shorts.captions import transcription_status, validate_caption_file
from personal_video_editor.shorts.config import CaptionConfig, ShortsEffect, ShortsOverlay, ShortsRenderConfig, ShortsSFXEvent
from personal_video_editor.shorts.presets import apply_preset, generate_smart_edit
from personal_video_editor.shorts.pasted_plan import PastedPlanError
from personal_video_editor.ui.shorts_asset_dialog import ShortsAssetDialog
from personal_video_editor.ui.ai_edit_dialog import AIAutoEditDialog
from personal_video_editor.ui.shorts_timeline import ShortsTimeline, ShortsTimelineItem
from personal_video_editor.workers.shorts_render_worker import ShortsRenderWorker


VIDEO_FILTER = "Video Files (*.mp4 *.mov *.mkv *.avi *.webm *.wmv)"
AUDIO_FILTER = "Audio Files (*.wav *.mp3 *.m4a *.aac *.ogg *.flac)"
IMAGE_FILTER = "Overlay Images (*.png *.webp *.jpg *.jpeg)"


class SafeZoneOverlay(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(76, 194, 255, 155), 2, Qt.PenStyle.DashLine))
        rect = self.rect().adjusted(int(self.width() * 0.08), int(self.height() * 0.08), -int(self.width() * 0.14), -int(self.height() * 0.16))
        painter.drawRect(rect)
        painter.setPen(QColor(230, 237, 243, 170))
        painter.drawText(rect.adjusted(8, 8, -8, -8), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, "SAFE AREA • preview only")


class ResponsivePreviewStage(QWidget):
    """Notify the page whenever the available preview area changes size."""

    resized = Signal()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.resized.emit()


class ResponsivePreviewFrame(QFrame):
    """A preview frame with a changeable size hint and no fixed minimum."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._preferred_size = QSize(300, 533)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self._preferred_size

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(1, 1)

    def set_preferred_size(self, width: int, height: int) -> None:
        preferred = QSize(max(1, width), max(1, height))
        if preferred == self._preferred_size:
            return
        self._preferred_size = preferred
        self.updateGeometry()


class ShortsPage(QWidget):
    status_changed = Signal(str)
    config_changed = Signal(object)

    def __init__(self, ffmpeg_path: Path | None, ffprobe_path: Path | None, sfx_library: AssetLibrary, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path
        self.sfx_library = sfx_library
        self.asset_manager = ShortsAssetManager()
        self._config = ShortsRenderConfig()
        self._render_worker: ShortsRenderWorker | None = None
        self._output_path = ""
        self._selected_event_id = ""
        self._previewing_trim = False
        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_output)
        self.audio_output.setVolume(0.7)
        self._build_ui()
        self._connect_player()
        self._load_global_defaults()

    # ---- UI construction -------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        header = QFrame()
        header.setObjectName("shortsHeader")
        header_layout = QHBoxLayout(header)
        title = QLabel("SHORTS STUDIO")
        title.setObjectName("shortsTitle")
        subtitle = QLabel("Creator transformation workspace • 9:16 editing")
        subtitle.setStyleSheet("color: #8B949E;")
        header_layout.addWidget(title)
        header_layout.addWidget(subtitle)
        header_layout.addStretch()
        self.ai_edit_btn = QPushButton("AI AUTO EDIT")
        self.ai_edit_btn.setObjectName("aiDirectorButton")
        self.ai_edit_btn.setToolTip("Paste a timed edit plan created with ChatGPT on the web.")
        self.ai_edit_btn.clicked.connect(self._ai_auto_edit)
        self.smart_btn = QPushButton("SMART SHORTS EDIT")
        self.smart_btn.setObjectName("primaryButton")
        self.smart_btn.setToolTip("Creates deterministic, reviewable edit events using the selected creator preset.")
        self.smart_btn.clicked.connect(self._smart_edit)
        reset_btn = QPushButton("RESET")
        reset_btn.clicked.connect(self.reset)
        self.export_btn = QPushButton("EXPORT")
        self.export_btn.setObjectName("accentGreenButton")
        self.export_btn.setToolTip("Choose an MP4 destination and export the Short.")
        self.export_btn.clicked.connect(self._export)
        header_layout.addWidget(self.ai_edit_btn)
        header_layout.addWidget(self.smart_btn)
        header_layout.addWidget(reset_btn)
        header_layout.addWidget(self.export_btn)
        root.addWidget(header)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_controls_panel())
        splitter.addWidget(self._build_preview_panel())
        splitter.addWidget(self._build_export_panel())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([350, 700, 330])
        root.addWidget(splitter, 1)

        # Keep export progress visible at the bottom of the Shorts workspace.
        # FFmpeg reports real completion values through ShortsRenderWorker.
        self.export_progress_container = QFrame()
        self.export_progress_container.setObjectName("panelFrame")
        progress_layout = QHBoxLayout(self.export_progress_container)
        progress_layout.setContentsMargins(12, 8, 12, 8)
        progress_layout.setSpacing(10)
        self.export_progress_label = QLabel("Exporting Short...")
        self.export_progress_label.setStyleSheet("font-weight: bold; color: #58A6FF;")
        self.export_progress_bar = QProgressBar()
        self.export_progress_bar.setRange(0, 100)
        self.export_progress_bar.setValue(0)
        self.export_progress_bar.setFormat("%p%")
        self.export_progress_bar.setTextVisible(True)
        progress_layout.addWidget(self.export_progress_label)
        progress_layout.addWidget(self.export_progress_bar, 1)
        root.addWidget(self.export_progress_container)
        self.export_progress_container.hide()

    def _build_controls_panel(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setObjectName("shortsControls")
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(320)
        scroll.setMaximumWidth(430)
        content = QWidget()
        layout = QVBoxLayout(content)

        source, form = self._card("SOURCE")
        self.source_edit = QLineEdit()
        self.source_edit.setReadOnly(True)
        select = QPushButton("SELECT VIDEO")
        select.setObjectName("primaryButton")
        select.clicked.connect(self._select_video)
        form.addRow(select)
        form.addRow("Source", self.source_edit)
        self.trim_start = self._seconds_spin()
        self.trim_end = self._seconds_spin()
        self.trim_duration = QLabel("0.00 s")
        self.trim_start.valueChanged.connect(self._trim_changed)
        self.trim_end.valueChanged.connect(self._trim_changed)
        form.addRow("Start", self.trim_start)
        form.addRow("End", self.trim_end)
        form.addRow("Duration", self.trim_duration)
        trim_buttons = QHBoxLayout()
        preview = QPushButton("PREVIEW SECTION")
        preview.clicked.connect(self._preview_trim)
        full = QPushButton("USE FULL VIDEO")
        full.clicked.connect(self._use_full_video)
        trim_buttons.addWidget(preview)
        trim_buttons.addWidget(full)
        form.addRow(trim_buttons)
        layout.addWidget(source)

        fmt, form = self._card("FORMAT")
        self.resolution_combo = QComboBox(); self.resolution_combo.addItems(["1080x1920", "720x1280"])
        self.layout_combo = QComboBox(); self.layout_combo.addItems(["Fill", "Fit", "Smart Center"])
        self.layout_combo.currentTextChanged.connect(self._update_preview_layout)
        self.fps_combo = QComboBox(); self.fps_combo.addItems(["30", "60"])
        self.safe_check = QCheckBox("Show safe area (preview only)"); self.safe_check.setChecked(True)
        self.safe_check.toggled.connect(lambda value: self.safe_overlay.setVisible(value))
        form.addRow("Resolution", self.resolution_combo)
        form.addRow("Layout", self.layout_combo)
        form.addRow("FPS", self.fps_combo)
        form.addRow(self.safe_check)
        layout.addWidget(fmt)

        preset, form = self._card("EDITING PRESET")
        self.preset_combo = QComboBox(); self.preset_combo.addItems(["Clean", "Viral Balanced", "Meme", "Story", "Custom"]); self.preset_combo.setCurrentText("Viral Balanced")
        self.preset_combo.currentTextChanged.connect(self._preset_changed)
        form.addRow("Style", self.preset_combo)
        layout.addWidget(preset)

        hook, form = self._card("HOOK & VISUAL EFFECTS")
        self.hook_check = QCheckBox("Enable Hook Enhancement"); self.hook_check.setChecked(True)
        self.hook_check.setToolTip("Adds stronger visual emphasis near the beginning of the Short.")
        self.hook_duration = self._seconds_spin(1.0, 5.0); self.hook_duration.setValue(3.0)
        self.hook_strength = QComboBox(); self.hook_strength.addItems(["Subtle", "Balanced", "Aggressive"]); self.hook_strength.setCurrentText("Balanced")
        self.visual_check = QCheckBox("Auto Visual Accents"); self.visual_check.setChecked(True)
        self.visual_frequency = QComboBox(); self.visual_frequency.addItems(["Low", "Medium", "High"]); self.visual_frequency.setCurrentText("Medium")
        form.addRow(self.hook_check)
        form.addRow("Hook duration", self.hook_duration)
        form.addRow("Strength", self.hook_strength)
        form.addRow(self.visual_check)
        form.addRow("Frequency", self.visual_frequency)
        layout.addWidget(hook)

        captions, form = self._card("CAPTIONS")
        self.caption_edit = QLineEdit(); self.caption_edit.setReadOnly(True)
        import_caption = QPushButton("GENERATE / IMPORT CAPTIONS"); import_caption.clicked.connect(self._import_captions)
        self.caption_style = QComboBox(); self.caption_style.addItems(["Clean", "Bold Shorts", "Emphasis", "Minimal", "Karaoke Highlight"]); self.caption_style.setCurrentText("Bold Shorts")
        self.caption_style.currentTextChanged.connect(lambda value: QSettings("PersonalVideoEditor", "ShortsStudio").setValue("caption_style", value))
        self.caption_font = QLineEdit("Arial")
        self.caption_font_size = QSpinBox(); self.caption_font_size.setRange(12, 120); self.caption_font_size.setValue(54)
        self.caption_bold = QCheckBox("Bold"); self.caption_bold.setChecked(True)
        self.caption_position = QComboBox(); self.caption_position.addItems(["Top", "Center", "Bottom"]); self.caption_position.setCurrentText("Bottom")
        self.caption_offset = QSpinBox(); self.caption_offset.setRange(80, 700); self.caption_offset.setValue(260)
        self.caption_outline = QSpinBox(); self.caption_outline.setRange(0, 12); self.caption_outline.setValue(4)
        self.caption_shadow = QSpinBox(); self.caption_shadow.setRange(0, 10); self.caption_shadow.setValue(2)
        self.caption_box = QCheckBox("Background box")
        form.addRow(import_caption)
        form.addRow("File", self.caption_edit)
        form.addRow("Style", self.caption_style)
        form.addRow("Font", self.caption_font)
        form.addRow("Font size", self.caption_font_size)
        form.addRow(self.caption_bold)
        form.addRow("Position", self.caption_position)
        form.addRow("Safe offset", self.caption_offset)
        form.addRow("Outline", self.caption_outline)
        form.addRow("Shadow", self.caption_shadow)
        form.addRow(self.caption_box)
        layout.addWidget(captions)

        voice, form = self._card("VOICEOVER")
        self.voice_edit = QLineEdit(); self.voice_edit.setReadOnly(True)
        add_voice = QPushButton("ADD VOICEOVER"); add_voice.clicked.connect(self._add_voiceover)
        remove_voice = QPushButton("Remove Voiceover"); remove_voice.clicked.connect(lambda: self.voice_edit.clear())
        self.voice_volume = self._percent_spin(100)
        self.source_volume = self._percent_spin(100)
        self.duck_check = QCheckBox("Enable Ducking"); self.duck_check.setChecked(True)
        self.duck_check.setToolTip("Reduces source audio while commentary is active.")
        self.voice_start = self._seconds_spin()
        self.voice_fade_in = self._seconds_spin(0.0, 5.0); self.voice_fade_in.setValue(0.15)
        self.voice_fade_out = self._seconds_spin(0.0, 5.0); self.voice_fade_out.setValue(0.25)
        form.addRow(add_voice, remove_voice)
        form.addRow("File", self.voice_edit)
        form.addRow("Voiceover volume", self.voice_volume)
        form.addRow("Original audio", self.source_volume)
        form.addRow("Start", self.voice_start)
        form.addRow("Fade in", self.voice_fade_in)
        form.addRow("Fade out", self.voice_fade_out)
        form.addRow(self.duck_check)
        layout.addWidget(voice)

        sticker, form = self._card("STICKERS / OVERLAYS")
        self.sticker_position = QComboBox(); self.sticker_position.addItems(["Top Left", "Top Center", "Top Right", "Center", "Bottom Left", "Bottom Center", "Bottom Right"]); self.sticker_position.setCurrentText("Bottom Right")
        self.sticker_start = self._seconds_spin(); self.sticker_duration = self._seconds_spin(0.1, 120.0); self.sticker_duration.setValue(3.0)
        add_sticker = QPushButton("ADD STICKER"); add_sticker.clicked.connect(self._add_sticker)
        self.overlay_count = QLabel("No overlays added")
        form.addRow(add_sticker)
        form.addRow("Position", self.sticker_position)
        form.addRow("Start", self.sticker_start)
        form.addRow("Duration", self.sticker_duration)
        form.addRow(self.overlay_count)
        layout.addWidget(sticker)

        cta, form = self._card("SUBSCRIBE / CTA OVERLAY")
        self.cta_check = QCheckBox("Enable Subscribe CTA"); self.cta_check.setChecked(True)
        self.cta_start = self._seconds_spin(); self.cta_start.setValue(7.0)
        self.cta_duration = self._seconds_spin(0.1, 120.0); self.cta_duration.setValue(3.0)
        self.cta_position = QComboBox(); self.cta_position.addItems(["Top Center", "Center", "Bottom Center"]); self.cta_position.setCurrentText("Bottom Center")
        self.cta_scale = QDoubleSpinBox(); self.cta_scale.setRange(0.05, 1.0); self.cta_scale.setSingleStep(0.05); self.cta_scale.setValue(0.38)
        self.cta_similarity = QDoubleSpinBox(); self.cta_similarity.setRange(0.01, 1.0); self.cta_similarity.setSingleStep(0.01); self.cta_similarity.setValue(0.12)
        self.cta_blend = QDoubleSpinBox(); self.cta_blend.setRange(0.0, 1.0); self.cta_blend.setSingleStep(0.01); self.cta_blend.setValue(0.08)
        self.cta_audio = QCheckBox("CTA Audio")
        add_cta = QPushButton("ADD SUBSCRIBE CTA"); add_cta.clicked.connect(self._add_cta)
        form.addRow(self.cta_check)
        form.addRow(add_cta)
        form.addRow("Start", self.cta_start)
        form.addRow("Duration", self.cta_duration)
        form.addRow("Position", self.cta_position)
        form.addRow("Scale", self.cta_scale)
        form.addRow("Chroma similarity", self.cta_similarity)
        form.addRow("Chroma smoothness", self.cta_blend)
        form.addRow(self.cta_audio)
        layout.addWidget(cta)

        sfx, form = self._card("SOUND EFFECTS")
        self.sfx_category = QComboBox(); self.sfx_category.addItems(AssetLibrary.DEFAULT_CATEGORIES)
        self.sfx_start = self._seconds_spin()
        self.sfx_volume = self._percent_spin(75)
        add_sfx = QPushButton("ADD SFX"); add_sfx.clicked.connect(self._add_sfx)
        library = QPushButton("Open SFX Library"); library.clicked.connect(self._open_sfx_library)
        self.auto_sfx_check = QCheckBox("Enable Auto SFX"); self.auto_sfx_check.setChecked(True); self.auto_sfx_check.setToolTip("Matches available sound effects to editing events.")
        form.addRow("Type", self.sfx_category)
        form.addRow("Start", self.sfx_start)
        form.addRow("Volume", self.sfx_volume)
        form.addRow(add_sfx, library)
        form.addRow(self.auto_sfx_check)
        layout.addWidget(sfx)

        music, form = self._card("MUSIC & AUDIO")
        self.music_edit = QLineEdit(); self.music_edit.setReadOnly(True)
        add_music = QPushButton("SELECT MUSIC"); add_music.clicked.connect(self._add_music)
        clear_music = QPushButton("Remove"); clear_music.clicked.connect(lambda: self.music_edit.clear())
        self.music_volume = self._percent_spin(12); self.music_volume.setMaximum(100)
        self.music_start = self._seconds_spin()
        self.music_fade_in = self._seconds_spin(0.0, 10.0); self.music_fade_in.setValue(1.0)
        self.music_fade_out = self._seconds_spin(0.0, 10.0); self.music_fade_out.setValue(1.0)
        self.music_loop = QCheckBox("Loop if shorter"); self.music_loop.setChecked(True)
        self.audio_enhancement = QComboBox(); self.audio_enhancement.addItems(["Off", "Normal", "Strong"]); self.audio_enhancement.setCurrentText("Normal")
        form.addRow(add_music, clear_music)
        form.addRow("File", self.music_edit)
        form.addRow("Volume", self.music_volume)
        form.addRow("Start", self.music_start)
        form.addRow("Fade in", self.music_fade_in)
        form.addRow("Fade out", self.music_fade_out)
        form.addRow(self.music_loop)
        form.addRow("Enhancement", self.audio_enhancement)
        layout.addWidget(music)

        assets_btn = QPushButton("OPEN SHORTS ASSET MANAGER")
        assets_btn.clicked.connect(lambda: ShortsAssetDialog(self.asset_manager, self).exec())
        layout.addWidget(assets_btn)
        layout.addStretch()
        scroll.setWidget(content)
        return scroll

    def _build_preview_panel(self) -> QWidget:
        panel = QFrame(); panel.setObjectName("shortsPreviewPanel")
        layout = QVBoxLayout(panel)

        vertical_splitter = QSplitter(Qt.Orientation.Vertical)
        vertical_splitter.setChildrenCollapsible(False)

        preview_section = QWidget()
        preview_layout = QVBoxLayout(preview_section)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        label = QLabel("9:16 PREVIEW  •  Layout, captions, overlay positions and safe zones")
        label.setStyleSheet("font-weight: 700; color: #A2A2A2;")
        preview_layout.addWidget(label)
        self.preview_stage = ResponsivePreviewStage()
        stage_layout = QHBoxLayout(self.preview_stage); stage_layout.setContentsMargins(0, 0, 0, 0)
        self.preview_shell = ResponsivePreviewFrame(); self.preview_shell.setObjectName("verticalPreview")
        self.preview_shell.setMinimumSize(1, 1)
        stack = QStackedLayout(self.preview_shell); stack.setStackingMode(QStackedLayout.StackingMode.StackAll)
        self.video_widget = QVideoWidget(); self.player.setVideoOutput(self.video_widget)
        self.safe_overlay = SafeZoneOverlay()
        stack.addWidget(self.video_widget); stack.addWidget(self.safe_overlay)
        self._update_preview_layout(self.layout_combo.currentText())
        stage_layout.addWidget(self.preview_shell, 0, Qt.AlignmentFlag.AlignCenter)
        preview_layout.addWidget(self.preview_stage, 1)
        transport = QHBoxLayout()
        self.play_btn = QPushButton("PLAY / PAUSE"); self.play_btn.clicked.connect(self._toggle_play)
        self.position_slider = QSlider(Qt.Orientation.Horizontal); self.position_slider.sliderMoved.connect(self.player.setPosition)
        self.time_label = QLabel("00:00 / 00:00")
        transport.addWidget(self.play_btn); transport.addWidget(self.position_slider, 1); transport.addWidget(self.time_label)
        preview_layout.addLayout(transport)

        timeline_section = QWidget()
        timeline_layout = QVBoxLayout(timeline_section)
        timeline_layout.setContentsMargins(0, 0, 0, 0)
        timeline_header = QHBoxLayout()
        timeline_label = QLabel("EDIT TIMELINE  •  drag clips to move; drag white edges to resize")
        timeline_label.setStyleSheet("font-weight: 700; color: #A2A2A2;")
        zoom_out = QPushButton("−"); zoom_out.setFixedWidth(30); zoom_out.clicked.connect(lambda: self._change_timeline_zoom(1 / 1.4))
        self.timeline_zoom_label = QLabel("1.0×")
        zoom_in = QPushButton("+"); zoom_in.setFixedWidth(30); zoom_in.clicked.connect(lambda: self._change_timeline_zoom(1.4))
        timeline_header.addWidget(timeline_label, 1)
        timeline_header.addWidget(zoom_out); timeline_header.addWidget(self.timeline_zoom_label); timeline_header.addWidget(zoom_in)
        timeline_layout.addLayout(timeline_header)

        self.shorts_timeline = ShortsTimeline()
        self.shorts_timeline.event_selected.connect(self._select_timeline_event)
        self.shorts_timeline.event_changed.connect(self._timeline_event_changed)
        self.shorts_timeline.playhead_moved.connect(self._timeline_playhead_moved)
        self.shorts_timeline.scroll_metrics_changed.connect(self._timeline_scroll_metrics)
        timeline_body = QSplitter(Qt.Orientation.Horizontal)
        timeline_body.setChildrenCollapsible(False)
        timeline_view = QWidget()
        timeline_view_layout = QVBoxLayout(timeline_view)
        timeline_view_layout.setContentsMargins(0, 0, 0, 0)
        timeline_canvas = QScrollArea()
        timeline_canvas.setWidgetResizable(True)
        timeline_canvas.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        timeline_canvas.setMinimumHeight(190)
        timeline_canvas.setWidget(self.shorts_timeline)
        timeline_view_layout.addWidget(timeline_canvas, 1)
        self.timeline_scroll = QScrollBar(Qt.Orientation.Horizontal)
        self.timeline_scroll.valueChanged.connect(self.shorts_timeline.set_scroll_offset)
        timeline_view_layout.addWidget(self.timeline_scroll)

        timeline_body.addWidget(timeline_view)
        timeline_body.setStretchFactor(0, 1)
        timeline_layout.addWidget(timeline_body, 1)

        vertical_splitter.addWidget(preview_section)
        vertical_splitter.addWidget(timeline_section)
        vertical_splitter.setStretchFactor(0, 3)
        vertical_splitter.setStretchFactor(1, 1)
        vertical_splitter.setSizes([430, 330])
        layout.addWidget(vertical_splitter, 1)
        self.preview_stage.resized.connect(self._resize_preview_shell)
        return panel

    def _resize_preview_shell(self) -> None:
        """Fit a centered 9:16 preview entirely inside its current stage."""
        available_width = self.preview_stage.contentsRect().width()
        available_height = self.preview_stage.contentsRect().height()
        if available_width <= 0 or available_height <= 0:
            return
        height = min(640, available_height)
        width = round(height * 9 / 16)
        if width > available_width:
            width = min(360, available_width)
            height = round(width * 16 / 9)
        self.preview_shell.set_preferred_size(width, height)

    def _build_export_panel(self) -> QWidget:
        panel = QScrollArea(); panel.setWidgetResizable(True); panel.setMinimumWidth(300); panel.setMaximumWidth(390)
        content = QWidget(); layout = QVBoxLayout(content)

        destination, form = self._card("EXPORT LOCATION")
        self.output_edit = QLineEdit()
        self.output_edit.setReadOnly(True)
        self.output_edit.setPlaceholderText("Choose where to save the exported video")
        self.output_edit.setToolTip("The full path where the exported MP4 will be saved.")
        choose_output = QPushButton("CHOOSE SAVE LOCATION")
        choose_output.setObjectName("primaryButton")
        choose_output.setToolTip("Choose the folder and filename for the exported MP4 video.")
        choose_output.clicked.connect(self._choose_output)
        form.addRow("Save as", self.output_edit)
        form.addRow(choose_output)
        layout.addWidget(destination)

        readiness, form = self._card("MONETIZATION READINESS")
        info = QLabel("Checks editing signals that may help demonstrate original creative contribution. It does not guarantee monetization.")
        info.setWordWrap(True); info.setStyleSheet("color: #8B949E;")
        form.addRow(info)
        self.readiness_checks: list[QCheckBox] = []
        for text in (
            "Original voice/commentary added", "Meaningful captions added", "Visual transformations added",
            "Source footage rights confirmed", "Music/SFX commercial rights confirmed",
            "Not only a minimally modified repost", "Human creative decisions are present",
            "No visible third-party watermark", "Export reviewed before upload",
        ):
            check = QCheckBox(text); check.toggled.connect(self._update_readiness); form.addRow(check); self.readiness_checks.append(check)
        self.watermark_check = QCheckBox("Third-party watermark present"); self.watermark_check.toggled.connect(self._update_readiness)
        form.addRow(self.watermark_check)
        self.readiness_label = QLabel("Readiness: Low")
        self.readiness_label.setObjectName("readinessScore")
        form.addRow(self.readiness_label)
        disclaimer = QLabel("Passing this checklist does not guarantee YouTube Partner Program approval. YouTube makes the final monetization decision.")
        disclaimer.setWordWrap(True); disclaimer.setStyleSheet("color: #D29922;")
        form.addRow(disclaimer)
        layout.addWidget(readiness)

        layout.addStretch()
        panel.setWidget(content)
        return panel

    @staticmethod
    def _card(title: str) -> tuple[QGroupBox, QFormLayout]:
        group = QGroupBox(title); group.setObjectName("shortsCard")
        form = QFormLayout(group); form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return group, form

    @staticmethod
    def _seconds_spin(minimum: float = 0.0, maximum: float = 86400.0) -> QDoubleSpinBox:
        spin = QDoubleSpinBox(); spin.setRange(minimum, maximum); spin.setDecimals(2); spin.setSuffix(" s")
        return spin

    @staticmethod
    def _percent_spin(value: int) -> QSpinBox:
        spin = QSpinBox(); spin.setRange(0, 200); spin.setValue(value); spin.setSuffix(" %")
        return spin

    # ---- media and controls ---------------------------------------------
    def _select_video(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select Source Video", "", VIDEO_FILTER)
        if path:
            self.load_video(Path(path))

    def load_video(self, path: Path) -> None:
        self.source_edit.setText(str(path)); self.player.setSource(QUrl.fromLocalFile(str(path)))
        self._output_path = str(path.with_name(f"{path.stem}_short.mp4"))
        self.output_edit.setText(self._output_path)
        try:
            metadata = probe_video(path)
            duration = metadata.duration_ms / 1000.0
            self.trim_start.setMaximum(duration); self.trim_end.setMaximum(duration); self.trim_end.setValue(duration)
            self._config = self._config.model_copy(update={
                "input_path": str(path),
                "output_path": self._output_path,
                "source_duration": duration,
                "source_has_audio": metadata.has_audio,
                "start_time": 0.0,
                "end_time": duration,
                "keep_segments": [],
                "caption_cues": [],
                "pasted_automation_plan": "",
            })
            self.status_changed.emit(f"Shorts source loaded: {path.name} ({duration:.1f}s)")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Video Metadata Unavailable", str(exc))

    def _use_full_video(self) -> None:
        self.trim_start.setValue(0.0); self.trim_end.setValue(self._config.source_duration)

    def _trim_changed(self) -> None:
        self.trim_duration.setText(f"{max(0.0, self.trim_end.value() - self.trim_start.value()):.2f} s")
        if hasattr(self, "shorts_timeline"):
            self._refresh_events()

    def _preview_trim(self) -> None:
        if not self.source_edit.text():
            QMessageBox.warning(self, "No Video", "Select a video first."); return
        if self.trim_start.value() >= self.trim_end.value():
            QMessageBox.warning(self, "Invalid Trim", "Trim start must be before trim end."); return
        self._previewing_trim = True; self.player.setPosition(int(self.trim_start.value() * 1000)); self.player.play()

    def _toggle_play(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState: self.player.pause()
        else: self.player.play()

    def _update_preview_layout(self, mode: str) -> None:
        if not hasattr(self, "video_widget"):
            return
        aspect_mode = Qt.AspectRatioMode.KeepAspectRatio if mode == "Fit" else Qt.AspectRatioMode.KeepAspectRatioByExpanding
        self.video_widget.setAspectRatioMode(aspect_mode)

    def _connect_player(self) -> None:
        self.player.positionChanged.connect(self._position_changed)
        self.player.durationChanged.connect(lambda value: self.position_slider.setRange(0, value))

    def _position_changed(self, value: int) -> None:
        self.position_slider.setValue(value)
        self.time_label.setText(f"{value / 1000:.1f}s / {self.player.duration() / 1000:.1f}s")
        if hasattr(self, "shorts_timeline"):
            output_time = self._config.source_to_output_time(value / 1000.0)
            if output_time is not None:
                self.shorts_timeline.set_playhead(output_time)
        if self._previewing_trim and value >= int(self.trim_end.value() * 1000):
            self.player.pause(); self._previewing_trim = False

    def _import_captions(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import or Use Generated Captions", "", "Captions (*.srt *.ass)")
        if path:
            try: validate_caption_file(Path(path))
            except (ValueError, OSError) as exc: QMessageBox.warning(self, "Caption File Invalid", str(exc)); return
            self.caption_edit.setText(path)
        else:
            available, message = transcription_status()
            if not available: self.status_changed.emit(message)

    def _add_voiceover(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Add Original Commentary / Voiceover", "", AUDIO_FILTER)
        if path: self.voice_edit.setText(path); self.readiness_checks[0].setChecked(True)

    def _add_music(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select Background Music", "", AUDIO_FILTER)
        if path: self.music_edit.setText(path)

    def _add_sticker(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Add Sticker", "", IMAGE_FILTER)
        if not path: return
        self._config.overlays.append(ShortsOverlay(path=path, kind="sticker", start_time=self.sticker_start.value(), duration=self.sticker_duration.value(), position=self.sticker_position.currentText()))
        self._update_overlay_count(); self._refresh_events()

    def add_generated_overlay(self, path: Path) -> bool:
        """Add a rendered HyperFrames clip at the current Shorts playhead."""
        if not self.source_edit.text() or not path.is_file():
            return False
        start = max(0.0, self.player.position() / 1000.0 - self.trim_start.value())
        start = min(start, max(0.0, self._timeline_duration() - 0.05))
        try:
            duration = probe_video(path).duration_ms / 1000.0
        except Exception:  # noqa: BLE001 - the renderer validates media later
            duration = min(3.0, self._timeline_duration() - start)
        duration = max(0.05, min(duration, self._timeline_duration() - start, 120.0))
        self._config.overlays.append(
            ShortsOverlay(
                path=str(path),
                kind="overlay",
                start_time=start,
                duration=duration,
                position="Center",
                scale=1.0,
            )
        )
        self._update_overlay_count()
        self._refresh_events()
        self.readiness_checks[2].setChecked(True)
        self.config_changed.emit(self._config)
        return True

    def _add_cta(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Add Subscribe / CTA Overlay", "", "CTA Video or Overlay (*.mp4 *.mov *.webm *.png *.webp)")
        if not path: return
        is_green = Path(path).suffix.lower() in {".mp4", ".mov", ".webm"}
        self._config.overlays.append(ShortsOverlay(path=path, kind="cta", start_time=self.cta_start.value(), duration=self.cta_duration.value(), position=self.cta_position.currentText(), scale=self.cta_scale.value(), chroma_key=is_green, chroma_similarity=self.cta_similarity.value(), chroma_blend=self.cta_blend.value(), audio_enabled=self.cta_audio.isChecked(), enabled=self.cta_check.isChecked()))
        QSettings("PersonalVideoEditor", "ShortsStudio").setValue("default_cta", path)
        self._update_overlay_count(); self._refresh_events()

    def _add_sfx(self) -> None:
        category = self.sfx_category.currentText(); path = self.sfx_library.get_mapping(category)
        if path is None:
            QMessageBox.warning(self, "SFX Not Mapped", f"Map a local audio file to '{category}' in the SFX Library first."); return
        self._config.sfx_events.append(ShortsSFXEvent(category=category, path=str(path), start_time=self.sfx_start.value(), volume=self.sfx_volume.value() / 100.0))
        self._refresh_events()

    def _open_sfx_library(self) -> None:
        from personal_video_editor.ui.sfx_library_dialog import SfxLibraryDialog
        SfxLibraryDialog(self.sfx_library, self).exec()

    def _preset_changed(self, name: str) -> None:
        self._config = apply_preset(self._config, name)
        self.hook_strength.setCurrentText(self._config.hook_strength)
        self.visual_frequency.setCurrentText(self._config.visual_frequency)

    def _smart_edit(self) -> None:
        if not self.source_edit.text():
            QMessageBox.warning(self, "Smart Edit", "Select a source video first.")
            return
        try: config = self.to_config()
        except ValueError as exc: QMessageBox.warning(self, "Smart Edit", str(exc)); return
        self._config = generate_smart_edit(config, self.sfx_library.mappings())
        self.resolution_combo.setCurrentText("1080x1920"); self.layout_combo.setCurrentText("Fill")
        self.hook_check.setChecked(True); self.hook_strength.setCurrentText("Balanced"); self.visual_check.setChecked(True); self.visual_frequency.setCurrentText("Medium"); self.audio_enhancement.setCurrentText("Normal")
        self._refresh_events(); self.readiness_checks[2].setChecked(True)
        self.status_changed.emit(f"Smart Shorts Edit created {len(self._config.effects)} visual and {len(self._config.sfx_events)} matched SFX events for review.")

    def _ai_auto_edit(self) -> None:
        """Build a complete timeline from one strict ChatGPT director plan."""
        if not self.source_edit.text():
            QMessageBox.warning(self, "No Video", "Select a source video first.")
            return
        try:
            config = self.to_config()
        except ValueError as exc:
            QMessageBox.warning(self, "AI Auto Edit", str(exc))
            return
        catalog = build_asset_catalog(self.asset_manager, self.sfx_library, config)
        dialog = AIAutoEditDialog(catalog, config, self)
        export_after_apply = False
        while dialog.exec():
            if not dialog.has_plan():
                QMessageBox.information(
                    dialog,
                    "No Pasted Plan",
                    "Paste the JSON director plan returned by ChatGPT.",
                )
                continue
            try:
                self._config, counts = import_automated_plan(
                    config,
                    dialog.plan_text(),
                    catalog,
                    self.asset_manager.root / "generated_captions",
                )
                self._config.pasted_automation_plan = dialog.plan_text()
                export_after_apply = dialog.export_after_apply()
            except PastedPlanError as exc:
                QMessageBox.warning(dialog, "Director Plan Is Invalid", str(exc))
                continue
            break
        else:
            return
        self.set_config(self._config)
        self.config_changed.emit(self._config)
        self.status_changed.emit(
            f"Automated timeline built: {counts.output_duration:.1f}s from {counts.source_duration:.1f}s, "
            f"{counts.keep_segments} kept sections, {counts.captions} captions, {counts.effects} effects, "
            f"{counts.sfx} SFX, and {counts.overlays} overlays. Rights and final review still require confirmation."
        )
        if export_after_apply:
            QTimer.singleShot(0, self._export)

    # ---- editable events -------------------------------------------------
    def _refresh_events(self) -> None:
        items: list[ShortsTimelineItem] = []
        items.extend(
            ShortsTimelineItem(item.id, "Visual", item.effect_type, item.start_time, item.duration, item.enabled)
            for item in self._config.effects
        )
        items.extend(
            ShortsTimelineItem(item.id, "SFX", item.category, item.start_time, 0.05, item.enabled)
            for item in self._config.sfx_events
        )
        items.extend(
            ShortsTimelineItem(
                item.id,
                "Green Screen" if item.kind == "cta" or item.chroma_key else "B-Roll" if item.kind == "broll" else "Stickers",
                Path(item.path).stem or item.kind,
                item.start_time,
                item.duration,
                item.enabled,
            )
            for item in self._config.overlays
        )
        self.shorts_timeline.set_source_label(Path(self.source_edit.text()).name if self.source_edit.text() else "Source video")
        self.shorts_timeline.set_items(items, self._timeline_duration())
        self.shorts_timeline.set_selected(self._selected_event_id)

    def _find_event(self, event_id: str):
        return next((item for group in (self._config.effects, self._config.sfx_events, self._config.overlays) for item in group if item.id == event_id), None)

    def _timeline_duration(self) -> float:
        if self._config.keep_segments:
            return max(0.05, self._config.duration)
        return max(0.05, self.trim_end.value() - self.trim_start.value())

    def _change_timeline_zoom(self, factor: float) -> None:
        self.shorts_timeline.set_zoom(self.shorts_timeline.zoom() * factor)
        self.timeline_zoom_label.setText(f"{self.shorts_timeline.zoom():.1f}×")

    def _timeline_scroll_metrics(self, maximum: int, current: int) -> None:
        self.timeline_scroll.blockSignals(True)
        self.timeline_scroll.setRange(0, maximum)
        self.timeline_scroll.setPageStep(max(1, self.shorts_timeline.width() - self.shorts_timeline.LEFT_MARGIN))
        self.timeline_scroll.setValue(current)
        self.timeline_scroll.setVisible(maximum > 0)
        self.timeline_scroll.blockSignals(False)

    def _timeline_playhead_moved(self, seconds: float) -> None:
        self.player.setPosition(round(self._config.output_to_source_time(seconds) * 1000))

    def _select_timeline_event(self, event_id: str) -> None:
        self._selected_event_id = event_id
        self.shorts_timeline.set_selected(event_id)
        event = self._find_event(event_id)
        if event is not None:
            self.player.setPosition(round(self._config.output_to_source_time(event.start_time) * 1000))

    def _timeline_event_changed(self, event_id: str, start: float, duration: float) -> None:
        event = self._find_event(event_id)
        if event is None:
            return
        event.start_time = start
        if hasattr(event, "duration"):
            event.duration = min(duration, 5.0 if isinstance(event, ShortsEffect) else 120.0)
        self._refresh_events()
        self.config_changed.emit(self._config)
        self.status_changed.emit(f"Timeline item moved to {start:.2f}s.")

    def _update_overlay_count(self) -> None:
        self.overlay_count.setText(f"{len(self._config.overlays)} overlay(s) added")

    # ---- persistence and export -----------------------------------------
    def to_config(self) -> ShortsRenderConfig:
        if self.trim_end.value() and self.trim_start.value() >= self.trim_end.value(): raise ValueError("Trim start must be before trim end.")
        captions = CaptionConfig(file_path=self.caption_edit.text(), style=self.caption_style.currentText(), font=self.caption_font.text() or "Arial", font_size=self.caption_font_size.value(), bold=self.caption_bold.isChecked(), position=self.caption_position.currentText(), vertical_offset=self.caption_offset.value(), outline=self.caption_outline.value(), shadow=self.caption_shadow.value(), background_box=self.caption_box.isChecked())
        checks = self.readiness_checks
        values = self._config.model_dump()
        values.update({
            "input_path": self.source_edit.text(), "output_path": self._output_path, "start_time": self.trim_start.value(), "end_time": self.trim_end.value(),
            "resolution": self.resolution_combo.currentText(), "fps": int(self.fps_combo.currentText()), "layout_mode": self.layout_combo.currentText(), "show_safe_area": self.safe_check.isChecked(),
            "hook_enabled": self.hook_check.isChecked(), "hook_duration": self.hook_duration.value(), "hook_strength": self.hook_strength.currentText(), "auto_visuals": self.visual_check.isChecked(), "visual_frequency": self.visual_frequency.currentText(), "preset": self.preset_combo.currentText(),
            "captions": captions.model_dump(), "voiceover_path": self.voice_edit.text(), "voiceover_start": self.voice_start.value(), "voiceover_volume": self.voice_volume.value() / 100.0, "source_volume": self.source_volume.value() / 100.0, "ducking_enabled": self.duck_check.isChecked(), "voiceover_fade_in": self.voice_fade_in.value(), "voiceover_fade_out": self.voice_fade_out.value(),
            "music_path": self.music_edit.text(), "music_start": self.music_start.value(), "music_volume": self.music_volume.value() / 100.0, "music_loop": self.music_loop.isChecked(), "music_fade_in": self.music_fade_in.value(), "music_fade_out": self.music_fade_out.value(), "auto_sfx": self.auto_sfx_check.isChecked(), "audio_enhancement": self.audio_enhancement.currentText(),
            "original_voice_confirmed": checks[0].isChecked(), "source_rights_confirmed": checks[3].isChecked(), "asset_rights_confirmed": checks[4].isChecked(), "creative_decisions_confirmed": checks[6].isChecked(), "reviewed_before_upload": checks[8].isChecked(), "third_party_watermark": self.watermark_check.isChecked(),
        })
        self._config = ShortsRenderConfig.model_validate(values); self.config_changed.emit(self._config); return self._config

    def set_config(self, config: ShortsRenderConfig) -> None:
        self._config = config.model_copy(deep=True)
        self.source_edit.setText(config.input_path); self._output_path = config.output_path
        self.output_edit.setText(self._output_path)
        self.trim_start.setValue(config.start_time); self.trim_end.setMaximum(max(config.source_duration, config.end_time, 1.0)); self.trim_end.setValue(config.end_time)
        self.resolution_combo.setCurrentText(config.resolution); self.layout_combo.setCurrentText(config.layout_mode); self.fps_combo.setCurrentText(str(config.fps)); self.safe_check.setChecked(config.show_safe_area)
        self.hook_check.setChecked(config.hook_enabled); self.hook_duration.setValue(config.hook_duration); self.hook_strength.setCurrentText(config.hook_strength); self.visual_check.setChecked(config.auto_visuals); self.visual_frequency.setCurrentText(config.visual_frequency); self.preset_combo.setCurrentText(config.preset)
        self.caption_edit.setText(config.captions.file_path); self.caption_style.setCurrentText(config.captions.style); self.caption_font.setText(config.captions.font); self.caption_font_size.setValue(config.captions.font_size); self.caption_bold.setChecked(config.captions.bold); self.caption_position.setCurrentText(config.captions.position); self.caption_offset.setValue(config.captions.vertical_offset); self.caption_outline.setValue(config.captions.outline); self.caption_shadow.setValue(config.captions.shadow); self.caption_box.setChecked(config.captions.background_box)
        self.voice_edit.setText(config.voiceover_path); self.voice_start.setValue(config.voiceover_start); self.voice_volume.setValue(round(config.voiceover_volume * 100)); self.source_volume.setValue(round(config.source_volume * 100)); self.duck_check.setChecked(config.ducking_enabled); self.voice_fade_in.setValue(config.voiceover_fade_in); self.voice_fade_out.setValue(config.voiceover_fade_out)
        self.music_edit.setText(config.music_path); self.music_start.setValue(config.music_start); self.music_volume.setValue(round(config.music_volume * 100)); self.music_loop.setChecked(config.music_loop); self.music_fade_in.setValue(config.music_fade_in); self.music_fade_out.setValue(config.music_fade_out); self.auto_sfx_check.setChecked(config.auto_sfx); self.audio_enhancement.setCurrentText(config.audio_enhancement)
        states = [config.original_voice_confirmed, bool(config.captions.file_path), bool(config.effects), config.source_rights_confirmed, config.asset_rights_confirmed, False, config.creative_decisions_confirmed, not config.third_party_watermark, config.reviewed_before_upload]
        for checkbox, checked in zip(self.readiness_checks, states): checkbox.setChecked(checked)
        self.watermark_check.setChecked(config.third_party_watermark)
        if config.input_path and Path(config.input_path).exists(): self.player.setSource(QUrl.fromLocalFile(config.input_path))
        self._update_overlay_count(); self._refresh_events(); self._update_readiness()

    def reset(self) -> None:
        self.player.stop(); self.player.setSource(QUrl()); self.set_config(ShortsRenderConfig()); self.status_changed.emit("Shorts Studio reset.")

    def _load_global_defaults(self) -> None:
        settings = QSettings("PersonalVideoEditor", "ShortsStudio")
        caption_style = str(settings.value("caption_style", "Bold Shorts"))
        self.caption_style.setCurrentText(caption_style)
        default_cta = Path(str(settings.value("default_cta", "")))
        if default_cta.is_file() and not self._config.overlays:
            self._config.overlays.append(ShortsOverlay(kind="cta", path=str(default_cta), start_time=7.0, duration=3.0, position="Bottom Center", scale=0.38, chroma_key=default_cta.suffix.lower() in {".mp4", ".mov", ".webm"}))
            self._update_overlay_count(); self._refresh_events()

    def _choose_output(self) -> bool:
        suggested = self._output_path or (str(self._config.suggested_output_path()) if self._config.suggested_output_path() else "short.mp4")
        path, _ = QFileDialog.getSaveFileName(self, "Export Short", suggested, "MP4 Video (*.mp4)")
        if path:
            if not path.lower().endswith(".mp4"): path += ".mp4"
            self._output_path = path
            self.output_edit.setText(path)
            QSettings("PersonalVideoEditor", "ShortsStudio").setValue("last_output_dir", str(Path(path).parent))
            return True
        return False

    def _export(self) -> None:
        if self.ffmpeg_path is None: QMessageBox.warning(self, "FFmpeg Not Found", "FFmpeg was not found. Install FFmpeg and restart the application."); return
        # Always ask where to save first. Choosing a filename and pressing Save
        # in the dialog confirms the destination and immediately starts export.
        if not self._choose_output(): return
        try: config = self.to_config()
        except ValueError as exc: QMessageBox.warning(self, "Cannot Export Short", str(exc)); return
        self.export_btn.setEnabled(False); self.export_btn.setText("EXPORTING...")
        self.export_progress_bar.setValue(0)
        self.export_progress_label.setText("Starting export...")
        self.export_progress_container.show()
        self.status_changed.emit("Starting Short export...")
        self._render_worker = ShortsRenderWorker(self.ffmpeg_path, config)
        self._render_worker.progress.connect(self._render_progress)
        self._render_worker.stage.connect(self._render_stage); self._render_worker.log.connect(lambda line: self.status_changed.emit(line[-160:]))
        self._render_worker.finished_ok.connect(self._render_finished); self._render_worker.failed.connect(self._render_failed); self._render_worker.start()

    def _render_progress(self, value: float) -> None:
        percent = max(0, min(100, round(value * 100)))
        self.export_progress_bar.setValue(percent)
        self.status_changed.emit(f"Exporting Short... {percent}%")

    def _render_stage(self, stage: str) -> None:
        self.export_progress_label.setText(stage)
        self.status_changed.emit(stage)

    def _render_finished(self, output: str) -> None:
        self.export_btn.setEnabled(True); self.export_btn.setText("EXPORT")
        self.export_progress_bar.setValue(100)
        self.export_progress_label.setText("Export complete")
        self.player.setSource(QUrl.fromLocalFile(output)); self.status_changed.emit(f"Short exported: {output}")
        QMessageBox.information(self, "Short Exported", f"Your Short was created successfully:\n{output}")
        self.export_progress_container.hide()

    def _render_failed(self, message: str) -> None:
        self.export_btn.setEnabled(True); self.export_btn.setText("EXPORT")
        self.export_progress_container.hide()
        QMessageBox.critical(self, "Short Render Failed", message)

    def cancel_render(self) -> None:
        if self._render_worker is not None and self._render_worker.isRunning(): self._render_worker.cancel(); self._render_worker.wait(3000)
        self.export_btn.setEnabled(True); self.export_btn.setText("EXPORT"); self.export_progress_container.hide(); self.status_changed.emit("Short export cancelled")

    def shutdown(self) -> None:
        if self._render_worker is not None and self._render_worker.isRunning(): self._render_worker.cancel(); self._render_worker.wait(3000)

    def _update_readiness(self, *_args) -> None:
        checked = sum(item.isChecked() for item in self.readiness_checks)
        if self.watermark_check.isChecked(): checked = max(0, checked - 1)
        level = "Strong" if checked >= 8 else "Medium" if checked >= 5 else "Low"
        color = {"Strong": "#3FB950", "Medium": "#D29922", "Low": "#F85149"}[level]
        self.readiness_label.setText(f"Readiness: {level} ({checked}/9)"); self.readiness_label.setStyleSheet(f"font-size: 14pt; font-weight: 800; color: {color};")
