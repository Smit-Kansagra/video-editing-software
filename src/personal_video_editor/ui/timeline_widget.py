"""Custom QPainter timeline widget with edit ranges, playhead, and zoom."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QBrush
from PySide6.QtWidgets import QWidget

from personal_video_editor.utils.time_utils import format_ms, format_ms_short, parse_time_to_ms


class TimelineWidget(QWidget):
    """Draws edit operation ranges on a time axis.

    Features: colored range bars, SFX point markers, a synced playhead,
    draggable range boundaries with frame snapping, zoom via the wheel, and
    visual overlap warnings.
    """

    playhead_moved = Signal(int)      # ms
    range_changed = Signal(str, int, int)  # op_id, start_ms, end_ms

    _COLOR_MAP = {
        "visual": QColor("#58A6FF"),
        "audio": QColor("#BC8CFF"),
        "mixed": QColor("#3FB950"),
        "overlap": QColor("#F85149"),
    }
    _FRAME_MS = 33  # ~30fps snap

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._operations: list[dict] = []
        self._tracks: Optional[list[dict]] = None
        self._playhead_ms: int = 0
        self._duration_ms: int = 0
        self._zoom: float = 1.0
        self._left_margin = 60
        self._top_margin = 24
        self._row_h = 28
        self._drag: Optional[tuple[str, str, int]] = None  # (op_id, edge, offset_ms)
        self.setMinimumHeight(120)
        self.setMouseTracking(True)

    # ── Public API ──────────────────────────────────────────────────────
    def set_operations(self, operations: list[dict]) -> None:
        self._operations = operations
        self._tracks = None  # single-track view (legacy)
        self.update()

    def set_tracks(self, track_data: list[dict]) -> None:
        """Render one lane per track (multi-track view, STEP 5 data support)."""
        self._tracks = track_data
        self.update()

    def set_duration(self, duration_ms: int) -> None:
        self._duration_ms = max(duration_ms, 1)
        self.update()

    def set_playhead(self, ms: int) -> None:
        self._playhead_ms = max(0, ms)
        self.update()

    def _ms_to_x(self, ms: int) -> float:
        total_w = max(self.width() - self._left_margin, 1)
        duration = max(self._duration_ms, 1)
        # Clamp to the timeline span so a large/out-of-range position can never
        # produce a coordinate that overflows the 32-bit int passed to QPainter.
        ms = max(0.0, min(float(ms), float(duration)))
        return self._left_margin + (ms / duration) * total_w * self._zoom

    # ── Painting ────────────────────────────────────────────────────────
    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Background
        painter.fillRect(self.rect(), QColor("#161B22"))

        # Time ruler
        self._draw_ruler(painter)
        if self._tracks is not None:
            self._draw_tracks(painter)
        else:
            self._draw_operations(painter)
        self._draw_playhead(painter)

    def _draw_ruler(self, painter: QPainter) -> None:
        painter.setPen(QPen(QColor("#30363D"), 1))
        painter.drawLine(self._left_margin, self._top_margin - 4, self.width(), self._top_margin - 4)
        painter.setFont(QFont("Consolas", 8))

        # ~8 ticks across the visible range
        visible_ms = self._duration_ms / self._zoom
        step_ms = max(visible_ms / 8, 1000)
        tick_ms = step_ms
        painter.setPen(QPen(QColor("#8B949E"), 1))
        ms = 0
        while ms <= self._duration_ms:
            x = int(self._ms_to_x(ms))
            painter.drawLine(x, self._top_margin - 4, x, self._top_margin + 4)
            painter.drawText(x + 3, self._top_margin + 14, format_ms_short(ms))
            ms += tick_ms
        _ = tick_ms

    def _draw_operations(self, painter: QPainter) -> None:
        row = 0
        for op in self._operations:
            start = parse_time_to_ms(op.get("start", ""))
            end = parse_time_to_ms(op.get("end", ""))
            if start is None or end is None:
                continue
            y = self._top_margin + 12 + row * (self._row_h + 4)
            self._draw_op_bar(painter, op, y)
            row += 1

    def _draw_tracks(self, painter: QPainter) -> None:
        """Draw one lane per track (multi-track view)."""
        lane_h = self._row_h + 4
        y = self._top_margin + 12
        for track in self._tracks:
            # Track label in the left gutter.
            painter.setPen(QPen(QColor("#8B949E"), 1))
            painter.setFont(QFont("Segoe UI", 7))
            label = track.get("name") or track.get("type", "")
            painter.drawText(4, y + self._row_h // 2, label)
            for op in track.get("operations", []):
                start = parse_time_to_ms(op.get("start", ""))
                end = parse_time_to_ms(op.get("end", ""))
                if start is None or end is None:
                    continue
                self._draw_op_bar(painter, op, y)
            y += lane_h

    def _draw_op_bar(self, painter: QPainter, op: dict, y: float) -> None:
        """Draw a single operation's range bar centered on row ``y``."""
        start = parse_time_to_ms(op.get("start", ""))
        end = parse_time_to_ms(op.get("end", ""))
        if start is None or end is None:
            return
        x1 = self._ms_to_x(start)
        x2 = self._ms_to_x(end)
        if x2 < self._left_margin or x1 > self.width():
            return

        color = self._color_for(op)
        rect = QRectF(x1, y, max(x2 - x1, 3), self._row_h)
        painter.setPen(QPen(QColor("#0D1117"), 1))
        painter.setBrush(QBrush(color))
        painter.drawRoundedRect(rect, 4, 4)

        # Scene label
        painter.setPen(QPen(QColor("#E6EDF3"), 1))
        painter.setFont(QFont("Segoe UI", 8))
        painter.drawText(rect.adjusted(6, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter,
                         op.get("scene_label", ""))

        # Drag handles
        painter.setBrush(QBrush(QColor("#F0F6FC")))
        painter.drawRect(QRectF(x1 - 2, y + self._row_h // 2 - 6, 4, 12))
        painter.drawRect(QRectF(x2 - 2, y + self._row_h // 2 - 6, 4, 12))

    def _color_for(self, op: dict) -> QColor:
        if self._overlaps(op):
            return self._COLOR_MAP["overlap"]
        if op.get("visual_effects") and op.get("audio_effects"):
            return self._COLOR_MAP["mixed"]
        if op.get("visual_effects"):
            return self._COLOR_MAP["visual"]
        return self._COLOR_MAP["audio"]

    def _overlaps(self, op: dict) -> bool:
        s = parse_time_to_ms(op.get("start", ""))
        e = parse_time_to_ms(op.get("end", ""))
        if s is None or e is None:
            return False
        for other in self._operations:
            if other is op:
                continue
            os = parse_time_to_ms(other.get("start", ""))
            oe = parse_time_to_ms(other.get("end", ""))
            if os is None or oe is None:
                continue
            if s < oe and os < e:
                return True
        return False

    def _draw_playhead(self, painter: QPainter) -> None:
        x = int(self._ms_to_x(self._playhead_ms))
        if x < self._left_margin - 10 or x > self.width() + 10:
            return  # playhead outside the visible bar; skip to avoid overflow/crash
        painter.setPen(QPen(QColor("#FF7B72"), 2))
        painter.drawLine(x, self._top_margin - 4, x, self.height() - 4)

    # ── Interaction ─────────────────────────────────────────────────────
    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        ms = self._x_to_ms(event.position().x())
        for op in self._operations:
            s = parse_time_to_ms(op.get("start", ""))
            e = parse_time_to_ms(op.get("end", ""))
            if s is None or e is None:
                continue
            sx = self._ms_to_x(s)
            ex = self._ms_to_x(e)
            # Edge handles take priority
            if abs(event.position().x() - sx) <= 5:
                self._drag = (op.get("id", ""), "start", ms - s)
                return
            if abs(event.position().x() - ex) <= 5:
                self._drag = (op.get("id", ""), "end", ms - e)
                return
        # Otherwise seek the playhead
        self._playhead_ms = int(self._snap(ms))
        self.playhead_moved.emit(self._playhead_ms)
        self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._drag is None:
            return
        op_id, edge, offset = self._drag
        ms = self._snap(self._x_to_ms(event.position().x()) - offset)
        for op in self._operations:
            if op.get("id") == op_id:
                s = parse_time_to_ms(op.get("start", "")) or 0
                e = parse_time_to_ms(op.get("end", "")) or 0
                if edge == "start":
                    s = min(ms, e - self._FRAME_MS)
                else:
                    e = max(ms, s + self._FRAME_MS)
                op["start"] = format_ms(s)
                op["end"] = format_ms(e)
                self.range_changed.emit(op_id, s, e)
                break
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        self._drag = None

    def wheelEvent(self, event) -> None:
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self._zoom = min(max(self._zoom * factor, 0.5), 20.0)
        self.update()

    # ── Helpers ─────────────────────────────────────────────────────────
    def _x_to_ms(self, x: float) -> int:
        total_w = max(self.width() - self._left_margin, 1)
        return int((x - self._left_margin) / total_w / self._zoom * self._duration_ms)

    def _snap(self, ms: int) -> int:
        return int(round(ms / self._FRAME_MS) * self._FRAME_MS)
