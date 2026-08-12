"""Interactive, duration-scaled timeline for Shorts Studio events."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPen, QPolygonF, QWheelEvent
from PySide6.QtWidgets import QWidget


@dataclass(frozen=True)
class ShortsTimelineItem:
    event_id: str
    lane: str
    label: str
    start: float
    duration: float
    enabled: bool = True


class ShortsTimeline(QWidget):
    """Draw and directly edit every Shorts event against the full video time."""

    event_selected = Signal(str)
    event_changed = Signal(str, float, float)
    playhead_moved = Signal(float)
    scroll_metrics_changed = Signal(int, int)

    LANES = ("Video", "Visual", "Stickers", "Green Screen", "SFX")
    COLORS = {
        "Video": QColor("#3A4452"),
        "Visual": QColor("#4D7EDB"),
        "Stickers": QColor("#D29922"),
        "Green Screen": QColor("#2EA043"),
        "SFX": QColor("#A879FF"),
    }
    LEFT_MARGIN = 104
    TOP_MARGIN = 30
    LANE_HEIGHT = 34
    MIN_DURATION = 0.05

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[ShortsTimelineItem] = []
        self._duration = 1.0
        self._playhead = 0.0
        self._zoom = 1.0
        self._scroll_offset = 0
        self._selected_id = ""
        self._source_label = "Source video"
        self._hit_rects: dict[str, QRectF] = {}
        self._drag: tuple[str, str, float, float, float] | None = None
        self.setMinimumHeight(self.TOP_MARGIN + len(self.LANES) * self.LANE_HEIGHT + 12)
        self.setMouseTracking(True)

    def set_items(self, items: list[ShortsTimelineItem], duration: float) -> None:
        self._items = items
        self._duration = max(0.05, duration)
        if self._selected_id and not any(item.event_id == self._selected_id for item in items):
            self._selected_id = ""
        packed_rows = sum(max(1, len(self._pack_lane(lane))) for lane in self.LANES)
        self.setMinimumHeight(self.TOP_MARGIN + packed_rows * self.LANE_HEIGHT + 12)
        self._update_scroll_metrics()
        self.update()

    def set_playhead(self, seconds: float) -> None:
        self._playhead = self._clamp_time(seconds)
        self.update()

    def set_source_label(self, label: str) -> None:
        self._source_label = label or "Source video"
        self.update()

    def set_selected(self, event_id: str) -> None:
        self._selected_id = event_id
        self.update()

    def set_zoom(self, zoom: float) -> None:
        self._zoom = max(1.0, min(float(zoom), 20.0))
        self._update_scroll_metrics()
        self.update()

    def zoom(self) -> float:
        return self._zoom

    def set_scroll_offset(self, offset: int) -> None:
        self._scroll_offset = max(0, min(int(offset), self._maximum_scroll()))
        self.scroll_metrics_changed.emit(self._maximum_scroll(), self._scroll_offset)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#15181D"))
        self._draw_ruler(painter)
        self._hit_rects.clear()
        y = self.TOP_MARGIN
        for lane in self.LANES:
            rows = self._pack_lane(lane)
            self._draw_lane(painter, lane, rows, y)
            y += max(1, len(rows)) * self.LANE_HEIGHT
        self._draw_playhead(painter)

    def _draw_ruler(self, painter: QPainter) -> None:
        painter.fillRect(0, 0, self.LEFT_MARGIN, self.height(), QColor("#1F2329"))
        painter.setFont(QFont("Consolas", 8))
        visible_duration = self._duration / self._zoom
        rough_step = visible_duration / 8
        steps = (0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600)
        step = next((value for value in steps if value >= rough_step), steps[-1])
        first = int(self._x_to_time(self.LEFT_MARGIN) // step) * step
        value = max(0.0, first)
        painter.setPen(QPen(QColor("#68707C"), 1))
        while value <= self._duration + step:
            x = self._time_to_x(value)
            if self.LEFT_MARGIN <= x <= self.width():
                painter.drawLine(round(x), self.TOP_MARGIN - 8, round(x), self.height())
                painter.drawText(round(x) + 3, 14, self._format_time(value))
            value += step

    def _draw_lane(self, painter: QPainter, lane: str, rows: list[list[ShortsTimelineItem]], y: int) -> None:
        lane_height = max(1, len(rows)) * self.LANE_HEIGHT
        lane_index = self.LANES.index(lane)
        painter.fillRect(
            QRectF(self.LEFT_MARGIN, y, max(0, self.width() - self.LEFT_MARGIN), lane_height),
            QColor("#191D23") if lane_index % 2 == 0 else QColor("#171A20"),
        )
        painter.setPen(QColor("#B7C0CC"))
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
        painter.drawText(QRectF(7, y, self.LEFT_MARGIN - 12, self.LANE_HEIGHT), Qt.AlignmentFlag.AlignVCenter, lane)
        if lane == "Video":
            x1 = self._time_to_x(0.0)
            x2 = self._time_to_x(self._duration)
            rect = QRectF(x1, y + 5, max(12.0, x2 - x1), self.LANE_HEIGHT - 10)
            painter.setPen(QPen(QColor("#0D1117"), 1))
            painter.setBrush(self.COLORS["Video"])
            painter.drawRoundedRect(rect, 4, 4)
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(rect.adjusted(7, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter, self._source_label)
        for row_index, row in enumerate(rows):
            for item in row:
                self._draw_item(painter, item, y + row_index * self.LANE_HEIGHT)

    def _draw_item(self, painter: QPainter, item: ShortsTimelineItem, y: float) -> None:
        x1 = self._time_to_x(item.start)
        if item.lane == "SFX":
            rect = QRectF(x1 - 8, y + 7, 16, 20)
        else:
            x2 = self._time_to_x(min(self._duration, item.start + item.duration))
            rect = QRectF(x1, y + 5, max(12.0, x2 - x1), self.LANE_HEIGHT - 10)
        if rect.right() < self.LEFT_MARGIN or rect.left() > self.width():
            return
        color = self.COLORS[item.lane]
        if not item.enabled:
            color.setAlpha(85)
        selected = item.event_id == self._selected_id
        painter.setPen(QPen(QColor("#FFFFFF") if selected else QColor("#0D1117"), 2 if selected else 1))
        painter.setBrush(color)
        if item.lane == "SFX":
            center = rect.center()
            painter.drawPolygon(QPolygonF([
                QPointF(center.x(), rect.top()), QPointF(rect.right(), center.y()),
                QPointF(center.x(), rect.bottom()), QPointF(rect.left(), center.y()),
            ]))
        else:
            painter.drawRoundedRect(rect, 4, 4)
            painter.fillRect(QRectF(rect.left(), rect.top() + 5, 3, rect.height() - 10), QColor("#FFFFFF"))
            painter.fillRect(QRectF(rect.right() - 3, rect.top() + 5, 3, rect.height() - 10), QColor("#FFFFFF"))
        painter.setPen(QColor("#FFFFFF"))
        painter.setFont(QFont("Segoe UI", 8))
        text_rect = rect.adjusted(6, 0, -4, 0)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter, item.label)
        self._hit_rects[item.event_id] = rect.adjusted(-4, -3, 4, 3)

    def _draw_playhead(self, painter: QPainter) -> None:
        x = self._time_to_x(self._playhead)
        if self.LEFT_MARGIN <= x <= self.width():
            painter.setPen(QPen(QColor("#4CC2FF"), 2))
            painter.drawLine(round(x), self.TOP_MARGIN - 9, round(x), self.height())
            painter.setBrush(QColor("#4CC2FF"))
            painter.drawPolygon(QPolygonF([QPointF(x - 5, self.TOP_MARGIN - 10), QPointF(x + 5, self.TOP_MARGIN - 10), QPointF(x, self.TOP_MARGIN - 3)]))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point = event.position()
        for item in reversed(self._items):
            rect = self._hit_rects.get(item.event_id)
            if rect is None or not rect.contains(point):
                continue
            self._selected_id = item.event_id
            self.event_selected.emit(item.event_id)
            edge = "move"
            if item.lane != "SFX" and abs(point.x() - rect.left()) <= 8:
                edge = "start"
            elif item.lane != "SFX" and abs(point.x() - rect.right()) <= 8:
                edge = "end"
            self._drag = (item.event_id, edge, self._x_to_time(point.x()), item.start, item.duration)
            self.update()
            return
        value = self._clamp_time(self._x_to_time(point.x()))
        self._playhead = value
        self.playhead_moved.emit(value)
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag is None:
            return
        event_id, edge, pressed_at, original_start, original_duration = self._drag
        current = self._x_to_time(event.position().x())
        delta = current - pressed_at
        if edge == "move":
            move_duration = 0.0 if self._lane_for(event_id) == "SFX" else original_duration
            start = min(max(0.0, original_start + delta), max(0.0, self._duration - move_duration))
            duration = original_duration
        elif edge == "start":
            end = original_start + original_duration
            start = min(max(0.0, original_start + delta), end - self.MIN_DURATION)
            duration = end - start
        else:
            start = original_start
            duration = min(max(self.MIN_DURATION, original_duration + delta), self._duration - start)
        start = self._snap(start)
        duration = self._snap_duration(duration)
        self._replace_item(event_id, start, duration)
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag is None:
            return
        event_id = self._drag[0]
        self._drag = None
        item = next((candidate for candidate in self._items if candidate.event_id == event_id), None)
        if item is not None:
            self.event_changed.emit(event_id, item.start, item.duration)
        event.accept()

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802
        anchor_time = self._x_to_time(event.position().x())
        self.set_zoom(self._zoom * (1.2 if event.angleDelta().y() > 0 else 1 / 1.2))
        anchor_x = self.LEFT_MARGIN + anchor_time / self._duration * self._content_width()
        self.set_scroll_offset(round(anchor_x - event.position().x()))
        event.accept()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._update_scroll_metrics()

    def _replace_item(self, event_id: str, start: float, duration: float) -> None:
        self._items = [
            ShortsTimelineItem(
                item.event_id, item.lane, item.label, start, duration, item.enabled
            ) if item.event_id == event_id else item
            for item in self._items
        ]

    def _lane_for(self, event_id: str) -> str:
        item = next((candidate for candidate in self._items if candidate.event_id == event_id), None)
        return item.lane if item is not None else ""

    def _pack_lane(self, lane: str) -> list[list[ShortsTimelineItem]]:
        """Stack overlaps so every event remains visible and selectable."""
        candidates = sorted(
            (item for item in self._items if item.lane == lane),
            key=lambda item: (item.start, item.start + item.duration),
        )
        rows: list[list[ShortsTimelineItem]] = []
        row_ends: list[float] = []
        for item in candidates:
            end = item.start + max(0.05, item.duration)
            for index, row_end in enumerate(row_ends):
                if item.start >= row_end:
                    rows[index].append(item)
                    row_ends[index] = end
                    break
            else:
                rows.append([item])
                row_ends.append(end)
        return rows

    def _time_to_x(self, seconds: float) -> float:
        return self.LEFT_MARGIN + seconds / self._duration * self._content_width() - self._scroll_offset

    def _x_to_time(self, x: float) -> float:
        return (x - self.LEFT_MARGIN + self._scroll_offset) / self._content_width() * self._duration

    def _content_width(self) -> float:
        return max(1.0, self.width() - self.LEFT_MARGIN) * self._zoom

    def _maximum_scroll(self) -> int:
        viewport = max(1, self.width() - self.LEFT_MARGIN)
        return max(0, round(viewport * self._zoom - viewport))

    def _update_scroll_metrics(self) -> None:
        maximum = self._maximum_scroll()
        self._scroll_offset = min(self._scroll_offset, maximum)
        self.scroll_metrics_changed.emit(maximum, self._scroll_offset)

    def _clamp_time(self, seconds: float) -> float:
        return min(max(0.0, seconds), self._duration)

    @staticmethod
    def _snap(seconds: float) -> float:
        return round(round(seconds * 30) / 30, 3)

    @classmethod
    def _snap_duration(cls, seconds: float) -> float:
        return max(cls.MIN_DURATION, cls._snap(seconds))

    @staticmethod
    def _format_time(seconds: float) -> str:
        minutes, remainder = divmod(max(0.0, seconds), 60)
        return f"{int(minutes):02d}:{remainder:04.1f}"
