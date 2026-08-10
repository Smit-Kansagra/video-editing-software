"""Edit Plan Panel implementation for Personal AI Video Editor."""

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QFrame,
    QButtonGroup,
)
from PySide6.QtCore import Qt, Signal, QSize

from personal_video_editor.parser.edit_plan_parser import parse_edit_plan, to_card_dict

# Hardcoded 10-entry sample edit plan as a constant
DEMO_EDIT_PLAN = """04:11.251
Snake reveal par snap zoom, dark vignette
low suspense drone

04:14.554–04:26.967
Snake confrontation par 0.85x slow-motion, slight shake; duration preserve karo
Fast heartbeat + tension riser; lunge par impact hit

05:33.733–05:39.539
Digging/search close-up par tracking zoom
Soft scratching/digging SFX

05:59.359–06:03.663
Feeding/search shot par subtle punch-in
Light crunch + scratching SFX

06:38.298–06:42.702
Group pose par gentle zoom; final frame ko 0.35 sec hold karo
Soft pop + very light camera-click

06:42.702–06:51.811
Water sequence par smooth push-in, subtle reflection enhancement
Water ambience + light splashes

06:54.614–07:00.620
Running/dust sequence par 1.20x speed ramp, duration preserve karo
Fast footsteps + two short whooshes

07:09.629–07:19.639
Sunset burrow par slow cinematic zoom, warmer grade
Soft wind + emotional music rise

07:19.639–07:29.649
Empty tunnel par gradual vignette, slight slow push-in
Cave ambience + very low rumble

07:29.649–07:36.256
Family exit/walk par smooth push-in
Soft footsteps + hopeful chime"""


class EditCardWidget(QFrame):
    """A visual card displaying a single parsed edit operation."""

    preview_requested = Signal(dict)
    edit_requested = Signal(dict)
    duplicate_requested = Signal(dict)
    delete_requested = Signal(dict)
    toggle_requested = Signal(dict, bool)

    def __init__(self, operation_data: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("cardFrame")
        self.data = operation_data
        self._init_ui()

    @staticmethod
    def _effect_names(effects: list) -> str:
        """Render effect entries (dict {effect_type, parameters} or legacy string)."""
        names = []
        for e in effects:
            if isinstance(e, dict):
                name = e.get("effect_type", "")
                params = e.get("parameters") or {}
                if params:
                    name += f" {params}"
                names.append(name)
            else:
                names.append(str(e))
        return ", ".join(n for n in names if n)

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # Header: Checkbox + Timestamp Range + Status Badge
        header_layout = QHBoxLayout()
        header_layout.setSpacing(6)

        self.checkbox = QCheckBoxForCard(self.data["scene_label"], self.data["enabled"])
        self.checkbox.toggled.connect(self._on_toggle)
        header_layout.addWidget(self.checkbox, stretch=1)

        # Time range display
        time_text = (
            f"{self.data['start']} – {self.data['end']}"
            if self.data["end"]
            else self.data["start"]
        )
        self.time_label = QLabel(time_text)
        self.time_label.setToolTip("Active time range")
        self.time_label.setStyleSheet(
            "font-family: Consolas, monospace; color: #58A6FF; "
            "font-weight: bold; background-color: #1C2333; "
            "padding: 2px 6px; border-radius: 4px;"
        )
        header_layout.addWidget(self.time_label)

        # Status badge
        self.status_badge = QLabel()
        status = self.data["status"]
        if status == "valid":
            self.status_badge.setText("● Valid")
            self.status_badge.setStyleSheet("color: #3FB950; font-weight: bold; font-size: 9pt;")
        elif status == "warning":
            self.status_badge.setText("● Warning")
            self.status_badge.setStyleSheet("color: #D29922; font-weight: bold; font-size: 9pt;")
        else:
            self.status_badge.setText("● Invalid")
            self.status_badge.setStyleSheet("color: #F85149; font-weight: bold; font-size: 9pt;")
        header_layout.addWidget(self.status_badge)

        layout.addLayout(header_layout)

        # Warnings block if warnings exist
        if self.data["warning_messages"]:
            warn_box = QFrame()
            warn_box.setStyleSheet(
                "background-color: #211D17; border-left: 3px solid #D29922; border-radius: 2px;"
            )
            warn_layout = QVBoxLayout(warn_box)
            warn_layout.setContentsMargins(8, 6, 8, 6)
            warn_layout.setSpacing(2)
            for msg in self.data["warning_messages"]:
                lbl = QLabel(f"⚠️ {msg}")
                lbl.setStyleSheet("color: #D29922; font-size: 9pt;")
                lbl.setWordWrap(True)
                warn_layout.addWidget(lbl)
            layout.addWidget(warn_box)

        # Info lines (Visual & Audio summaries)
        details_layout = QVBoxLayout()
        details_layout.setSpacing(4)

        if self.data["visual_effects"] or self.data["raw_visual"]:
            vis_txt = self._effect_names(self.data["visual_effects"]) if self.data["visual_effects"] else self.data["raw_visual"]
            if self.data["speed"]:
                vis_txt += f" ({self.data['speed']})"
            if self.data["hold"]:
                vis_txt += f" ({self.data['hold']})"
            if self.data["preserve_duration"]:
                vis_txt += " [Preserve Duration]"
            vis_lbl = QLabel(f"<b>Visual:</b> {vis_txt}")
            vis_lbl.setStyleSheet("color: #E6EDF3; font-size: 9.5pt;")
            vis_lbl.setWordWrap(True)
            details_layout.addWidget(vis_lbl)

        if self.data["audio_effects"] or self.data["raw_audio"]:
            aud_txt = self._effect_names(self.data["audio_effects"]) if self.data["audio_effects"] else self.data["raw_audio"]
            aud_lbl = QLabel(f"<b>Audio:</b> {aud_txt}")
            aud_lbl.setStyleSheet("color: #BC8CFF; font-size: 9.5pt;")
            aud_lbl.setWordWrap(True)
            details_layout.addWidget(aud_lbl)

        layout.addLayout(details_layout)

        # Actions buttons bottom row
        actions_layout = QHBoxLayout()
        actions_layout.setSpacing(6)

        self.btn_preview = QPushButton("▶ Preview")
        self.btn_preview.setToolTip("Quick render segment preview")
        self.btn_preview.setFixedWidth(80)
        self.btn_preview.setStyleSheet("font-size: 8.5pt; padding: 3px 6px;")
        self.btn_preview.clicked.connect(lambda: self.preview_requested.emit(self.data))

        self.btn_edit = QPushButton("✏ Edit")
        self.btn_edit.setToolTip("Modify timestamps or instructions")
        self.btn_edit.setFixedWidth(65)
        self.btn_edit.setStyleSheet("font-size: 8.5pt; padding: 3px 6px;")
        self.btn_edit.clicked.connect(lambda: self.edit_requested.emit(self.data))

        self.btn_duplicate = QPushButton("📋 Duplicate")
        self.btn_duplicate.setToolTip("Duplicate this segment")
        self.btn_duplicate.setFixedWidth(85)
        self.btn_duplicate.setStyleSheet("font-size: 8.5pt; padding: 3px 6px;")
        self.btn_duplicate.clicked.connect(lambda: self.duplicate_requested.emit(self.data))

        self.btn_delete = QPushButton("🗑 Delete")
        self.btn_delete.setToolTip("Delete this operation")
        self.btn_delete.setFixedWidth(65)
        self.btn_delete.setStyleSheet("font-size: 8.5pt; padding: 3px 6px;")
        self.btn_delete.clicked.connect(lambda: self.delete_requested.emit(self.data))

        actions_layout.addWidget(self.btn_preview)
        actions_layout.addWidget(self.btn_edit)
        actions_layout.addWidget(self.btn_duplicate)
        actions_layout.addStretch()
        actions_layout.addWidget(self.btn_delete)

        layout.addLayout(actions_layout)

    def _on_toggle(self, checked: bool) -> None:
        self.toggle_requested.emit(self.data, checked)


class QCheckBoxForCard(QPushButton):
    """A toggle button behaving like a checkable box for the edit cards."""

    toggled = Signal(bool)

    def __init__(self, label: str, checked: bool) -> None:
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFlat(True)
        self.setStyleSheet(
            "QPushButton { text-align: left; font-weight: bold; border: none; padding: 0px; background: transparent; }"
            "QPushButton:checked { color: #E6EDF3; }"
            "QPushButton:unchecked { color: #8B949E; text-decoration: line-through; }"
        )
        self.setText(f"☑ {label}" if checked else f"☐ {label}")
        self.clicked.connect(self._handle_click)

    def _handle_click(self) -> None:
        checked = self.isChecked()
        self.setText(f"☑ {self.text()[2:]}" if checked else f"☐ {self.text()[2:]}")
        self.toggled.emit(checked)


class EditPlanPanel(QWidget):
    """Right-hand panel containing text parser inputs, filtering, and operation list."""

    parse_completed = Signal(list)  # Emitted when text parsing completes
    operation_toggled = Signal(str, bool)
    operation_deleted = Signal(str)
    operation_duplicated = Signal(str)
    operation_edit_clicked = Signal(str)
    operation_preview_clicked = Signal(str)

    def minimumSizeHint(self) -> QSize:
        """Allow the inspector to retain a compact NLE-style width."""
        return QSize(340, 560)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.operations_list: list[dict] = []
        self._init_ui()

    def _init_ui(self) -> None:
        # Main layout
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 8)
        main_layout.setSpacing(8)

        # 1. Header Label
        header = QFrame()
        header.setObjectName("panelHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(12, 0, 8, 0)
        header_lbl = QLabel("AI EDIT CONTROLS")
        header_layout.addWidget(header_lbl)
        header_layout.addStretch()
        header_layout.addWidget(QLabel("≡"))
        main_layout.addWidget(header)

        # 2. Text Input Section
        input_lbl = QLabel("  INSTRUCTIONS")
        input_lbl.setStyleSheet("color: #8B949E; font-weight: 500;")
        main_layout.addWidget(input_lbl)

        self.text_edit = QPlainTextEdit()
        self.text_edit.setPlaceholderText(
            "Paste your timestamp-based editing plan here...\n\n"
            "Example:\n"
            "04:11.251\n"
            "Snake reveal par snap zoom, dark vignette\n"
            "low suspense drone"
        )
        self.text_edit.setMinimumHeight(150)
        self.text_edit.setMaximumHeight(210)
        self.text_edit.setObjectName("instructionEditor")
        main_layout.addWidget(self.text_edit)

        # Button row for text area
        btn_row = QHBoxLayout()
        self.parse_plan_btn = QPushButton("Parse Edit Plan")
        self.parse_plan_btn.setObjectName("primaryButton")
        self.parse_plan_btn.setToolTip("Translate plain text plan to discrete editing cards")

        self.add_manual_btn = QPushButton("+ Add Edit Manually")
        self.add_manual_btn.setToolTip("Insert a new blank edit card")

        self.load_demo_btn = QPushButton("Load Demo")
        self.load_demo_btn.setToolTip("Load the 10-entry Hinglish/English sample edit plan")

        btn_row.addWidget(self.parse_plan_btn)
        btn_row.addWidget(self.add_manual_btn)
        btn_row.addWidget(self.load_demo_btn)
        main_layout.addLayout(btn_row)

        # 3. Filter Bar Section
        filter_layout = QHBoxLayout()
        filter_layout.setSpacing(4)

        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)

        self.btn_all = QPushButton("All")
        self.btn_all.setCheckable(True)
        self.btn_all.setChecked(True)
        self.btn_group.addButton(self.btn_all)

        self.btn_visual = QPushButton("Visual")
        self.btn_visual.setCheckable(True)
        self.btn_group.addButton(self.btn_visual)

        self.btn_audio = QPushButton("Audio")
        self.btn_audio.setCheckable(True)
        self.btn_group.addButton(self.btn_audio)

        self.btn_warning = QPushButton("Warning")
        self.btn_warning.setCheckable(True)
        self.btn_group.addButton(self.btn_warning)

        self.btn_invalid = QPushButton("Invalid")
        self.btn_invalid.setCheckable(True)
        self.btn_group.addButton(self.btn_invalid)

        self.btn_disabled = QPushButton("Disabled")
        self.btn_disabled.setCheckable(True)
        self.btn_group.addButton(self.btn_disabled)

        filter_layout.addWidget(self.btn_all)
        filter_layout.addWidget(self.btn_visual)
        filter_layout.addWidget(self.btn_audio)
        filter_layout.addWidget(self.btn_warning)
        filter_layout.addWidget(self.btn_invalid)
        filter_layout.addWidget(self.btn_disabled)
        filter_layout.addStretch()

        self.count_label = QLabel("0 edits")
        self.count_label.setStyleSheet("color: #8B949E; font-weight: bold;")
        filter_layout.addWidget(self.count_label)
        main_layout.addLayout(filter_layout)

        # 4. Scrollable Edit Cards area
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setObjectName("cardScrollArea")

        self.scroll_widget = QWidget()
        self.cards_layout = QVBoxLayout(self.scroll_widget)
        self.cards_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.cards_layout.setContentsMargins(5, 5, 5, 5)
        self.cards_layout.setSpacing(8)

        # Empty state display inside the scroll list
        self.empty_state_label = QLabel("No edits yet. Paste an editing plan and click Parse.")
        self.empty_state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_state_label.setWordWrap(True)
        self.empty_state_label.setStyleSheet("color: #8B949E; font-style: italic; font-size: 11pt;")
        self.cards_layout.addWidget(self.empty_state_label)

        self.scroll_area.setWidget(self.scroll_widget)
        main_layout.addWidget(self.scroll_area, stretch=1)

        # 5. Bottom Action Bar Section
        bottom_action_layout = QVBoxLayout()
        bottom_action_layout.setSpacing(10)

        implement_row = QHBoxLayout()
        self.implement_selected_btn = QPushButton("Implement Selected")
        self.implement_selected_btn.setToolTip("Process and render only the selected edits")

        self.implement_all_btn = QPushButton("Implement All Edits")
        self.implement_all_btn.setObjectName("primaryButton")
        self.implement_all_btn.setToolTip("Process, build graph, render and validate all enabled edits")
        self.implement_all_btn.setStyleSheet("font-size: 11pt; padding: 8px 16px;")

        implement_row.addWidget(self.implement_selected_btn, stretch=1)
        implement_row.addWidget(self.implement_all_btn, stretch=2)
        bottom_action_layout.addLayout(implement_row)

        # Separator line
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setFrameShadow(QFrame.Shadow.Sunken)
        sep.setStyleSheet(f"background-color: #30363D; height: 1px;")
        bottom_action_layout.addWidget(sep)

        project_row = QHBoxLayout()
        self.save_project_btn = QPushButton("Save Project")
        self.save_project_btn.setToolTip("Save all operations and project status as JSON")

        self.load_project_btn = QPushButton("Load Project")
        self.load_project_btn.setToolTip("Restore project operations and state from JSON")

        project_row.addWidget(self.save_project_btn)
        project_row.addWidget(self.load_project_btn)
        bottom_action_layout.addLayout(project_row)

        main_layout.addLayout(bottom_action_layout)

        # Setup button logic connections
        self.load_demo_btn.clicked.connect(self.load_demo_text)
        self.parse_plan_btn.clicked.connect(self._on_parse_clicked)
        self.btn_group.buttonClicked.connect(self._apply_filter)

        # Track list of action buttons that require a loaded video
        self.action_buttons = [
            self.implement_selected_btn,
            self.implement_all_btn,
            self.save_project_btn,
            self.load_project_btn,
            self.add_manual_btn,
            self.parse_plan_btn,
            self.load_demo_btn,
        ]

        # Disable project-level action buttons until a video is explicitly loaded
        self.set_actions_enabled(False)

    def set_actions_enabled(self, enabled: bool) -> None:
        """Toggle accessibility of project editing and implementation actions."""
        for btn in self.action_buttons:
            btn.setEnabled(enabled)

    def get_edit_text(self) -> str:
        """Return the text inside the edit plan plain text area."""
        return self.text_edit.toPlainText()

    def set_edit_count(self, count: int) -> None:
        """Update the count status label on the filter bar."""
        self.count_label.setText(f"{count} edit{'s' if count != 1 else ''}")

    def clear_cards(self) -> None:
        """Remove all edit cards from the scroll list."""
        for i in reversed(range(self.cards_layout.count())):
            item = self.cards_layout.itemAt(i)
            widget = item.widget()
            if widget is not self.empty_state_label:
                if widget is not None:
                    widget.deleteLater()
        self.empty_state_label.setVisible(True)
        self.set_edit_count(0)

    def load_demo_text(self) -> None:
        """Inject the 10-entry Hinglish/English sample text into the input field."""
        self.text_edit.setPlainText(DEMO_EDIT_PLAN)

    def populate_cards(self, operations: list[dict]) -> None:
        """Instantiate card widgets for each operation dictionary."""
        self.clear_cards()
        self.operations_list = operations

        if not operations:
            self.empty_state_label.setVisible(True)
            self.set_edit_count(0)
            return

        self.empty_state_label.setVisible(False)
        self.set_edit_count(len(operations))

        for op in operations:
            card = EditCardWidget(op)
            # Propagate events
            card.preview_requested.connect(self._on_card_preview)
            card.edit_requested.connect(self._on_card_edit)
            card.duplicate_requested.connect(self._on_card_duplicate)
            card.delete_requested.connect(self._on_card_delete)
            card.toggle_requested.connect(self._on_card_toggle)
            self.cards_layout.addWidget(card)

    def _on_parse_clicked(self) -> None:
        """Parse the plain text edit plan and populate visual cards."""
        text = self.get_edit_text()
        operations = parse_edit_plan(text)
        card_dicts = [to_card_dict(op) for op in operations]
        self.populate_cards(card_dicts)
        self.parse_completed.emit(card_dicts)

    def _apply_filter(self) -> None:
        """Filter operations list according to selection in the filter bar."""
        checked_button = self.btn_group.checkedButton()
        if not checked_button:
            return
        filter_text = checked_button.text().lower()

        # Update cards layout based on visibility filter
        count = 0
        for i in range(self.cards_layout.count()):
            item = self.cards_layout.itemAt(i)
            widget = item.widget()
            if isinstance(widget, EditCardWidget):
                show = False
                if filter_text == "all":
                    show = True
                elif filter_text == "visual":
                    show = len(widget.data["visual_effects"]) > 0
                elif filter_text == "audio":
                    show = len(widget.data["audio_effects"]) > 0
                elif filter_text == "warning":
                    show = widget.data["status"] == "warning"
                elif filter_text == "invalid":
                    show = widget.data["status"] == "invalid"
                elif filter_text == "disabled":
                    show = not widget.data["enabled"]

                widget.setVisible(show)
                if show:
                    count += 1
        self.set_edit_count(count)


    def _on_card_preview(self, op: dict) -> None:
        self.operation_preview_clicked.emit(op["id"])

    def _on_card_edit(self, op: dict) -> None:
        self.operation_edit_clicked.emit(op["id"])

    def _on_card_duplicate(self, op: dict) -> None:
        # Create duplicate in data list
        new_op = op.copy()
        new_op["id"] = f"op_dup_{len(self.operations_list)}"
        new_op["scene_label"] = f"{op['scene_label']} (Copy)"
        idx = next((i for i, o in enumerate(self.operations_list) if o["id"] == op["id"]), len(self.operations_list))
        self.operations_list.insert(idx + 1, new_op)
        self.populate_cards(self.operations_list)
        self.operation_duplicated.emit(op["id"])

    def _on_card_delete(self, op: dict) -> None:
        # Remove from data list
        self.operations_list = [o for o in self.operations_list if o["id"] != op["id"]]
        self.populate_cards(self.operations_list)
        self.operation_deleted.emit(op["id"])

    def _on_card_toggle(self, op: dict, checked: bool) -> None:
        # Update inside list
        for o in self.operations_list:
            if o["id"] == op["id"]:
                o["enabled"] = checked
                break
        self.operation_toggled.emit(op["id"], checked)
