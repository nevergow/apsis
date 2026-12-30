"""Automated unit & Qt regressions for drag-resizable lane heights & equal-height reset (Roadmap 3.8)."""
from __future__ import annotations

from pathlib import Path

import fast_blf_core as core
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from gui import plot_lane_heights
from test_dbc_enum_gui import KEYS, _hover, _mount, _move_mouse, _workspace, app as app
from test_dbc_enum_native import recording as recording
from tests.test_dbc_filter import _click_menu_action


def test_lane_height_state_ratios_min_clamp_and_reset():
    state = plot_lane_heights.LaneHeightState(min_height=48.0)
    ids = ["a", "b", "c"]
    assert not state.has_custom(ids)
    eq = state.heights_for(ids, 300.0)
    assert eq == pytest.approx([100.0, 100.0, 100.0])

    # Drag separator 0 down by +40px -> only lane a grows
    dragged = state.apply_drag(ids, eq, 0, 40.0)
    assert dragged == pytest.approx([140.0, 100.0, 100.0])
    assert state.has_custom(ids)

    # Window resize to 600px preserves exact relative ratios (140:100:100 -> 280:200:200)
    resized = state.heights_for(ids, 600.0)
    assert resized == pytest.approx([280.0, 200.0, 200.0])

    # Dragging excessively enforces minimum lane height (48px)
    extreme = state.apply_drag(ids, dragged, 1, -999.0)
    assert extreme == pytest.approx([140.0, 48.0, 100.0])
    assert state.heights_for(ids, 300.0) == pytest.approx(extreme)
    restored = plot_lane_heights.LaneHeightState()
    restored.load_dict(state.to_dict())
    assert restored.heights_for(ids, 300.0) == pytest.approx(extreme)
    assert restored.heights_for(ids[::-1], 300.0) == pytest.approx(extreme[::-1])
    last = restored.apply_drag(ids, extreme, 2, 80.0, base_height=300.0)
    assert last == pytest.approx([140, 48, 180])
    assert restored.heights_for(ids, 300.0) == pytest.approx(last)

    # Reset equal clears custom ratios
    assert state.reset_equal() is True
    assert not state.has_custom(ids)
    assert state.heights_for(ids, 300.0) == pytest.approx([100.0, 100.0, 100.0])


def test_gui_lane_separator_drag_persists_across_resize_and_cursor_and_resets(app, recording, tmp_path: Path):
    cfg = dict(recording, cache_dir=str(tmp_path / "cache"), time_format="relative_s")
    with _workspace(app) as ws:
        session = core.open_plot_session(cfg)
        _mount(ws, app, session=session, cfg=cfg, keys=KEYS)
        assert not ws.canvas.has_custom_lane_heights()
        assert not ws.btn_equal_lanes.isVisible()

        rects_before = ws.canvas._lane_group_rects()
        assert len(rects_before) >= 3
        sep_y = round(0.5 * (rects_before[0][2].bottom() + rects_before[1][2].top()))
        sep_x = round(rects_before[0][2].center().x())

        # Hover over separator -> SplitVCursor
        _move_mouse(ws.canvas, QPoint(sep_x, sep_y))
        app.processEvents()
        assert ws.canvas.cursor().shape() == Qt.CursorShape.SplitVCursor

        # Drag separator down by +45px -> only lane 0 grows, the scroll range absorbs the difference
        start_pt = QPoint(sep_x, sep_y)
        end_pt = QPoint(sep_x, sep_y + 45)
        QTest.mousePress(ws.canvas, Qt.MouseButton.LeftButton, pos=start_pt)
        QTest.mouseMove(ws.canvas, end_pt)
        QTest.mouseRelease(ws.canvas, Qt.MouseButton.LeftButton, pos=end_pt)
        app.processEvents()

        assert ws.canvas.has_custom_lane_heights()
        assert ws.btn_equal_lanes.isVisible()
        rects_after = ws.canvas._lane_group_rects()
        h0_after = rects_after[0][2].height()
        h1_after = rects_after[1][2].height()
        assert h0_after == pytest.approx(rects_before[0][2].height() + 45.0)
        for old, new in zip(rects_before[1:], rects_after[1:], strict=True):
            assert new[2].height() == pytest.approx(old[2].height())
            assert new[2].top() == pytest.approx(old[2].top() + 45.0)
        assert ws.scroll.verticalScrollBar().maximum() >= 45
        ratio_after = h0_after / max(1.0, h1_after)

        # Cursor moves, window resize, and async repaint keep relative height ratio!
        ws.canvas.set_ab_mode(True)
        _hover(ws.canvas, 0.5)
        ws.resize(1320, 740)
        ws.canvas._invalidate_layout()
        app.processEvents()
        rects_resized = ws.canvas._lane_group_rects()
        ratio_resized = rects_resized[0][2].height() / max(1.0, rects_resized[1][2].height())
        assert ratio_resized == pytest.approx(ratio_after, rel=0.08)

        # Reset via context menu "恢复等高"
        click_pt = QPoint(round(rects_resized[0][2].center().x()), round(rects_resized[0][2].center().y()))
        ws.canvas._last_context_pos = click_pt.toPointF()
        _click_menu_action(
            lambda: ws._on_canvas_context_menu(ws.canvas.mapToGlobal(click_pt)),
            lambda menu: next(
                (a for a in menu.actions() if ("恢复等高" in a.text() or "Reset Equal Heights" in a.text())),
                None,
            ),
        )
        app.processEvents()
        assert not ws.canvas.has_custom_lane_heights()
        assert not ws.btn_equal_lanes.isVisible()
        rects_reset = ws.canvas._lane_group_rects()
        assert rects_reset[0][2].height() == pytest.approx(rects_reset[1][2].height(), abs=2.0)

        # Drag again and reset via toolbar button
        sep_y2 = round(0.5 * (rects_reset[0][2].bottom() + rects_reset[1][2].top()))
        QTest.mousePress(ws.canvas, Qt.MouseButton.LeftButton, pos=QPoint(sep_x, sep_y2))
        QTest.mouseMove(ws.canvas, QPoint(sep_x, sep_y2 + 35))
        QTest.mouseRelease(ws.canvas, Qt.MouseButton.LeftButton, pos=QPoint(sep_x, sep_y2 + 35))
        app.processEvents()
        assert ws.btn_equal_lanes.isVisible()
        QTest.mouseClick(ws.btn_equal_lanes, Qt.MouseButton.LeftButton)
        app.processEvents()
        assert not ws.canvas.has_custom_lane_heights()
        assert not ws.btn_equal_lanes.isVisible()


@pytest.mark.parametrize("mode", ["lanes", "unit_lanes"])
def test_independent_lane_shrink_and_grow_across_scroll_threshold(app, mode):
    with _workspace(app) as ws:
        series = [
            dict(channel=1, message="M", signal=f"S{i}", unit=f"u{i}",
                 t=[0.0, 1.0], min=[0.0, 1.0], max=[0.0, 1.0], mean=[0.0, 1.0])
            for i in range(4)
        ]
        _mount(ws, app, static=dict(t_min=0.0, t_max=1.0, series=series))
        ws.apply_mode(mode)
        app.processEvents()
        canvas = ws.canvas
        layout = canvas._lane_group_rects if mode == "lanes" else canvas._unit_lane_rects
        bar = ws.scroll.verticalScrollBar()

        def drag(idx, dy):
            rects = [row[2] for row in layout()]
            start = QPoint(round(rects[idx].center().x()), round(rects[idx].bottom()))
            QTest.mousePress(canvas, Qt.LeftButton, pos=start)
            for offset in (dy // 2, dy):
                QTest.mouseMove(canvas, start + QPoint(0, offset), 10)
            QTest.mouseRelease(canvas, Qt.LeftButton, pos=start + QPoint(0, dy))
            app.processEvents()
            for i, (_, _, rect, *_) in enumerate(layout()):
                assert rect.height() == pytest.approx(rects[i].height() + (dy if i == idx else 0))
                assert rect.top() == pytest.approx(rects[i].top() + (dy if i > idx else 0))

        assert bar.maximum() == 0
        drag(1, -30)
        assert bar.maximum() == 0
        drag(0, 70)
        assert bar.maximum() == 40
        bar.setValue(bar.maximum())
        drag(3, -15)
        assert bar.maximum() == 25
        canvas.reset_lane_heights()
        app.processEvents()
        assert bar.maximum() == 0
        assert len({row[2].height() for row in layout()}) == 1
