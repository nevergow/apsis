"""Real Qt tests for Phase 1 Round 3 workspace prototype and shared plot session."""
from __future__ import annotations

import os
from pathlib import Path
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QFontMetrics, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from gui import i18n, main, presets, theme_tokens
from gui.plot_format import ReferenceLine
from gui.plot_selected_list import (
    _SEL_COMPARE_ROLE,
    _SEL_DISAMBIG_ROLE,
    _SEL_VAL_ROLE,
    _SelectedSignalDelegate,
    format_adaptive_value,
)
from gui.workspace_plot_settings import MIXED_TOKEN, PlotSettingsDialog
from test_dbc_enum_gui import _move_mouse


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture
def review(tmp_path, monkeypatch):
    monkeypatch.setenv("FBLF_CONFIG_DIR", str(tmp_path / "config"))
    app = QApplication.instance() or QApplication([])
    language, mode = i18n.get_language_pref(), theme_tokens.get_mode()
    main.load_theme(app, "light")
    presets.save_settings({"language": "zh"})
    w = main.build_main_window(prototype=True)
    w.preview_cache_dir = str(tmp_path / "cache")
    w.quiet_dialogs = True
    w.resize(1366, 768)
    app.processEvents()
    try:
        yield w
    finally:
        w.close()
        app.processEvents()
        i18n.set_language_pref(language)
        main.load_theme(app, mode)


def _wait(predicate) -> None:
    deadline = time.monotonic() + 15.0
    while not predicate():
        assert time.monotonic() < deadline
        QTest.qWait(15)
    QApplication.processEvents()


def test_sidebar_single_header_pin_and_manager_tree_sharing(review) -> None:
    w = review
    ui = w.workspace_prototype
    panel = w.selected_panel
    tree = w.signal_view

    # Feedback 1: Single "信号" header, no internal fold chevron, top-left +, and reused sidebar pin
    assert not w.brand_mark.isVisible() and not w.btn_settings.isVisible()
    assert not w.preview_workspace.btn_legend.isVisible()
    assert not w.blf_panel.isVisible() and not w.external_side_panel.isVisible()
    assert not ui.detail.isEnabled() and ui.guide.isVisible()
    assert panel.parentWidget() is w.preview_sidebar
    assert panel.btn_collapse.text() == "信号"
    assert panel.btn_collapse.icon().isNull()
    panel.set_collapsed(True)
    assert not panel.is_collapsed()
    assert panel._search_wrap.isVisible()
    assert w.btn_pin_sidebar.parentWidget() is panel.btn_collapse.parentWidget()
    assert w.btn_pin_sidebar.isVisible()

    # Pinned -> canvas click keeps sidebar open; Unpinned -> does NOT immediately close, closes on canvas click
    assert w._sidebar_pinned is True
    ev = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(30.0, 30.0),
        QPointF(30.0, 30.0),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    w.eventFilter(w.preview_workspace.canvas, ev)
    QApplication.processEvents()
    assert w._preview_sidebar_open is True

    w.btn_pin_sidebar.click()
    QApplication.processEvents()
    assert w._sidebar_pinned is False
    assert w._preview_sidebar_open is True  # No immediate slam-shut on unpin!
    w.eventFilter(w.preview_workspace.canvas, ev)
    QApplication.processEvents()
    assert w._preview_sidebar_open is False
    w.btn_source_pill.click()
    QApplication.processEvents()
    assert w._preview_sidebar_open is True
    w.btn_pin_sidebar.click()
    QApplication.processEvents()
    assert w._sidebar_pinned is True

    assert ui.commands.manager in w._top_menu_file.actions()
    assert ui.commands.batch in w._top_menu_analysis.actions()
    assert ui.commands.batch.text() == "绘图设置…"
    assert ui.commands.events in w._top_menu_analysis.actions()

    width = w.preview_workspace.width()
    ui.commands.manager.trigger()
    QApplication.processEvents()
    assert ui.manager.isVisible() and tree.isVisible()
    assert w.blf_panel.window() is ui.manager
    assert w.external_side_panel.window() is ui.manager
    assert tree.window() is ui.manager
    ui.done.click()
    assert not tree.isVisible() and w.preview_workspace.width() == width
    w._menu_find_signal.trigger()
    assert ui.manager.isVisible()
    w.switch_workspace("convert", animate=False, persist=False)
    assert not ui.manager.isVisible() and tree.parentWidget() is w.convert_tree_slot
    w.switch_workspace("preview", animate=False, persist=False)
    ui.add.click()
    assert tree is w.signal_view and tree.window() is ui.manager
    ui.manager.close()

    w.set_language_mode("en", persist=False)
    w.set_theme_mode("dark", persist=False)
    assert panel.btn_collapse.text() == "Signals"
    assert ui.commands.clean.text() == "Focus mode"
    assert ui.commands.batch.text() == "Plot settings…"


def test_header_tracks_divider_adaptive_numbers_and_focus_restores_menu_preference(review) -> None:
    w = review
    ui = w.workspace_prototype
    panel = w.selected_panel
    h = panel._col_resize_handle
    before = h.x(), panel._lbl_name_col.width(), panel._lbl_val_col.width()
    pos = h.rect().center()
    QTest.mousePress(h, Qt.MouseButton.LeftButton, pos=pos)
    QTest.mouseMove(h, pos - QPoint(32, 0), 30)
    QApplication.processEvents()
    assert panel._guide.isVisible()
    assert h.x() < before[0]
    assert panel._lbl_name_col.width() < before[1]
    assert panel._lbl_val_col.width() > before[2]
    assert panel.list.val_col_width() == panel._lbl_val_col.width()
    QTest.mouseRelease(h, Qt.MouseButton.LeftButton, pos=pos)
    assert not panel._guide.isVisible()
    panel.reset_val_col_width()

    # Feedback 2: Adaptive compact numeric formatter preserves sign, magnitude, and significant digits
    fm = QFontMetrics(panel.list.font())
    compact_neg = format_adaptive_value("-123456.789", -123456.789, fm, 54)
    assert compact_neg.startswith("-") and ("e" in compact_neg.lower())
    compact_delta = format_adaptive_value("+98765.432", 98765.432, fm, 54, signed=True)
    assert compact_delta.startswith("+") and ("e" in compact_delta.lower())

    ui.commands.menu_bar.trigger()
    assert not w.menuBar().isVisible() and w.global_top_bar.isVisible()
    ui.commands.top_button.click()
    assert ui.clean and not w.global_top_bar.isVisible()
    QTest.keyClick(w, Qt.Key.Key_Escape)
    assert not ui.clean and w.global_top_bar.isVisible() and not w.menuBar().isVisible()
    ui.commands.menu_bar.trigger()
    assert w.menuBar().isVisible()


def test_local_search_no_row_tail_icons_compact_readouts_and_popouts(review) -> None:
    w = review
    ui = w.workspace_prototype
    ws = w.preview_workspace
    panel = w.selected_panel

    ui.open_manager()
    w.add_blf_paths([str(FIXTURES / "multi_channel.blf")])
    _wait(lambda: w.scan_worker is None)
    assert "待绑定 DBC" in ui.summary.text()

    w.bind_dbc_to_channel(1, str(FIXTURES / "demo.dbc"))
    w.bind_dbc_to_channel(2, str(FIXTURES / "demo.dbc"))
    w.start_parse_signals()
    _wait(lambda: w.scan_worker is None and w.dbc_worker is None)
    assert "1 份日志" in ui.summary.text() and "2 个 DBC" in ui.summary.text()

    # Select 4 signals including duplicate signal names across Ch1 & Ch2
    available = ["ch1/VehSpd/Spd", "ch2/VehSpd/Spd", "ch1/VehSpd/SpdValid", "ch1/BattTemp/Temp1"]
    assert all(w._find_signal_item(k) is not None for k in available)
    w.uncheck_all_items()
    for k in available:
        w._find_signal_item(k).setCheckState(Qt.CheckState.Checked)
    ui.done.click()
    ws.btn_start_preview.click()
    _wait(lambda: w.plot_worker is None and ws.has_data() and available[0] in ws.visible_keys())
    session = ws.canvas.session
    assert session is not None

    # Duplicate-named signals retain channel disambiguation context
    if "ch1/VehSpd/Spd" in available and "ch2/VehSpd/Spd" in available:
        assert panel._items_by_key["ch1/VehSpd/Spd"].data(_SEL_DISAMBIG_ROLE) == "Ch1"
        assert panel._items_by_key["ch2/VehSpd/Spd"].data(_SEL_DISAMBIG_ROLE) == "Ch2"

    # Feedback 3: No gear or remove hit zones at row tail
    first_item = panel._items_by_key[available[0]]
    r0 = panel.list.visualItemRect(first_item)
    tail_pt = QPoint(r0.right() - 8, r0.center().y())
    assert panel.list._hit_part(first_item, tail_pt) == "body"

    # Feedback 12: Co-axis group collapse state restored after local search; Delete in search only deletes text
    ws.create_axis_group("速度组", available[:2])
    QApplication.processEvents()
    hdr_item = next(
        panel.list.item(i) for i in range(panel.list.count())
        if panel.list.is_group_header(panel.list.item(i))
    )
    panel.list.toggle_group(hdr_item)
    assert "速度组" in panel.collapsed_groups()
    assert panel._items_by_key[available[0]].isHidden()

    panel.edit_filter.setFocus()
    panel.edit_filter.setText("zzzz_nomatch")
    QApplication.processEvents()
    assert panel._filter_empty_wrap.isVisible()
    QTest.keyClick(panel.edit_filter, Qt.Key.Key_Backspace)
    assert panel.keys() == available  # Backspace/Delete in search box never deletes signals!
    panel.btn_clear_filter.click()
    QApplication.processEvents()
    assert panel.filter_text() == ""
    assert not panel._filter_empty_wrap.isVisible()
    assert "速度组" in panel.collapsed_groups()
    assert panel._items_by_key[available[0]].isHidden()  # Collapsed state restored!
    panel.list.toggle_group(
        next(panel.list.item(i) for i in range(panel.list.count()) if panel.list.is_group_header(panel.list.item(i)))
    )

    # Feedback 3 + 12: Delete after filtering must NEVER delete filtered-out hidden rows
    for k in available:
        panel._items_by_key[k].setSelected(True)
    last_k = available[-1]
    panel.edit_filter.setText(last_k)
    QApplication.processEvents()
    assert panel._items_by_key[available[0]].isHidden()
    assert not panel._items_by_key[last_k].isHidden()
    assert panel.highlighted_keys() == [last_k]
    QTest.keyClick(panel.list, Qt.Key.Key_Delete)
    _wait(lambda: last_k not in panel.keys())
    assert available[0] in panel.keys() and available[1] in panel.keys()
    panel.clear_filter()
    # Re-add the deleted signal back without re-opening session
    w._find_signal_item(last_k).setCheckState(Qt.CheckState.Checked)
    _wait(lambda: w.plot_worker is None and last_k in ws.canvas.keys())

    # Feedback 2 & 11: Compact readouts — narrow 2-line (40px) vs wide single-line 5-column (28px)
    ws.btn_ab.click()
    QApplication.processEvents()
    rows = panel.list
    assert rows.property("compareRows")
    w.preview_splitter.setSizes([252, w.width() - 257])
    QApplication.processEvents()
    assert not rows.property("wideCompare")
    it_vis = panel._items_by_key[available[0]]
    assert rows.visualItemRect(it_vis).height() == _SelectedSignalDelegate.WORKSPACE_COMPARE_2LINE_H
    assert len(it_vis.data(_SEL_COMPARE_ROLE)) == 3
    assert panel._lbl_val_col.text() == "Y (A)"

    w.preview_splitter.setSizes([380, w.width() - 385])
    QApplication.processEvents()
    assert rows.property("wideCompare")
    assert rows.visualItemRect(it_vis).height() == _SelectedSignalDelegate.WORKSPACE_ROW_H
    assert all(lbl.isVisible() for lbl in panel._extra_col_labels)

    t0, t1 = ws.current_view_window()
    ws.canvas.set_external_readout_time((t0 + t1) / 2)
    _wait(lambda: panel._lbl_val_col.text() == "Y")
    assert it_vis.data(_SEL_VAL_ROLE) not in ("", "—")

    # Feedback 7, 8, 9: Floating windows have translucent rounded frame & no pin button; HUD has no legend popout
    ws.set_hud_tool_visible("legend_popover", True, persist=False)
    assert not ws.btn_hud_legend_popout.isVisible()
    for pop in (ws.legend_popover, ws.view_popover, ws.readout_popover):
        assert pop.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        assert not pop.btn_pin.isVisible()
        pop.set_stay_on_top(True)
        assert not pop.is_stay_on_top()

    panel.btn_popout.click()
    QApplication.processEvents()
    assert ws.legend_popover.isVisible()
    assert not w.btn_pin_sidebar.isVisible()
    ws.legend_popover.close()
    QApplication.processEvents()
    assert panel.parentWidget() is w.preview_sidebar
    assert w.btn_pin_sidebar.isVisible()
    assert ws.canvas.session is session


def test_plot_settings_dialog_lane_popup_fit_and_about_dialog(review) -> None:
    w = review
    ui = w.workspace_prototype
    ws = w.preview_workspace

    w.add_blf_paths([str(FIXTURES / "multi_channel.blf")])
    _wait(lambda: w.scan_worker is None)
    w.bind_dbc_to_channel(1, str(FIXTURES / "demo.dbc"))
    w.start_parse_signals()
    _wait(lambda: w.scan_worker is None and w.dbc_worker is None)

    keys = ["ch1/VehSpd/Spd", "ch1/VehSpd/SpdValid", "ch1/BattTemp/Temp1", "ch1/BattTemp/Temp2"]
    assert all(w._find_signal_item(k) is not None for k in keys)
    w.uncheck_all_items()
    for k in keys:
        w._find_signal_item(k).setCheckState(Qt.CheckState.Checked)
    ws.btn_start_preview.click()
    _wait(lambda: w.plot_worker is None and ws.has_data() and keys[0] in ws.visible_keys())
    session = ws.canvas.session
    ws.create_axis_group("共轴测试", keys[:2])

    # Open lane popup first so we can verify live propagation + Feedback 6 split Fit button
    ws._open_lane_popup("测试泳道", [keys[0]])
    QApplication.processEvents()
    popup = ws._lane_popups[-1]
    popup.set_synced(False)

    # Feedback 4: PlotSettingsDialog — mixed values ("不同"), multi-row edit, cancel, co-axis range validation, ref line undo
    ws._on_style_line_width_changed(keys[0], 1.5)
    ws._on_style_line_width_changed(keys[1], 3.0)

    # 1) Cancel discards staged changes
    dlg_cancel = PlotSettingsDialog(ws, view_title="视图 1", selected_keys=keys[:2])
    assert dlg_cancel.windowTitle() == "绘图设置 · 视图 1"
    assert dlg_cancel.combo_batch_width.itemData(0) == MIXED_TOKEN
    assert dlg_cancel.combo_batch_width.itemText(0) == "不同"
    dlg_cancel._set_curve_field(keys[:2], "pen_style", "dash")
    dlg_cancel.reject()
    assert ws.canvas.style(keys[0]).pen_style == "solid"

    # 2) Multi-row edit modifies only touched field; Axes tab merges co-axis & rejects min >= max; Ref line add/remove undo
    dlg = PlotSettingsDialog(ws, view_title="视图 1", selected_keys=keys[:2])
    dlg.show()
    QApplication.processEvents()
    assert dlg.tbl_axes.rowCount() == len(keys) - 1  # 2 co-axis curves merged into 1 axis!
    dlg._set_curve_field(keys[:2], "pen_style", "dash")
    dlg._set_curve_field([keys[0]], "line_style", "step")  # Interpolation distinct from stroke!
    dlg._set_curve_field([keys[0]], "unit", "kV")
    dlg._set_curve_field([keys[0]], "decimals", 3)

    coaxis_id = "coaxis:共轴测试"
    dlg._set_axis_field([coaxis_id], "mode", "manual")
    dlg._set_axis_field([coaxis_id], "y_min", 50.0)
    dlg._set_axis_field([coaxis_id], "y_max", 10.0)
    assert dlg.apply_changes() is False  # Rejects min >= max inline!
    assert dlg.lbl_error.isVisible()

    dlg._set_axis_field([coaxis_id], "y_min", -20.0)
    dlg._set_axis_field([coaxis_id], "y_max", 80.0)
    dlg._on_ref_add_clicked()
    assert dlg.apply_changes() is True
    assert ws.canvas.style(keys[0]).line_width == 1.5  # Untouched mixed field preserved!
    assert ws.canvas.style(keys[1]).line_width == 3.0  # Untouched mixed field preserved!
    assert ws.canvas.style(keys[0]).pen_style == "dash" and ws.canvas.style(keys[1]).pen_style == "dash"
    assert ws.canvas.style(keys[0]).line_style == "step" and ws.canvas.style(keys[1]).line_style == "line"
    assert ws.canvas.effective_unit(keys[0]) == "kV"
    assert ws.canvas.effective_decimals(keys[0]) == 3
    assert ws.canvas.y_override(keys[0]) == (-20.0, 80.0)
    assert ws.canvas.y_override(keys[1]) == (-20.0, 80.0)
    assert popup.canvas.style(keys[0]).pen_style == "dash"
    assert popup.canvas.y_override(keys[0]) == (-20.0, 80.0)
    assert len(ws.canvas.reference_lines()) == 1

    # Remove reference line via PlotSettingsDialog -> emits ref_line_deleted for undo toast
    deleted_lines: list[ReferenceLine] = []
    ws.ref_line_deleted.connect(deleted_lines.append)
    dlg.tbl_refs.selectRow(0)
    dlg._on_ref_remove_clicked()
    assert dlg.apply_changes() is True
    assert len(ws.canvas.reference_lines()) == 0
    assert len(deleted_lines) == 1
    dlg.accept()
    assert ws.canvas.session is session

    # Feedback 6: LanePopupWindow split Fit button — fit_x keeps Y, fit_y keeps X, fit_all resets both
    full_x = tuple(popup.canvas._full)
    zoom_x1 = full_x[0] + max(0.05, (full_x[1] - full_x[0]) * 0.35)
    popup.canvas.set_view_window(full_x[0], zoom_x1, coarse=False)
    popup.canvas.set_y_override(keys[0], -123.0, 456.0)
    popup.act_fit_x.trigger()
    QApplication.processEvents()
    assert popup.canvas._view[1] == pytest.approx(full_x[1], rel=1e-4)
    assert popup.canvas.y_override(keys[0]) == (-123.0, 456.0)  # fit_x preserves Y!

    popup.canvas.set_view_window(full_x[0], zoom_x1, coarse=False)
    popup.act_fit_y.trigger()
    QApplication.processEvents()
    assert popup.canvas._view[1] == pytest.approx(zoom_x1, rel=1e-4)  # fit_y preserves X!
    assert popup.canvas.y_override(keys[0]) != (-123.0, 456.0)

    popup.btn_fit.click()
    QApplication.processEvents()
    assert popup.canvas._view[1] == pytest.approx(full_x[1], rel=1e-4)
    assert popup.canvas.y_override(keys[0]) is None
    popup.close()

    # Multi-tab view isolation: creating View 2 does not cross-write View 1's styles
    w.create_view_tab()
    QApplication.processEvents()
    assert len(w._view_tabs) == 2
    w.switch_view_tab(0)
    QApplication.processEvents()
    assert ws.canvas.style(keys[0]).pen_style == "dash"

    # Feedback 10: AboutDialog uses HiDPI windowIcon without FBC brandMark and exposes clickable/copyable GitHub URL
    for theme in ("light", "dark"):
        w.set_theme_mode(theme, persist=False)
        about = w.build_about_dialog()
        assert about.findChild(QLabel, "brandMark") is None
        assert about.icon_label.pixmap() is not None and not about.icon_label.pixmap().isNull()
        assert "github.com/nevergow/apsis" in about.lbl_repo_link.text()
        about.btn_copy_repo.click()
        assert QApplication.clipboard().text() == "https://github.com/nevergow/apsis"
        assert about.btn_copy_repo.text() == i18n.tr("已复制")
        about.close()


def test_about_copy_reports_unavailable_clipboard(review, monkeypatch):
    about = review.build_about_dialog()
    monkeypatch.setattr(QApplication, "clipboard", staticmethod(lambda: None))
    about.btn_copy_repo.click()
    assert about.btn_copy_repo.text() == i18n.tr("复制失败")
    about.close()


@pytest.fixture
def plotted(review):
    w = review
    w.add_blf_paths([str(FIXTURES / "multi_channel.blf")])
    _wait(lambda: w.scan_worker is None)
    for channel in (1, 2):
        w.bind_dbc_to_channel(channel, str(FIXTURES / "demo.dbc"))
    w.start_parse_signals()
    _wait(lambda: w.scan_worker is None and w.dbc_worker is None)
    w.uncheck_all_items()
    keys = ["ch1/VehSpd/Spd", "ch2/VehSpd/Spd", "ch1/VehSpd/SpdValid", "ch1/BattTemp/Temp1"]
    for key in keys:
        w._find_signal_item(key).setCheckState(Qt.CheckState.Checked)
    ws = w.preview_workspace
    ws.btn_start_preview.click()
    _wait(lambda: w.plot_worker is None and set(keys) <= set(ws.canvas.keys()) and not ws.loading_keys())
    return w, ws, keys


def test_apply_filter_shows_entire_match_from_partial_view(plotted):
    from PySide6.QtCore import QTimer

    w, ws, keys = plotted
    canvas = ws.canvas
    canvas.set_view_window(0, 0.1, coarse=False)

    def apply_speed_filter():
        dlg = QApplication.activeModalWidget()
        QTimer.singleShot(5000, dlg, dlg.reject)
        dlg.rows[0].restore(dict(key=keys[0], op="lt", value=1.0))
        QTest.mouseClick(dlg.plot, Qt.MouseButton.LeftButton)

    QTimer.singleShot(20, apply_speed_filter)
    w._menu_plot_conditions.trigger()
    _wait(lambda: not canvas.refinement_pending())
    assert ws.condition_bar.isVisible()
    assert canvas._view == pytest.approx([0, 1])
    assert list(canvas.cache_for(keys[0]).means) == pytest.approx([i / 100 for i in range(100)])
    ws.btn_condition_clear.click()
    assert canvas.condition_intervals is None
    assert canvas._view == pytest.approx([0, 0.1])


def test_filtered_group_and_sorted_property_edits_use_signal_keys(plotted):
    w, ws, keys = plotted
    panel = w.selected_panel
    ws.create_axis_group("Speed", keys[:2])
    ws.set_signal_visible(keys[1], False)
    header = panel.list.item(0)
    panel.list.toggle_group(header)
    visible = ws.visible_keys()
    panel.edit_filter.setText("Ch2")
    assert panel._items_by_key[keys[0]].isHidden()
    assert not panel._items_by_key[keys[1]].isHidden()
    panel.list.toggle_group(header)
    panel.list.toggle_group(header)
    assert panel._items_by_key[keys[0]].isHidden()
    panel.clear_filter()
    assert "Speed" in panel.collapsed_groups()
    assert set(panel.keys()) == set(keys) and visible == ws.visible_keys()

    dlg = PlotSettingsDialog(ws, selected_keys=keys[:2])
    dlg.show()
    QApplication.processEvents()
    tbl = dlg.tbl_curves
    dlg.edit_search.setText("Ch2")
    for order in (Qt.SortOrder.AscendingOrder, Qt.SortOrder.DescendingOrder):
        tbl.sortItems(0, order)
        QApplication.processEvents()
        row = dlg._row_for_curve_key(keys[1])
        assert [r for r in range(tbl.rowCount()) if not tbl.isRowHidden(r)] == [row]
        assert not tbl._frozen.isRowHidden(row)
        assert dlg.selected_curve_keys() == [keys[1]]
    assert tbl.item(row, 4).text() == "实线"
    assert tbl.item(row, 7).text() == "自动"
    assert tbl.item(row, 8).text() == "Speed"
    dlg.combo_batch_width.activated.emit(dlg.combo_batch_width.findData(2.5))
    dlg.edit_search.clear()
    assert dlg.apply_changes()
    assert ws.canvas.style(keys[1]).line_width == 2.5
    assert ws.canvas.style(keys[0]).line_width == 1.5
    assert ws.visible_keys() == visible
    assert dlg._axis_draft["coaxis:Speed"]["keys"] == keys[:2]
    dlg._on_curve_cell_committed(dlg._row_for_curve_key(keys[0]), 10, "-77")
    dlg._on_curve_cell_committed(dlg._row_for_curve_key(keys[0]), 11, "55")
    assert dlg.apply_changes()
    assert all(ws.canvas.y_override(k) == (-77, 55) for k in keys[:2])
    dlg.reject()

    ws.canvas.set_y_override(keys[1], -21, 92)
    ws.set_signal_visible(keys[1], True)
    both = PlotSettingsDialog(ws)
    for key in keys[:2]:
        assert both._curve_draft[key]["y_min"] == -77
        assert both._curve_draft[key]["y_max"] == 92
    both.reject()
    ws.set_signal_visible(keys[0], False)
    one = PlotSettingsDialog(ws)
    assert one._axis_draft["coaxis:Speed"]["y_min"] == -21
    one.reject()
    ws.set_all_visible(False)
    hidden = PlotSettingsDialog(ws)
    assert hidden._axis_draft["coaxis:Speed"]["keys"] == keys[:2]
    hidden.reject()


def test_inline_unit_editor_and_enum_readings(plotted):
    from PySide6.QtWidgets import QComboBox

    w, ws, keys = plotted
    dlg = PlotSettingsDialog(ws, selected_keys=[keys[1]])
    dlg.show()
    QApplication.processEvents()
    tbl = dlg.tbl_curves
    cell = tbl.item(dlg._row_for_curve_key(keys[1]), 6)
    tbl.scrollToItem(cell)
    tbl.editItem(cell)
    QApplication.processEvents()
    editor = next(cb for cb in tbl.findChildren(QComboBox) if cb.isVisible())
    assert editor.currentText() == "km/h"
    editor.setEditText("test-unit")
    QTest.keyClick(editor, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert ws.canvas.effective_unit(keys[1]) == "km/h"
    assert dlg.apply_changes()
    assert ws.canvas.effective_unit(keys[1]) == "test-unit"
    tbl.editItem(tbl.item(dlg._row_for_curve_key(keys[1]), 6))
    QApplication.processEvents()
    editor = next(cb for cb in tbl.findChildren(QComboBox) if cb.isVisible())
    editor.setEditText("custom")
    QTest.mouseClick(dlg.btn_apply, Qt.MouseButton.LeftButton)
    dlg.accept()
    assert ws.canvas.effective_unit(keys[1]) == "custom"
    assert ws.canvas.effective_unit(keys[0]) == "km/h"

    panel = w.selected_panel
    panel.update_cursor_readout(dict(
        single_enabled=True, cursor_c=1, ab_enabled=True, cursor_a=0, cursor_b=2,
        rows=[dict(key=keys[2], has_enum=True, val_a=0, enum_a="OFF", val_b=1, enum_b="ON",
                   val_c=1, enum_c="ON", delta=1, unit="long-display-unit")],
    ))
    item = panel._items_by_key[keys[2]]
    a, b, delta = item.data(_SEL_COMPARE_ROLE)
    assert "ON" in item.data(_SEL_VAL_ROLE)
    assert "OFF" in a and "ON" in b and delta.startswith("+")
    assert "long-display-unit" in item.toolTip()


def test_same_signals_in_two_views_restore_defaults_and_reject_stale_dialog(plotted):
    w, ws, keys = plotted
    k = keys[0]
    session = ws.canvas.session
    stale = PlotSettingsDialog(ws, selected_keys=[k])
    stale._set_curve_field([k], "unit", "WRONG")
    other = w.duplicate_view_tab(0)
    w.switch_view_tab(other)
    assert not stale.apply_changes()
    stale.reject()
    dlg = PlotSettingsDialog(ws, selected_keys=[k])
    dlg._set_curve_field([k], "unit", "m/s")
    dlg._set_curve_field([k], "line_width", 4.0)
    dlg._set_curve_field([k], "pen_style", "dot")
    dlg._set_curve_field([k], "outlier", {"mode": "spike", "threshold": 20.0})
    dlg._on_ref_add_clicked()
    assert dlg.apply_changes()
    dlg.accept()
    assert ws.canvas.outlier_filter(k)["threshold"] == 20.0
    w.switch_view_tab(0)
    assert ws.canvas.effective_unit(k) == "km/h"
    assert ws.canvas.style(k).pen_style == "solid"
    assert ws.canvas.style(k).line_width == 1.5
    assert not ws.canvas.outlier_filter(k)
    assert not ws.canvas.reference_lines()
    w.switch_view_tab(other)
    assert ws.canvas.style(k).pen_style == "dot"
    assert ws.canvas.style(k).line_width == 4.0
    assert ws.canvas.effective_unit(k) == "m/s"
    assert len(ws.canvas.reference_lines()) == 1
    assert ws.canvas.outlier_filter(k)["threshold"] == 20.0
    assert ws.canvas.session is session


def test_workspace_menus_dispatch_once_and_keep_keyboard_shortcuts(plotted, monkeypatch):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QMenu
    w, ws, keys = plotted
    ui = w.workspace_prototype
    panel = w.selected_panel
    calls = []
    monkeypatch.setattr(ui.commands, "open_plot_settings", lambda **kw: calls.append(kw))

    def pick_settings():
        menu = QApplication.activePopupWidget()
        if isinstance(menu, QMenu):
            labels = [a for a in menu.actions() if not a.isSeparator()]
            chosen = next((a for a in labels if a.text() == "绘图设置…"), None)
            if chosen and len(labels) <= 8:
                QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(chosen).center())
            menu.close()

    QTimer.singleShot(20, pick_settings)
    rect = panel.list.visualItemRect(panel._items_by_key[keys[1]])
    panel._on_context_menu(rect.center())
    assert len(calls) == 1 and calls[0]["focus_key"] == keys[1]
    ws.canvas._last_context_pos = ws.canvas._lane_group_rects()[0][2].center()
    QTimer.singleShot(20, pick_settings)
    ws._on_canvas_context_menu(QPoint(100, 100))
    assert len(calls) == 2 and calls[1]["focus_key"] == keys[0]
    ui.commands.batch.trigger()
    assert len(calls) == 3
    w._set_preview_sidebar_open(False, animate=False)
    ws.btn_ab.click()
    QApplication.processEvents()
    assert ws.cursor_float_strip.isVisible()
    w._set_preview_sidebar_open(True, animate=False)
    assert not ws.cursor_float_strip.isVisible()


def test_y_column_resize_aligns_header_and_expands_negative_enum_and_long_unit_readings(plotted):
    from gui import theme_loader
    from gui.plot_format import _scaled_font

    w, ws, keys = plotted
    w.show()
    QApplication.processEvents()
    panel = w.selected_panel

    long_enum = "DRIVE_SPORT_ACTIVE_LONG"
    long_unit = "long-display-unit"
    payload = dict(
        single_enabled=True,
        cursor_c=1.0,
        ab_enabled=False,
        rows=[
            dict(key=keys[0], val_c=56.98, decimals=3, unit="V"),
            dict(key=keys[1], val_c=-123456.7891, decimals=4, unit="V"),
            dict(key=keys[2], has_enum=True, val_c=1.0, enum_c=long_enum, decimals=0, unit=""),
            dict(key=keys[3], val_c=-42.125, decimals=3, unit=long_unit),
        ],
    )
    panel.update_cursor_readout(payload)

    # Full user-precision values are retained without pre-truncating enum strings
    assert panel._items_by_key[keys[1]].data(_SEL_VAL_ROLE) == "-123456.7891"
    assert panel._items_by_key[keys[2]].data(_SEL_VAL_ROLE) == f"1 ({long_enum})"
    assert panel._items_by_key[keys[3]].data(_SEL_VAL_ROLE) == "-42.125"

    val_font = _scaled_font(panel.list.font(), -1.5)
    val_font.setFamily(theme_loader.mono_font_family())
    val_fm = QFontMetrics(val_font)
    unit_fm = QFontMetrics(_scaled_font(panel.list.font(), -2.2))

    # Narrow Y column: adaptive compression kicks in for long negative number
    panel.set_val_col_width(58)
    QApplication.processEvents()
    narrow_cell_w = 58 - 9
    compressed = format_adaptive_value("-123456.7891", -123456.7891, val_fm, narrow_cell_w)
    assert compressed.startswith("-") and compressed != "-123456.7891"

    # Widen sidebar & drag Y column wider: full negative number, full enum, and full long unit expand,
    # while header and all rows share one unified right-alignment anchor instead of sticking to far right.
    w.preview_splitter.setSizes([460, w.width() - 465])
    panel.set_val_col_width(250)
    QApplication.processEvents()
    eff_w = panel._effective_val_col_width()
    assert eff_w == 250
    cell_w = eff_w - 9
    content_w = int(panel.list.property("workspaceValContentWidth") or 0)
    max_needed = max(
        val_fm.horizontalAdvance(f"1 ({long_enum})"),
        val_fm.horizontalAdvance("-42.125") + unit_fm.horizontalAdvance(f" {long_unit}"),
        val_fm.horizontalAdvance("-123456.7891") + unit_fm.horizontalAdvance(" V"),
    )
    assert content_w == max_needed < cell_w
    assert panel._lbl_val_col.contentsMargins().right() == 5 + (cell_w - content_w)
    assert format_adaptive_value("-123456.7891", -123456.7891, val_fm, content_w) == "-123456.7891"
    assert not panel.list.grab().isNull()

    # Wide 4-column A/B mode also persists & resets dragged total numeric width cleanly
    ws.btn_ab.click()
    QApplication.processEvents()
    assert panel._wide_compare is True
    h = panel._col_resize_handle
    start = h.rect().center()
    before_num_w = int(panel.list.property("workspaceNumWidth"))
    QTest.mousePress(h, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(h, start - QPoint(48, 0), 20)
    QTest.mouseRelease(h, Qt.MouseButton.LeftButton, pos=start)
    QApplication.processEvents()
    assert int(panel.list.property("workspaceNumWidth")) > before_num_w
    panel.reset_val_col_width()
    QApplication.processEvents()
    assert panel._wide_num_width is None


def test_independent_20px_lane_headers_coaxis_metadata_and_topleft_peak_cursor_clearance(plotted):
    w, ws, keys = plotted
    w.show()
    QApplication.processEvents()
    canvas = ws.canvas
    ws.create_axis_group("速度共轴", keys[:2])
    ws.btn_ab.click()
    t0, _t1 = ws.current_view_window()
    canvas.set_cursor_time("a", t0)
    QApplication.processEvents()

    assert canvas._header_h() == 20.0
    lanes = canvas._lane_group_rects()
    assert len(lanes) == 3
    lbl0, lkeys0, rect0, is_grp0 = lanes[0]
    assert is_grp0 is True
    top_y, bot_y = canvas._lane_plot_bounds(rect0)
    assert top_y == pytest.approx(rect0.top() + 24.0)
    assert bot_y > top_y

    # Co-axis title retains co-axis group, unit, and same-name channel disambiguation
    grp_title, member_labels = canvas._compact_group_labels(lbl0, lkeys0)
    assert grp_title == "共轴 · 速度共轴 [km/h]"
    assert member_labels[keys[0]] == "Spd (Ch1)"
    assert member_labels[keys[1]] == "Spd (Ch2)"

    # Mixed-unit co-axis falls back to per-member units
    ws.set_signal_display_override(keys[1], unit_override="m/s")
    grp_mixed, mixed_labels = canvas._compact_group_labels(lbl0, lkeys0)
    assert grp_mixed == "共轴 · 速度共轴"
    assert "[km/h]" in mixed_labels[keys[0]] and "[m/s]" in mixed_labels[keys[1]]

    # Cursor A at far top-left: handle sits in sticky time ruler above Lane 0's 20px title bar,
    # and clicking below the 20px title bar never falsely hits the header color swatch.
    time_rect = canvas._time_rect()
    handle_y = canvas._cursor_handle_top(time_rect)
    assert handle_y + 18.0 <= rect0.top()
    assert canvas._hit_test_cursor(QPointF(time_rect.left() + 2.0, handle_y + 9.0)) == "A"
    assert canvas._hit_unit_pill_swatch(QPointF(rect0.left() + 20.0, top_y)) is None
    assert not canvas.grab().isNull()


def test_independent_topbar_fold_arrows_merged_strip_and_pure_mode_exit_restore(review):
    w = review
    w.show()
    QApplication.processEvents()
    ui = w.workspace_prototype
    bars = ui.commands.bars

    assert w.menuBar().isVisible() and w.global_top_bar.isVisible()
    assert bars.fold_menu.isVisible() and bars.fold_tabs.isVisible()
    assert not bars.strip.isVisible()

    # 1) Fold view bar independently -> downward expand entry appears in menu corner without clipping
    bars.fold_tabs.click()
    QApplication.processEvents()
    assert w.menuBar().isVisible() and not w.global_top_bar.isVisible()
    assert bars.restore_tabs.isVisible() and not ui.commands.view_bar.isChecked()
    assert bars.corner.geometry().right() <= w.menuBar().width()
    assert not bars.strip.isVisible()

    # 2) Fold menu bar too -> merged expand strip shows both Menu and Views entries
    bars.fold_menu.click()
    QApplication.processEvents()
    assert not w.menuBar().isVisible() and not w.global_top_bar.isVisible()
    assert bars.strip.isVisible() and bars.strip_menu.isVisible() and bars.strip_tabs.isVisible()

    # 3) Enter Pure Mode from both-folded state: shows Esc/F11 hint, hides after intro,
    #    reappears when mouse moves to top, and clicking Exit restores both-folded state!
    ui.commands.clean.trigger()
    QApplication.processEvents()
    assert ui.clean and not bars.strip.isVisible()
    assert bars.exit.isVisible() and "Esc / F11" in bars.exit.text()

    bars.intro.stop()
    bars.on_pointer_pos(QPoint(300, 260))
    if not (w.centralWidget().rect().contains(w.centralWidget().mapFromGlobal(w.cursor().pos()))
            and w.centralWidget().mapFromGlobal(w.cursor().pos()).y() < 40):
        assert not bars.exit.isVisible()

    _move_mouse(w.centralWidget(), QPoint(300, 8))
    QApplication.processEvents()
    assert bars.exit.isVisible()
    bars.exit.click()
    QApplication.processEvents()
    assert not ui.clean
    assert bars.strip.isVisible() and not w.menuBar().isVisible() and not w.global_top_bar.isVisible()

    # 4) Expand Menu only, enter Pure Mode, exit via Esc -> restores menu-open + tabs-folded layout
    bars.strip_menu.click()
    QApplication.processEvents()
    assert w.menuBar().isVisible() and not w.global_top_bar.isVisible() and bars.restore_tabs.isVisible()
    ui.commands.clean.trigger()
    QApplication.processEvents()
    QTest.keyClick(w, Qt.Key.Key_Escape)
    QApplication.processEvents()
    assert not ui.clean and w.menuBar().isVisible() and not w.global_top_bar.isVisible()

    # 5) Expand Views from menu corner -> back to full dual-bar layout
    bars.restore_tabs.click()
    QApplication.processEvents()
    assert w.menuBar().isVisible() and w.global_top_bar.isVisible() and not bars.strip.isVisible()


def test_signal_row_tooltips_drop_action_instructions_across_modes_and_popout(plotted):
    from PySide6.QtGui import QHelpEvent

    w, ws, keys = plotted
    w.show()
    QApplication.processEvents()
    panel = w.selected_panel
    banned = ("点击勾选框", "点击色标", "双击独奏", "右键打开绘图设置", "Delete 移除")

    def assert_clean_tips():
        for k in keys:
            tip = panel._items_by_key[k].toolTip()
            assert tip
            for phrase in banned:
                assert phrase not in tip

    # Normal state + duplicate-name source disambiguation
    assert_clean_tips()
    assert "Spd (Ch1)" in panel._items_by_key[keys[0]].toolTip()
    assert "Spd (Ch2)" in panel._items_by_key[keys[1]].toolTip()

    # Checkbox and color swatch each retain short dedicated tooltips
    r0 = panel.list.visualItemRect(panel._items_by_key[keys[0]])
    chk_pt = _SelectedSignalDelegate.check_rect(r0).center()
    dot_pt = _SelectedSignalDelegate.dot_rect(r0).center()
    assert panel.list.viewportEvent(QHelpEvent(QEvent.Type.ToolTip, chk_pt, panel.list.viewport().mapToGlobal(chk_pt)))
    assert panel.list.viewportEvent(QHelpEvent(QEvent.Type.ToolTip, dot_pt, panel.list.viewport().mapToGlobal(dot_pt)))

    # Cursor C, A/B cursors, update_visuals loading->loaded transition, and floating window
    ws.btn_single_cursor.click()
    QApplication.processEvents()
    assert "C:" in panel._items_by_key[keys[0]].toolTip()
    assert_clean_tips()

    ws.btn_single_cursor.click()
    ws.btn_ab.click()
    QApplication.processEvents()
    # The comparison header responds immediately. The delta requires two
    # independent numeric samples, which arrive via the Qt worker reply.
    assert panel.list.property("compareRows")
    _wait(lambda: "ΔY" in panel._items_by_key[keys[0]].toolTip())
    assert "ΔY" in panel._items_by_key[keys[0]].toolTip()
    assert_clean_tips()

    # Loading status appears during background sampling and clears once finished
    color_map = {k: ws.canvas.style(k).color for k in keys}
    panel.update_visuals(
        set(keys), color_map, session_active=True, session_known_keys=set(keys), loading_keys={keys[0]}
    )
    assert "补采" in panel._items_by_key[keys[0]].toolTip()
    panel.update_visuals(
        set(keys),
        color_map,
        session_active=True,
        session_known_keys=set(keys),
        loading_keys=set(),
        unit_map={keys[0]: "m/s"},
    )
    assert "补采" not in panel._items_by_key[keys[0]].toolTip()
    assert "[m/s]" in panel._items_by_key[keys[0]].toolTip()
    assert_clean_tips()

    # Popout floating signal window & English switch
    panel.btn_popout.click()
    QApplication.processEvents()
    assert ws.legend_popover.isVisible()
    t0, t1 = ws.current_view_window()
    ws.canvas.set_external_readout_time((t0 + t1) * 0.5)
    QApplication.processEvents()
    assert_clean_tips()
    w.set_language_mode("en", persist=False)
    assert_clean_tips()
    ws.legend_popover.close()


def test_time_format_on_axis_and_view_menu_keeps_measurement(plotted):
    from tests.test_dbc_filter import _click_menu_action

    w, ws, keys = plotted
    w.show()
    ws.apply_mode("lanes")
    c = ws.canvas
    ws.apply_time_format("relative_s")
    c.zoom_at(0.5, fetch=False)
    c.set_ab_mode(True)
    lo, hi = c._view
    c.set_cursor_time("a", lo + (hi - lo) * 0.2)
    c.set_cursor_time("b", lo + (hi - lo) * 0.8)
    c.set_y_override_keys([keys[0]], -10.0, 90.0)
    QApplication.processEvents()
    cursors = c._cursor_a, c._cursor_b
    initial_session = c.session

    def choose(trigger, previous, target):
        checked = []

        def find(menu):
            checked.extend(a.data() for a in menu.actions() if a.isChecked())
            return next((a for a in menu.actions() if a.data() == target), None)

        _click_menu_action(trigger, find)
        assert checked == [previous]
        assert c.time_format == w._current_time_format() == ws.axis_view_panel.combo_time.currentData() == target
        assert c.session is initial_session

    point = c._time_axis_band().center().toPoint()
    choose(lambda: QTest.mouseClick(c, Qt.RightButton, pos=point), "relative_s", "absolute")
    assert c._t_min_str
    choose(lambda: QTest.mouseDClick(c, Qt.LeftButton, pos=point), "absolute", "relative_ms")
    choose(lambda: QTest.mouseClick(c, Qt.LeftButton, pos=QPoint(22, point.y())), "relative_ms", "relative_s")
    menu = w.workspace_prototype.commands.time_menu
    choose(lambda: menu.popup(c.mapToGlobal(point)), "relative_s", "absolute")
    assert c._view == pytest.approx([lo, hi])
    assert (c._cursor_a, c._cursor_b) == pytest.approx(cursors)
    assert c.y_override(keys[0]) == (-10.0, 90.0)
    assert not ws._lane_popups

    ws._open_lane_popup("Speed", [keys[0]])
    popup = ws._lane_popups[0]
    assert popup.canvas.time_format == "absolute"
    popup_point = popup.canvas._time_axis_band().center().toPoint()
    choose(lambda: QTest.mouseClick(popup.canvas, Qt.RightButton, pos=popup_point), "absolute", "relative_ms")
    assert popup.canvas.time_format == c.time_format
    popup.close()
    ws.apply_mode("single_axis")
    QApplication.processEvents()
    point = c._time_axis_band().center().toPoint()
    assert point.y() > c._time_rect().bottom()
    choose(lambda: QTest.mouseDClick(c, Qt.LeftButton, pos=point), "relative_ms", "relative_s")


def test_absolute_time_without_clock_shows_reason(review):
    ws = review.preview_workspace
    ws.set_static_data(dict(
        t_min=0.0, t_max=1.0,
        series=[dict(channel=1, message="M", signal="S", t=[0.0, 1.0], mean=[1.0, 2.0])],
    ), time_format="relative_s")
    ws.apply_time_format("absolute")
    assert not ws._inline_notice.isHidden()
    assert ws._inline_notice.text() == i18n.tr("缺少有效的记录起始时间，无法显示绝对时间")
    ws.apply_time_format("relative_s")
    assert ws._inline_notice.isHidden()


def test_double_click_axis_and_lane_border_targets_only_that_object(plotted):
    w, ws, keys = plotted
    w.show()
    ws.apply_mode("lanes")
    QApplication.processEvents()
    c = ws.canvas

    def double_click(pos):
        # QTest.mouseDClick on QWidget leaves the button pressed across tests.
        QTest.mouseDClick(c, Qt.LeftButton, pos=pos)
        QTest.mouseRelease(c, Qt.LeftButton, pos=pos)

    point = c._y_axis_bands()[1][2].center().toPoint()
    double_click(point)
    QApplication.processEvents()
    assert ws.view_popover.isVisible()
    assert keys[1] in ws.axis_view_panel._current_y_axis_entry()["keys"]
    ws.view_popover.close()
    c.set_y_override_keys([keys[1]], -20.0, 80.0)
    double_click(point)
    assert c.y_override(keys[1]) is None

    original = c._lane_group_rects()
    c.restore_lane_heights({"lane_heights": {keys[0]: 0.4, keys[1]: 0.35}})
    QApplication.processEvents()
    enlarged = c._lane_group_rects()
    r = enlarged[0][2]
    double_click(QPoint(round(r.center().x()), round(r.bottom())))
    QApplication.processEvents()
    restored = c._lane_group_rects()
    assert restored[0][2].height() == pytest.approx(original[0][2].height())
    assert restored[1][2].height() == pytest.approx(enlarged[1][2].height())
    assert not ws._lane_popups


def test_cursor_clock_and_selected_compact_value(plotted):
    _, ws, keys = plotted
    panel = ws.selected_panel
    data = dict(time_format="absolute", t_min_str="2026-12-29 08:00:00.000",
                ab_enabled=True, cursor_a=10.5, cursor_b=31.5, dt=21,
                single_enabled=True, cursor_c=4.125)
    panel.update_cursor_readout(data)
    assert "2026" not in panel._lbl_cursor_x.text()
    for clock in ("08:00:10.500", "08:00:31.500", "08:00:04.125"):
        assert clock in panel._lbl_cursor_x.text()
    assert "2026-12-29" in panel._lbl_cursor_x.toolTip()
    panel.update_cursor_readout(dict(data, cursor_b=90000))
    assert "12-30" in panel._lbl_cursor_x.text()
    bar = ws.live_readouts
    ws.set_live_readouts_expanded(True)
    bar.toggle.click()
    bar.update_payload(dict(data, selected_key=keys[1], rows=[
        dict(key=keys[0], name="Other", val_a=777), dict(key=keys[1], name="Picked", val_a=-1.51,
        val_b=-4.54, delta=-3.03, unit="V", decimals=2)]))
    assert not bar.isHidden() and bar.is_collapsed()
    assert all(token in bar.summary.text() for token in ("Picked", "-1.51", "-4.54", "-3.03"))
    assert "Other" not in bar.summary.text()
    bar.btn_close.click()
    assert bar.isHidden()


def test_axis_group_and_toolbar_settings_roundtrip(plotted, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    w, ws, keys = plotted
    ws.configure_toolbar(set())
    dlg = PlotSettingsDialog(ws, selected_keys=keys[:2])
    dlg.show()
    QApplication.processEvents()
    monkeypatch.setattr(QInputDialog, "getText", lambda *args: ("Pair", True))
    dlg.btn_group.click()
    assert "Pair" not in ws.canvas.axis_groups()
    assert dlg.apply_changes() and set(ws.canvas.axis_groups()["Pair"]) == set(keys[:2])
    dlg.nav_list.setCurrentRow(3)
    dlg.toolbar_page.controls["hide:bar"][0].click()
    assert not ws.floating_hud.isHidden()
    assert dlg.apply_changes() and ws.floating_hud.isHidden()
    assert "hide:bar" in ws.plot_settings()["hud_tools"]
    dlg.toolbar_page.reset()
    assert dlg.apply_changes()
    assert not ws.floating_hud.isHidden()
    assert "hide:bar" not in ws.hud_visible_tools()
    dlg.accept()
    ui = w.workspace_prototype
    ws.popout_legend_panel()
    QApplication.processEvents()
    assert ws.legend_popover.isVisible() and w.preview_sidebar.isHidden()
    ws.legend_popover.close()
    QApplication.processEvents()
    assert ui.panel.parentWidget() is w.preview_sidebar and not w.preview_sidebar.isHidden()
