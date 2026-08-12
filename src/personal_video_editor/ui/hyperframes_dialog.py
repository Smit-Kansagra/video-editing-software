"""HyperFrames composition manager embedded in the desktop editor."""

from __future__ import annotations

from pathlib import Path
import socket

from PySide6.QtCore import QProcess, QSettings, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QTextCursor
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from personal_video_editor.services.hyperframes import (
    HYPERFRAMES_FORMATS,
    HYPERFRAMES_FPS,
    HYPERFRAMES_QUALITIES,
    HYPERFRAMES_TEMPLATES,
    default_render_path,
    detect_environment,
    doctor_args,
    init_args,
    inspect_args,
    lint_args,
    preview_args,
    process_command,
    render_args,
    studio_url,
    validate_project,
)


class HyperFramesDialog(QDialog):
    """Create, validate, preview, render, and import HyperFrames compositions."""

    clip_ready = Signal(str, str)  # rendered path, import target

    def __init__(self, parent=None, *, embedded: bool = False) -> None:
        super().__init__(parent)
        self._embedded = embedded
        if embedded:
            self.setWindowFlags(Qt.WindowType.Widget)
            self.setMinimumSize(0, 0)
        else:
            self.setWindowTitle("HyperFrames Studio")
            self.setMinimumSize(760, 680)
            self.resize(840, 760)
        self._environment = detect_environment()
        self._operation = ""
        self._pending_project: Path | None = None
        self._expected_output: Path | None = None
        self._preview_port = 0
        self._preview_opened = False
        self._process = QProcess(self)
        self._process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._process.readyReadStandardOutput.connect(self._read_output)
        self._process.started.connect(self._process_started)
        self._process.finished.connect(self._process_finished)
        self._process.errorOccurred.connect(self._process_error)
        self._build_ui()
        self._load_settings()
        self._refresh_environment_label()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        intro = QLabel(
            "Build HTML/GSAP motion graphics, title cards, animated captions, "
            "overlays, and transitions; then render them to media for this editor."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.environment_label = QLabel()
        self.environment_label.setWordWrap(True)
        layout.addWidget(self.environment_label)

        project_group = QGroupBox("COMPOSITION PROJECT")
        project_form = QFormLayout(project_group)
        project_row = QHBoxLayout()
        self.project_edit = QLineEdit()
        self.project_edit.setObjectName("hyperframesProjectPath")
        self.project_edit.textChanged.connect(self._project_changed)
        browse_btn = QPushButton("Browse")
        browse_btn.clicked.connect(self._browse_project)
        project_row.addWidget(self.project_edit, 1)
        project_row.addWidget(browse_btn)
        project_form.addRow("Folder", project_row)

        create_row = QHBoxLayout()
        self.template_combo = QComboBox()
        self.template_combo.addItems(HYPERFRAMES_TEMPLATES)
        self.template_combo.setCurrentText("product-promo")
        create_btn = QPushButton("CREATE PROJECT")
        create_btn.setObjectName("primaryButton")
        create_btn.clicked.connect(self._create_project)
        open_btn = QPushButton("Open Folder")
        open_btn.clicked.connect(self._open_project_folder)
        create_row.addWidget(self.template_combo, 1)
        create_row.addWidget(create_btn)
        create_row.addWidget(open_btn)
        project_form.addRow("Template", create_row)
        layout.addWidget(project_group)

        checks_group = QGroupBox("QUALITY CHECKS & PREVIEW")
        checks_layout = QHBoxLayout(checks_group)
        doctor_btn = QPushButton("DOCTOR")
        doctor_btn.clicked.connect(self._run_doctor)
        lint_btn = QPushButton("LINT")
        lint_btn.clicked.connect(lambda: self._run_project_command("lint", lint_args()))
        inspect_btn = QPushButton("INSPECT LAYOUT")
        inspect_btn.clicked.connect(lambda: self._run_project_command("inspect", inspect_args()))
        preview_btn = QPushButton("OPEN PREVIEW")
        preview_btn.setObjectName("primaryButton")
        preview_btn.clicked.connect(self._start_preview)
        checks_layout.addWidget(doctor_btn)
        checks_layout.addWidget(lint_btn)
        checks_layout.addWidget(inspect_btn)
        checks_layout.addWidget(preview_btn)
        layout.addWidget(checks_group)

        render_group = QGroupBox("RENDER & IMPORT")
        render_form = QFormLayout(render_group)
        options_row = QHBoxLayout()
        self.quality_combo = QComboBox()
        self.quality_combo.addItems(HYPERFRAMES_QUALITIES)
        self.quality_combo.setCurrentText("standard")
        self.fps_combo = QComboBox()
        self.fps_combo.addItems([str(value) for value in HYPERFRAMES_FPS])
        self.fps_combo.setCurrentText("30")
        self.format_combo = QComboBox()
        self.format_combo.addItems(HYPERFRAMES_FORMATS)
        self.format_combo.currentTextChanged.connect(self._format_changed)
        options_row.addWidget(QLabel("Quality"))
        options_row.addWidget(self.quality_combo)
        options_row.addWidget(QLabel("FPS"))
        options_row.addWidget(self.fps_combo)
        options_row.addWidget(QLabel("Format"))
        options_row.addWidget(self.format_combo)
        render_form.addRow(options_row)

        output_row = QHBoxLayout()
        self.output_edit = QLineEdit()
        self.output_edit.setObjectName("hyperframesOutputPath")
        output_btn = QPushButton("Choose")
        output_btn.clicked.connect(self._choose_output)
        output_row.addWidget(self.output_edit, 1)
        output_row.addWidget(output_btn)
        render_form.addRow("Output", output_row)

        self.import_combo = QComboBox()
        if self._embedded:
            self.import_combo.addItem("AI plan full-frame B-roll", "ai-broll")
            self.import_combo.addItem("AI plan overlay / transparent WebM", "ai-overlay")
        else:
            self.import_combo.addItem("Editor source", "editor")
            self.import_combo.addItem("Shorts source", "shorts")
            self.import_combo.addItem("Shorts overlay", "shorts-overlay")
            self.import_combo.addItem("Render only", "none")
        render_form.addRow("After render", self.import_combo)
        self.render_btn = QPushButton("RENDER WITH HYPERFRAMES")
        self.render_btn.setObjectName("accentGreenButton")
        self.render_btn.clicked.connect(self._render)
        render_form.addRow(self.render_btn)
        layout.addWidget(render_group)

        status_row = QHBoxLayout()
        self.status_label = QLabel("Ready")
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.stop_btn = QPushButton("STOP")
        self.stop_btn.setObjectName("accentRedButton")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop_process)
        status_row.addWidget(self.status_label)
        status_row.addWidget(self.progress, 1)
        status_row.addWidget(self.stop_btn)
        layout.addLayout(status_row)

        self.log_edit = QTextEdit()
        self.log_edit.setObjectName("hyperframesLog")
        self.log_edit.setReadOnly(True)
        self.log_edit.setPlaceholderText("HyperFrames command output appears here.")
        layout.addWidget(self.log_edit, 1)

        if not self._embedded:
            close_row = QHBoxLayout()
            close_btn = QPushButton("Close")
            close_btn.clicked.connect(self.close)
            close_row.addStretch()
            close_row.addWidget(close_btn)
            layout.addLayout(close_row)

    def _load_settings(self) -> None:
        settings = QSettings("PersonalVideoEditor", "HyperFrames")
        project = str(settings.value("project_dir", ""))
        if project:
            self.project_edit.setText(project)
        self.template_combo.setCurrentText(str(settings.value("template", "product-promo")))
        self.quality_combo.setCurrentText(str(settings.value("quality", "standard")))
        self.fps_combo.setCurrentText(str(settings.value("fps", "30")))
        self.format_combo.setCurrentText(str(settings.value("format", "mp4")))
        target = str(settings.value("import_target", "editor"))
        index = self.import_combo.findData(target)
        if index >= 0:
            self.import_combo.setCurrentIndex(index)

    def _save_settings(self) -> None:
        settings = QSettings("PersonalVideoEditor", "HyperFrames")
        settings.setValue("project_dir", self.project_edit.text())
        settings.setValue("template", self.template_combo.currentText())
        settings.setValue("quality", self.quality_combo.currentText())
        settings.setValue("fps", self.fps_combo.currentText())
        settings.setValue("format", self.format_combo.currentText())
        settings.setValue("import_target", self.import_combo.currentData())

    def _refresh_environment_label(self) -> None:
        if self._environment.available:
            self.environment_label.setText(
                "Node and npx found. HyperFrames requires Node.js 22+ and uses local Chrome and FFmpeg. "
                "The first command may download the HyperFrames npm package."
            )
            self.environment_label.setStyleSheet("color: #3FB950;")
        else:
            self.environment_label.setText(
                "Node.js 22+ with npx is required. Install it, then reopen this dialog."
            )
            self.environment_label.setStyleSheet("color: #F85149;")

    def _project_dir(self) -> Path:
        return Path(self.project_edit.text().strip())

    def _project_problems(self) -> list[str]:
        return validate_project(self._project_dir())

    def _project_changed(self, _value: str) -> None:
        if not self.output_edit.text().strip() and self.project_edit.text().strip():
            self.output_edit.setText(
                str(default_render_path(self._project_dir(), self.format_combo.currentText()))
            )

    def _browse_project(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, "Choose HyperFrames Project", self.project_edit.text()
        )
        if path:
            self.project_edit.setText(path)
            self.output_edit.setText(
                str(default_render_path(Path(path), self.format_combo.currentText()))
            )

    def _create_project(self) -> None:
        parent = QFileDialog.getExistingDirectory(self, "Choose Parent Folder")
        if not parent:
            return
        name, accepted = QInputDialog.getText(self, "New HyperFrames Project", "Project name:")
        safe_name = name.strip()
        if not accepted or not safe_name:
            return
        if any(char in safe_name for char in '<>:"/\\|?*'):
            QMessageBox.warning(self, "Invalid Name", "Use a simple folder name without path characters.")
            return
        target = Path(parent) / safe_name
        if target.exists():
            QMessageBox.warning(self, "Folder Exists", "Choose a new project name.")
            return
        self._pending_project = target
        self._start_process(
            "init",
            init_args(target, self.template_combo.currentText()),
            Path(parent),
        )

    def _open_project_folder(self) -> None:
        project = self._project_dir()
        if not project.is_dir():
            QMessageBox.warning(self, "No Project", "Choose a project folder first.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(project)))

    def _run_project_command(self, operation: str, arguments: list[str]) -> None:
        problems = self._project_problems()
        if problems:
            QMessageBox.warning(self, "Invalid HyperFrames Project", "\n".join(problems))
            return
        self._start_process(operation, arguments, self._project_dir())

    def _run_doctor(self) -> None:
        cwd = self._project_dir() if self._project_dir().is_dir() else Path.cwd()
        self._start_process("doctor", doctor_args(), cwd)

    def _start_preview(self) -> None:
        problems = self._project_problems()
        if problems:
            QMessageBox.warning(self, "Invalid HyperFrames Project", "\n".join(problems))
            return
        self._preview_port = self._free_port()
        self._preview_opened = False
        self._start_process("preview", preview_args(self._preview_port), self._project_dir())

    def _choose_output(self) -> None:
        output_format = self.format_combo.currentText()
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Render HyperFrames Composition",
            self.output_edit.text(),
            f"{output_format.upper()} Video (*.{output_format})",
        )
        if path:
            suffix = f".{output_format}"
            if not path.lower().endswith(suffix):
                path += suffix
            self.output_edit.setText(path)

    def _format_changed(self, output_format: str) -> None:
        current = self.output_edit.text().strip()
        if current:
            self.output_edit.setText(str(Path(current).with_suffix(f".{output_format}")))
        elif self.project_edit.text().strip():
            self.output_edit.setText(str(default_render_path(self._project_dir(), output_format)))

    def _render(self) -> None:
        problems = self._project_problems()
        if problems:
            QMessageBox.warning(self, "Invalid HyperFrames Project", "\n".join(problems))
            return
        output_format = self.format_combo.currentText()
        output_text = self.output_edit.text().strip()
        output = Path(output_text) if output_text else default_render_path(self._project_dir(), output_format)
        output = output.with_suffix(f".{output_format}")
        output.parent.mkdir(parents=True, exist_ok=True)
        self.output_edit.setText(str(output))
        self._expected_output = output
        self._start_process(
            "render",
            render_args(
                output,
                quality=self.quality_combo.currentText(),
                fps=int(self.fps_combo.currentText()),
                output_format=output_format,
            ),
            self._project_dir(),
        )

    def _start_process(self, operation: str, arguments: list[str], cwd: Path) -> None:
        if self._process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.information(self, "HyperFrames Busy", "Stop the current command first.")
            return
        try:
            program, process_args = process_command(self._environment, arguments)
        except RuntimeError as exc:
            QMessageBox.warning(self, "HyperFrames Unavailable", str(exc))
            return
        self._operation = operation
        self.log_edit.clear()
        self.status_label.setText(f"Starting {operation}...")
        self.progress.setRange(0, 0)
        self.stop_btn.setEnabled(True)
        self.render_btn.setEnabled(False)
        self._process.setWorkingDirectory(str(cwd))
        self._process.start(program, process_args)

    def _process_started(self) -> None:
        self.status_label.setText(f"HyperFrames {self._operation} running...")
        if self._operation == "preview" and not self._preview_opened:
            self._preview_opened = True
            url = QUrl(studio_url(self._project_dir(), self._preview_port))
            QTimer.singleShot(1600, lambda: QDesktopServices.openUrl(url))

    def _read_output(self) -> None:
        text = bytes(self._process.readAllStandardOutput()).decode("utf-8", errors="replace")
        if text:
            self.log_edit.moveCursor(QTextCursor.MoveOperation.End)
            self.log_edit.insertPlainText(text)
            self.log_edit.ensureCursorVisible()

    def _process_finished(self, exit_code: int, _exit_status) -> None:
        self._read_output()
        operation = self._operation
        self.progress.setRange(0, 1)
        self.progress.setValue(1 if exit_code == 0 else 0)
        self.stop_btn.setEnabled(False)
        self.render_btn.setEnabled(True)
        self.status_label.setText(
            f"HyperFrames {operation} completed." if exit_code == 0 else f"HyperFrames {operation} failed."
        )
        if exit_code == 0 and operation == "init" and self._pending_project is not None:
            self.project_edit.setText(str(self._pending_project))
            self.output_edit.setText(
                str(default_render_path(self._pending_project, self.format_combo.currentText()))
            )
        elif exit_code == 0 and operation == "render":
            output = self._expected_output
            if output is not None and output.is_file():
                target = str(self.import_combo.currentData())
                if target != "none":
                    self.clip_ready.emit(str(output), target)
                QMessageBox.information(self, "HyperFrames Rendered", f"Created:\n{output}")
            else:
                QMessageBox.warning(self, "Render Output Missing", "HyperFrames exited successfully, but the output file was not found.")
        elif exit_code != 0 and operation != "preview":
            QMessageBox.warning(self, "HyperFrames Failed", "Review the command output for details. Try HyperFrames Doctor if the runtime is incomplete.")
        self._pending_project = None
        self._expected_output = None
        self._operation = ""
        self._save_settings()

    def _process_error(self, _error) -> None:
        if self._process.state() == QProcess.ProcessState.NotRunning:
            self.status_label.setText(f"Could not start HyperFrames: {self._process.errorString()}")
            self.progress.setRange(0, 1)
            self.stop_btn.setEnabled(False)
            self.render_btn.setEnabled(True)

    def _stop_process(self) -> None:
        if self._process.state() == QProcess.ProcessState.NotRunning:
            return
        self.status_label.setText("Stopping HyperFrames...")
        self._process.terminate()
        if not self._process.waitForFinished(1500):
            self._process.kill()

    def shutdown(self) -> None:
        """Persist settings and stop work when an embedded parent closes."""

        self._save_settings()
        self._stop_process()

    @staticmethod
    def _free_port() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])

    def closeEvent(self, event) -> None:  # noqa: N802
        self.shutdown()
        super().closeEvent(event)
