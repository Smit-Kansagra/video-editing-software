from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from personal_video_editor.ui.shorts_timeline import ShortsTimeline, ShortsTimelineItem


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_timeline_uses_full_duration_and_separate_media_lanes(app: QApplication) -> None:
    timeline = ShortsTimeline()
    timeline.resize(900, 260)
    timeline.set_items([
        ShortsTimelineItem("sticker", "Stickers", "Reaction", 10, 4),
        ShortsTimelineItem("green", "Green Screen", "Subscribe", 25, 5),
        ShortsTimelineItem("sfx", "SFX", "Impact", 15, 0.05),
    ], duration=120)
    assert timeline._time_to_x(60) == pytest.approx((timeline.LEFT_MARGIN + timeline.width()) / 2)
    assert {item.lane for item in timeline._items} == {"Stickers", "Green Screen", "SFX"}


def test_overlapping_items_are_stacked_so_both_remain_visible(app: QApplication) -> None:
    timeline = ShortsTimeline()
    timeline.set_items([
        ShortsTimelineItem("one", "Stickers", "One", 4, 5),
        ShortsTimelineItem("two", "Stickers", "Two", 5, 2),
        ShortsTimelineItem("three", "Stickers", "Three", 9, 1),
    ], duration=20)
    rows = timeline._pack_lane("Stickers")
    assert len(rows) == 2
    assert {item.event_id for row in rows for item in row} == {"one", "two", "three"}


def test_zoom_provides_horizontal_scroll_for_long_video(app: QApplication) -> None:
    timeline = ShortsTimeline()
    timeline.resize(700, 220)
    timeline.set_items([], duration=600)
    timeline.set_zoom(4)
    assert timeline.zoom() == 4
    assert timeline._maximum_scroll() > 0
