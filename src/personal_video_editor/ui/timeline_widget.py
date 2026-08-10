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
    scroll_metrics_changed = Signal(int, int)  # maximum_px, current_px

    _COLOR_MAP = {
        "visual": QColor("#4D7EDB"),
        "audio": QColor("#8B5FBF"),
        "mixed": QColor("#2D9C8C"),
        "overlap": QColor("#D85B66"),
    }
    _FRAME_MS = 33  # ~30fps snap

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._operations: list[dict] = []
        self._tracks: Optional[list[dict]] = None
        self._playhead_ms: int = 0
        self._duration_ms: int = 0
        self._zoom: float = 1.0
        self._scroll_offset: int = 0
        self._left_margin = 60
        self._top_margin = 24
        self._row_h = 28
        self._drag: Optional[tuple[str, str, int]] = None  # (op_id, edge, offset_ms)
        self._drag_result: Optional[tuple[str, int, int]] = None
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
        self._update_scroll_metrics()
        self.update()

    def set_playhead(self, ms: int) -> None:
        self._playhead_ms = max(0, ms)
        self.update()

    def set_scroll_offset(self, offset: int) -> None:
        """Pan the zoomed timeline horizontally by a pixel offset."""
        maximum = self._maximum_scroll()
        offset = max(0, min(int(offset), maximum))
        if offset == self._scroll_offset:
            return
        self._scroll_offset = offset
        self.update()

    def _ms_to_x(self, ms: int) -> float:
        total_w = max(self.width() - self._left_margin, 1)
        duration = max(self._duration_ms, 1)
        # Clamp to the timeline span so a large/out-of-range position can never
        # produce a coordinate that overflows the 32-bit int passed to QPainter.
        ms = max(0.0, min(float(ms), float(duration)))
        return self._left_margin + (ms / duration) * total_w * self._zoom - self._scroll_offset

    # ── Painting ────────────────────────────────────────────────────────
    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Background
        painter.fillRect(self.rect(), QColor("#171717"))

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
        # Consecutive edits share one horizontal lane. Only edits whose time
        # ranges overlap need to be stacked vertically.
        for row, lane in enumerate(self._pack_lanes(self._operations)):
            y = self._top_margin + 12 + row * (self._row_h + 4)
            for op in lane:
                self._draw_op_bar(painter, op, y)

    def _draw_tracks(self, painter: QPainter) -> None:
        """Draw compact tracks, adding sub-lanes only for overlapping clips."""
        lane_h = self._row_h + 4
        y = self._top_margin + 12
        for track in self._tracks:
            lanes = self._pack_lanes(track.get("operations", [])) or [[]]
            for lane_index, lane in enumerate(lanes):
                if lane_index == 0:
                    painter.setPen(QPen(QColor("#8B949E"), 1))
                    painter.setFont(QFont("Segoe UI", 7))
                    label = track.get("name") or track.get("type", "")
                    painter.drawText(4, y + self._row_h // 2, label)
                for op in lane:
                    self._draw_op_bar(painter, op, y)
                y += lane_h

    def _draw_op_bar(self, painter: QPainter, op: dict, y: float) -> None:
        """Draw a single operation's range bar centered on row ``y``."""
        op_range = self._operation_range(op)
        if op_range is None:
            return
        start, end = op_range
        x1 = self._ms_to_x(start)
        x2 = self._ms_to_x(end)
        if x2 < self._left_margin or x1 > self.width():
            return

        color = self._color_for(op)
        # Very short and point edits stay visible without occupying fake time.
        rect = QRectF(x1, y, max(x2 - x1, 10), self._row_h)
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
        current_range = self._collision_range(op)
        if current_range is None:
            return False
        s, e = current_range
        for other in self._operations:
            if other is op:
                continue
            other_range = self._collision_range(other)
            if other_range is None:
                continue
            os, oe = other_range
            if s < oe and os < e:
                return True
        return False

    def _draw_playhead(self, painter: QPainter) -> None:
        x = int(self._ms_to_x(self._playhead_ms))
        if x < self._left_margin - 10 or x > self.width() + 10:
            return  # playhead outside the visible bar; skip to avoid overflow/crash
        painter.setPen(QPen(QColor("#4CC2FF"), 2))
        painter.drawLine(x, self._top_margin - 4, x, self.height() - 4)

    # ── Interaction ─────────────────────────────────────────────────────
    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        ms = self._x_to_ms(event.position().x())
        for op in self._operations:
            op_range = self._operation_range(op)
            if op_range is None:
                continue
            s, e = op_range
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
                op_range = self._operation_range(op)
                if op_range is None:
                    continue
                s, e = op_range
                if edge == "start":
                    s = min(ms, e - self._FRAME_MS)
                else:
                    e = max(ms, s + self._FRAME_MS)
                op["start"] = format_ms(s)
                op["end"] = format_ms(e)
                # Painting remains live, but the relatively expensive project
                # rebuild is committed once on release rather than for every
                # mouse pixel travelled.
                self._drag_result = (op_id, s, e)
                break
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        self._drag = None
        if self._drag_result is not None:
            self.range_changed.emit(*self._drag_result)
            self._drag_result = None

    def wheelEvent(self, event) -> None:
        cursor_x = event.position().x()
        anchor_ms = self._x_to_ms(cursor_x)
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self._zoom = min(max(self._zoom * factor, 0.5), 20.0)
        # Keep the timestamp under the mouse stationary while the content
        # expands or contracts around it.
        total_w = max(self.width() - self._left_margin, 1)
        anchor_x = self._left_margin + (anchor_ms / max(self._duration_ms, 1)) * total_w * self._zoom
        self._scroll_offset = max(0, min(int(anchor_x - cursor_x), self._maximum_scroll()))
        self._update_scroll_metrics()
        self.update()
        event.accept()

    # ── Helpers ─────────────────────────────────────────────────────────
    def _operation_range(self, op: dict) -> Optional[tuple[int, int]]:
        """Return a drawable range, including for one-timestamp point edits."""
        start = parse_time_to_ms(op.get("start", ""))
        if start is None:
            return None
        end = parse_time_to_ms(op.get("end", ""))
        if end is None or end <= start:
            end = start + 1
        return start, end

    @staticmethod
    def _collision_range(op: dict) -> Optional[tuple[int, int]]:
        """Return the real interval used to decide whether lanes overlap."""
        start = parse_time_to_ms(op.get("start", ""))
        if start is None:
            return None
        end = parse_time_to_ms(op.get("end", ""))
        if end is None or end <= start:
            # One millisecond makes edits at the exact same timestamp collide,
            # while nearby point edits remain side by side.
            end = start + 1
        return start, end

    def _pack_lanes(self, operations: list[dict]) -> list[list[dict]]:
        """Place non-overlapping edits side by side in the fewest lanes."""
        sortable: list[tuple[int, int, dict]] = []
        for op in operations:
            op_range = self._collision_range(op)
            if op_range is not None:
                sortable.append((*op_range, op))
        sortable.sort(key=lambda item: (item[0], item[1]))

        lanes: list[list[dict]] = []
        lane_ends: list[int] = []
        for start, end, op in sortable:
            for lane_index, lane_end in enumerate(lane_ends):
                if start >= lane_end:
                    lanes[lane_index].append(op)
                    lane_ends[lane_index] = end
                    break
            else:
                lanes.append([op])
                lane_ends.append(end)
        return lanes

    def _x_to_ms(self, x: float) -> int:
        total_w = max(self.width() - self._left_margin, 1)
        return int((x - self._left_margin + self._scroll_offset) / total_w / self._zoom * self._duration_ms)

    def _maximum_scroll(self) -> int:
        viewport_w = max(self.width() - self._left_margin, 1)
        return max(0, int(viewport_w * self._zoom - viewport_w))

    def _update_scroll_metrics(self) -> None:
        maximum = self._maximum_scroll()
        self._scroll_offset = min(self._scroll_offset, maximum)
        self.scroll_metrics_changed.emit(maximum, self._scroll_offset)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_scroll_metrics()

    def _snap(self, ms: int) -> int:
        return int(round(ms / self._FRAME_MS) * self._FRAME_MS)
