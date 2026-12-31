"""Phase 3 regression tests: global navigation, canvas toolbar, unified menus,
auxiliary docks (Event Search + Readouts + Annotations), keyboard focus/shortcuts,
full-canvas roundtrip, multi-screen unplug clamping, corrupt layout fallback, and
reset default layout preserving project data.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEvent, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QLabel, QMenu

from gui import (
    event_annotations as ea,
    event_search_dock as esd,
    i18n,
    main,
    presets,
    theme_tokens,
    workspace_aux_dock,
    workspace_layout,
)
from gui.main_dialogs import ShortcutsDialog


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _wait(predicate, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline
        QTest.qWait(15)
    QApplication.processEvents()


@pytest.fixture
def workbench(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    cfg_dir = tmp_path / "config"
    log_dir = tmp_path / "logs"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("FBLF_CONFIG_DIR", str(cfg_dir))
    monkeypatch.setenv("FAST_BLF_LOG_DIR", str(log_dir))
    monkeypatch.setenv("FBLF_NO_RESTORE_WORKSPACE", "1")
    monkeypatch.setenv("FBLF_NO_AUTO_UPDATE", "1")
    presets._DIR_CACHE.clear()

    app = QApplication.instance() or QApplication([])
    i18n.install_on_app(app)
    old_lang = i18n.get_language_pref()
    old_mode = theme_tokens.get_mode()
    main.load_theme(app, "light")
    presets.save_settings({"language": "zh"})
    i18n.set_language_pref("zh")

    w = main.build_main_window(prototype=False)
    w.preview_cache_dir = str(tmp_path / "cache")
    w.quiet_dialogs = True
    w._restore_last_workspace_enabled = False
    w._suppress_workspace_save = True
    w.resize(1366, 768)
    w.show()
    app.processEvents()
    try:
        yield w, tmp_path
    finally:
        w.close()
        app.processEvents()
        i18n.set_language_pref(old_lang)
        main.load_theme(app, old_mode)
        presets._DIR_CACHE.clear()


@pytest.fixture
def loaded_workbench(workbench):
    w, tmp_path = workbench
    w.add_blf_paths([str(FIXTURES / "multi_channel.blf")])
    _wait(lambda: w.scan_worker is None)
    w.bind_dbc_to_channel(1, str(FIXTURES / "demo.dbc"))
    w.bind_dbc_to_channel(2, str(FIXTURES / "demo.dbc"))
    w.start_parse_signals()
    _wait(lambda: w.scan_worker is None and w.dbc_worker is None)

    keys = ["ch1/VehSpd/Spd", "ch2/VehSpd/Spd", "ch1/VehSpd/SpdValid", "ch1/BattTemp/Temp1"]
    w.uncheck_all_items()
    for k in keys:
        item = w._find_signal_item(k)
        assert item is not None, f"Missing fixture signal {k}"
        item.setCheckState(Qt.CheckState.Checked)
    ws = w.preview_workspace
    ws.btn_start_preview.click()
    _wait(lambda: w.plot_worker is None and ws.has_data() and set(keys) <= set(ws.canvas.keys()) and not ws.loading_keys())
    return w, ws, keys, tmp_path


def _run_event_search(panel) -> list[dict]:
    form = panel.form
    idx = form.signal_combo.findData("ch1/VehSpd/Spd")
    if idx >= 0:
        form.signal_combo.setCurrentIndex(idx)
    form.mode_combo.setCurrentIndex(form.mode_combo.findData("threshold"))
    form.op_combo.setCurrentIndex(form.op_combo.findData("ge"))
    form.threshold_spin.setValue(-1e6)
    form.duration_spin.setValue(0.0)
    assert panel.run_search() is True
    _wait(lambda: not panel.is_running())
    return panel.events()


# ---------------------------------------------------------------------------
# 1. Pure layout sanitization & multi-screen clamping
# ---------------------------------------------------------------------------
def test_sanitize_layout_prefs_and_dual_to_single_screen_clamping() -> None:
    # Corrupt types, bool masquerading as int, NaN/Inf, wrong containers
    corrupt = {
        "theme": "dark",
        "recent_fbc_paths": ["/tmp/demo.fbc"],
        "workspace_layout_version": 1,
        "main_window": {"w": "bad", "h": float("nan")},
        "preview_splitter": [True, -50],
        "workspace_manager_geom": {"x": "oops", "y": 10, "w": 900, "h": 600},
        "workspace_float_geoms": {
            "readout": {"x": 2800, "y": 100, "w": 760, "h": 280, "screen": "EXT-2"},
            "bad_win": {"x": float("inf"), "y": 0, "w": 400, "h": 300},
        },
        "live_readout_dock_height": "tall",
        "workspace_menu_bar_visible": "yes",
        "event_search": {"mode": "dock", "dock_height": float("inf"), "float": "bad", "panel": {"history": [{"threshold": 5}]}},
    }
    clean, fell_back = workspace_layout.sanitize_layout_prefs(corrupt)
    assert fell_back is True
    assert clean["theme"] == "dark"
    assert clean["recent_fbc_paths"] == ["/tmp/demo.fbc"]
    assert "main_window" not in clean
    assert "preview_splitter" not in clean
    assert "workspace_manager_geom" not in clean
    assert "live_readout_dock_height" not in clean
    assert "workspace_menu_bar_visible" not in clean
    assert "readout" in clean["workspace_float_geoms"] and "bad_win" not in clean["workspace_float_geoms"]
    assert clean["event_search"]["panel"]["history"] == [{"threshold": 5}]
    assert "dock_height" not in clean["event_search"]

    # Incompatible future schema version strips layout keys while preserving non-layout prefs & history
    future = {
        "theme": "light",
        "workspace_layout_version": 999,
        "preview_splitter": [320, 900],
        "workspace_menu_bar_visible": False,
        "event_search": {"mode": "float", "panel": {"presets": {"p1": {"threshold": 1}}}},
    }
    clean_future, fb_future = workspace_layout.sanitize_layout_prefs(future)
    assert fb_future is True
    assert clean_future["theme"] == "light"
    assert "preview_splitter" not in clean_future
    assert "workspace_menu_bar_visible" not in clean_future
    assert clean_future["event_search"]["panel"]["presets"] == {"p1": {"threshold": 1}}

    # Dual-screen -> single-screen unplug clamping
    dual = [("PRIMARY", QRect(0, 0, 1440, 900)), ("EXT-2", QRect(1440, 0, 1920, 1080))]
    single = [("PRIMARY", QRect(0, 0, 1440, 900))]
    on_ext = QRect(1800, 120, 760, 420)
    assert workspace_layout.clamp_rect_to_screens(on_ext, dual, screen_name="EXT-2") == on_ext

    clamped = workspace_layout.clamp_rect_to_screens(on_ext, single, screen_name="EXT-2")
    assert single[0][1].contains(clamped.topLeft())
    assert single[0][1].contains(clamped.topRight())
    assert single[0][1].contains(clamped.bottomRight())
    assert clamped.width() == 760 and clamped.height() == 420

    # Small / high-DPI screen shrinks oversized floating window so title bar & redock stay reachable
    tiny = [("PRIMARY", QRect(0, 0, 800, 500))]
    shrunk = workspace_layout.clamp_rect_to_screens(QRect(2000, 1500, 1200, 900), tiny, min_w=300, min_h=200)
    assert shrunk.width() <= 800 and shrunk.height() <= 500
    assert tiny[0][1].contains(shrunk.topLeft()) and tiny[0][1].contains(shrunk.topRight())


# ---------------------------------------------------------------------------
# 2. Global navigation, canvas toolbar analysis entry, and non-modal auxiliary tools
# ---------------------------------------------------------------------------
def test_navigation_toolbar_auxiliary_coexistence_and_annotations_dock(loaded_workbench) -> None:
    w, ws, keys, _tmp = loaded_workbench
    ui = w.workspace_prototype

    # No duplicate FBC logo, no duplicate "添加 DBC…" across File & Data menus
    assert not w.brand_mark.isVisible()
    assert w._menu_add_dbc in w._top_menu_file.actions()
    assert w._menu_add_dbc not in w._top_menu_data.actions()
    assert ui.commands.reset_layout in w._top_menu_view.actions()

    # Canvas toolbar keeps clean Phase 1 layout (no extra Events button); analysis tools live inside ⋮ menu
    assert not hasattr(ui.commands, "hud_analysis_btn")
    assert ws.btn_hud_customize.isVisible()
    # Dismissing the ⋮ menu without choosing an item must NOT spuriously pop out the signal sidebar!
    def _dismiss_hud_more():
        m = QApplication.activePopupWidget()
        if isinstance(m, QMenu):
            m.close()
    QTimer.singleShot(25, _dismiss_hud_more)
    ws.btn_hud_customize.click()
    QApplication.processEvents()
    assert not ws.legend_popover.isVisible()
    assert w.selected_panel.parentWidget() is w.preview_sidebar

    def _pick_events_from_hud_more():
        m = QApplication.activePopupWidget()
        if isinstance(m, QMenu):
            act = next((a for a in m.actions() if "事件检索" in a.text()), None)
            if act is not None:
                QTest.mouseClick(m, Qt.MouseButton.LeftButton, pos=m.actionGeometry(act).center())
            else:
                m.close()
    QTimer.singleShot(25, _pick_events_from_hud_more)
    ws.btn_hud_customize.click()
    QApplication.processEvents()
    assert w.event_search.mode() == esd.MODE_DOCK
    assert QApplication.activeModalWidget() is None

    # Open Detailed Readouts AND Event Annotations simultaneously with Event Search (all non-modal!)
    ui.detail.click()
    QApplication.processEvents()
    assert ws.live_readouts.is_expanded() and ws.live_readouts.isVisible()

    w.annotation_store.add(ea.Annotation(start=0.2, end=0.5, label="欠压区间", note="复核"))
    w._menu_annotation_manage.trigger()
    QApplication.processEvents()
    assert w.annotations_dock.mode() == workspace_aux_dock.MODE_DOCK
    assert w.annotations_dock.panel() is not None and w.annotations_dock.panel().isVisible()
    assert QApplication.activeModalWidget() is None

    # All three auxiliary tools coexist while main waveform & signal controls remain interactive
    assert w.event_search.is_visible() and ws.live_readouts.is_expanded() and w.annotations_dock.is_visible()
    ws.canvas.set_view_window(0.1, 0.9, coarse=False)
    assert ws.current_view_window() == pytest.approx((0.1, 0.9), abs=1e-4)

    # Event Annotations single-click highlights, double-click locates, float + redock works
    ann_panel = w.annotations_dock.panel()
    assert ann_panel.table.rowCount() == 1
    ann_panel.table.selectRow(0)
    QApplication.processEvents()
    assert w.annotation_overlay.highlight() == pytest.approx((0.2, 0.5), abs=1e-6)
    ann_panel._on_cell_double_clicked(0, 0)
    QApplication.processEvents()
    lo, hi = ws.current_view_window()
    assert lo <= 0.2 and hi >= 0.5

    w.annotations_dock.toggle_dock_float()
    QApplication.processEvents()
    assert w.annotations_dock.mode() == workspace_aux_dock.MODE_FLOAT
    ann_win = w.annotations_dock.window()
    assert ann_win is not None and ann_win.isVisible() and not hasattr(ann_win, "btn_redock")
    assert ann_panel.btn_dock.isVisible()
    ann_panel.btn_dock.click()
    QApplication.processEvents()
    assert w.annotations_dock.mode() == workspace_aux_dock.MODE_DOCK
    assert not ann_win.isVisible()

    # Detailed Readouts dock height resize + float + close-to-redock
    w.event_search.hide_panel()
    w.annotations_dock.hide_panel()
    QApplication.processEvents()
    ws.live_readouts.set_docked_height(180, persist=True)
    assert ws.live_readouts.docked_height() == 180
    assert ws.live_readouts.table.height() == 180
    ws.popout_live_readouts()
    QApplication.processEvents()
    assert ws.readout_popover.isVisible() and not hasattr(ws.readout_popover, "btn_redock")
    ws.readout_popover.btn_close.click()
    QApplication.processEvents()
    assert not ws.readout_popover.isVisible()
    assert ws.live_readouts.parentWidget() is ws._main_col
    assert ws.live_readouts.table.maximumHeight() == 180

    # Re-open Event Search for float + redock preserving results
    w.event_search.show_panel(esd.MODE_DOCK)
    QApplication.processEvents()

    # Event Search float + inner dock icon redock preserves results
    es_panel = w.event_search.panel()
    events = _run_event_search(es_panel)
    assert len(events) >= 1
    w.event_search.toggle_dock_float()
    QApplication.processEvents()
    es_win = w.event_search.window()
    assert es_win is not None and es_win.isVisible() and not hasattr(es_win, "btn_redock")
    assert es_panel.btn_dock.isVisible()
    es_panel.btn_dock.click()
    QApplication.processEvents()
    assert w.event_search.mode() == esd.MODE_DOCK
    assert len(es_panel.events()) == len(events)

    # EN / ZH + dark / light live retranslation on auxiliary panels without crash or CJK leak
    w.set_language_mode("en", persist=False)
    w.set_theme_mode("dark", persist=False)
    QApplication.processEvents()
    assert ann_panel.btn_collapse.text() == "Annotations"
    assert ui.commands.reset_layout.text() == "Reset default layout"
    assert not i18n.has_cjk(ui.commands.reset_layout.text())
    assert not i18n.has_cjk(ann_panel.btn_collapse.text())


# ---------------------------------------------------------------------------
# 3. Full-canvas (focus) mode roundtrip restores every panel exactly
# ---------------------------------------------------------------------------
def test_full_canvas_mode_roundtrip_restores_all_panels(loaded_workbench) -> None:
    w, ws, _keys, _tmp = loaded_workbench
    ui = w.workspace_prototype

    # Arrange a complex layout: menu hidden, view bar visible, left sidebar open,
    # Event Search docked, Annotations docked, Detailed Readouts expanded
    ui.set_menu_visible(False)
    ui.set_tabs_visible(True)
    w._set_preview_sidebar_open(True, animate=False)
    w.event_search.show_panel(esd.MODE_DOCK)
    w.annotations_dock.show_panel(workspace_aux_dock.MODE_DOCK)
    ws.set_live_readouts_expanded(True)
    QApplication.processEvents()

    assert not w.menuBar().isVisible() and w.global_top_bar.isVisible()
    assert w._preview_sidebar_open is True
    assert w.event_search.mode() == esd.MODE_DOCK
    assert w.annotations_dock.mode() == workspace_aux_dock.MODE_DOCK
    assert ws.live_readouts.is_expanded()

    # Enter full-canvas mode (F11)
    ui.commands.clean.trigger()
    QApplication.processEvents()
    assert ui.clean is True
    assert not w.menuBar().isVisible()
    assert not w.global_top_bar.isVisible()
    assert w._preview_sidebar_open is False
    assert w.event_search.mode() == esd.MODE_HIDDEN
    assert w.annotations_dock.mode() == workspace_aux_dock.MODE_HIDDEN
    assert not ws.live_readouts.is_expanded()
    assert ui.commands.bars.exit.isVisible()

    # Exit via Esc -> every single panel returns to exact pre-clean state
    QTest.keyClick(w, Qt.Key.Key_Escape)
    QApplication.processEvents()
    assert ui.clean is False
    assert not w.menuBar().isVisible()
    assert w.global_top_bar.isVisible()
    assert w._preview_sidebar_open is True
    assert w.event_search.mode() == esd.MODE_DOCK
    assert w.annotations_dock.mode() == workspace_aux_dock.MODE_DOCK
    assert ws.live_readouts.is_expanded()

    # Also verify pre-clean closed sidebar stays closed after roundtrip
    w._set_preview_sidebar_open(False, animate=False)
    ui.commands.clean.trigger()
    QApplication.processEvents()
    ui.commands.bars.exit.click()
    QApplication.processEvents()
    assert ui.clean is False
    assert w._preview_sidebar_open is False


# ---------------------------------------------------------------------------
# 4. Unified context menus (all 5 objects) + subtle "⋯" entries
# ---------------------------------------------------------------------------
def test_unified_context_menus_and_more_buttons_across_objects(loaded_workbench, monkeypatch) -> None:
    w, ws, keys, _tmp = loaded_workbench
    ui = w.workspace_prototype
    panel = w.selected_panel

    # Helper to inspect & click a menu item by substring
    def _pick_on_popup(target_sub: str, seen_texts: list[str], *, submenu_sub: str | None = None):
        attempts = {"n": 0}

        def _act():
            menu = QApplication.activePopupWidget()
            if not isinstance(menu, QMenu):
                attempts["n"] += 1
                if attempts["n"] < 25:
                    QTimer.singleShot(20, _act)
                return
            for a in menu.actions():
                if a.isSeparator():
                    continue
                seen_texts.append(a.text())
                if a.menu() is not None:
                    for sa in a.menu().actions():
                        if not sa.isSeparator():
                            seen_texts.append(f"{a.text()}::{sa.text()}")
            chosen = None
            if submenu_sub is not None:
                parent_act = next((a for a in menu.actions() if submenu_sub in a.text() and a.menu()), None)
                if parent_act is not None:
                    chosen = next((sa for sa in parent_act.menu().actions() if target_sub in sa.text()), None)
            else:
                chosen = next((a for a in menu.actions() if target_sub in a.text()), None)
            if chosen is not None:
                if submenu_sub is not None and parent_act is not None and parent_act.menu() is not None:
                    sub = parent_act.menu()
                    menu.setActiveAction(parent_act)
                    QApplication.processEvents()
                    QTest.keyClick(menu, Qt.Key.Key_Right)
                    for _ in range(10):
                        QApplication.processEvents()
                        if sub.isVisible():
                            break
                        QTest.qWait(15)
                    if sub.isVisible():
                        sub.setActiveAction(chosen)
                        QApplication.processEvents()
                        QTest.mouseClick(sub, Qt.MouseButton.LeftButton, pos=sub.actionGeometry(chosen).center())
                        QApplication.processEvents()
                        if menu.isVisible():
                            menu.close()
                    else:
                        chosen.trigger()
                        menu.close()
                else:
                    QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(chosen).center())
            else:
                menu.close()
        return _act

    # 1) Left signal row context menu uses unified signal menu (without extra header "⋯" clutter)
    assert not hasattr(ui, "btn_selected_more")
    assert not hasattr(ui, "source_bar")
    item0 = panel._items_by_key[keys[0]]
    panel.list.setCurrentItem(item0)
    item0.setSelected(True)
    QApplication.processEvents()
    sig_texts: list[str] = []
    QTimer.singleShot(20, _pick_on_popup("隐藏曲线", sig_texts))
    panel._on_context_menu(panel.list.visualItemRect(item0).center())
    QApplication.processEvents()
    assert any("样式、泳道与更多" in t for t in sig_texts)
    assert not ws.canvas.is_key_visible(keys[0])
    ws.set_signal_visible(keys[0], True)

    # 2) Selected lane title bar exposes subtle "⋯" hit rect ("style") & opens unified signal menu
    ws.canvas.set_selected_key(keys[0])
    ws.canvas.grab()
    QApplication.processEvents()
    style_hits = [r for act, k, r in ws.canvas._lane_action_rects if act == "style" and k == keys[0]]
    assert style_hits, "Selected lane 20px header should expose a subtle '⋯' action rect"

    # 3) Y-axis context menu includes range, auto range, unit/precision, enum ticks toggle, and ref line
    enum_key = "ch1/VehSpd/SpdValid"
    ws.canvas._signal_meta.setdefault(enum_key, {})["enum_values"] = {0: "Invalid", 1: "Valid"}
    assert ws.canvas.show_enum_ticks() is True
    bands = ws.canvas._y_axis_bands()
    enum_band = next((b for _aid, bks, b in bands if bks == [enum_key]), None)
    assert enum_band is not None
    ws.canvas._last_context_pos = enum_band.center()
    y_texts: list[str] = []
    QTimer.singleShot(20, _pick_on_popup("枚举刻度", y_texts, submenu_sub="Y 轴设置"))
    ws._on_canvas_context_menu(QPoint(120, 120))
    assert any("Y 轴设置::坐标轴范围" in t for t in y_texts)
    assert any("Y 轴设置::单位与显示精度" in t for t in y_texts)
    assert any("Y 轴设置::枚举刻度" in t for t in y_texts)
    assert any("Y 轴设置::添加水平参考线" in t for t in y_texts)
    assert ws.canvas.show_enum_ticks() is False
    ws.canvas.set_show_enum_ticks(True)

    # 4) Waveform & lane context menu toggles grid line cleanly
    assert ws.canvas.show_grid() is True
    lane0_rect = ws.canvas._lane_group_rects()[0][2]
    ws.canvas._last_context_pos = lane0_rect.center()
    disp_texts: list[str] = []
    QTimer.singleShot(20, _pick_on_popup("显示网格线", disp_texts, submenu_sub="显示与泳道"))
    ws._on_canvas_context_menu(QPoint(180, 180))
    assert any("显示与泳道::显示网格线" in t for t in disp_texts)
    assert any("显示与泳道::恢复默认布局" in t for t in disp_texts)
    assert any("显示与泳道::独立大图窗口打开此泳道" in t for t in disp_texts)
    assert ws.canvas.show_grid() is False
    ws.canvas.set_show_grid(True)

    # 5) Event Search table context menu + "⋯" button sets A/B range and fills batch export range
    es_panel = w.event_search.show_panel(esd.MODE_DOCK)
    events = _run_event_search(es_panel)
    assert len(events) >= 1
    es_panel.select_source_row(0)
    QApplication.processEvents()
    assert es_panel.btn_more.isEnabled()
    ev_texts: list[str] = []
    QTimer.singleShot(20, _pick_on_popup("设为 A/B 游标范围", ev_texts))
    es_panel.btn_more.click()
    QApplication.processEvents()
    assert any("定位到此事件" in t for t in ev_texts)
    assert any("导出时间段" in t for t in ev_texts)
    assert ws.ab_range() is not None

    # 6) Data Source unified context menu works via manager BLF list right-click
    src_texts: list[str] = []
    QTimer.singleShot(20, _pick_on_popup("不存在", src_texts))
    ui.commands.exec_source_summary_menu(w.mapToGlobal(QPoint(120, 120)))
    QApplication.processEvents()
    assert any("绑定 DBC" in t for t in src_texts)
    assert any("重新解析" in t for t in src_texts)


# ---------------------------------------------------------------------------
# 5. Keyboard focus & shortcut hygiene (no hijacking text inputs!)
# ---------------------------------------------------------------------------
def test_keyboard_focus_protects_inputs_and_x_shortcut_fits_time_axis(loaded_workbench) -> None:
    w, ws, keys, _tmp = loaded_workbench
    panel = w.selected_panel

    # Lock a Y override and zoom X, then verify 'X' shortcut fits time axis while preserving Y override
    full_x = tuple(ws.canvas._full)
    zoom_x = (full_x[0], full_x[0] + (full_x[1] - full_x[0]) * 0.3)
    ws.canvas.set_view_window(zoom_x[0], zoom_x[1], coarse=False)
    ws.canvas.set_y_override(keys[0], -10.0, 99.0)
    ws.canvas.setFocus()
    QApplication.processEvents()

    # Trigger X shortcut via PreviewWorkspace shortcut list / keyClick on canvas
    QTest.keyClick(ws.canvas, Qt.Key.Key_X)
    QApplication.processEvents()
    assert ws.current_view_window()[1] == pytest.approx(full_x[1], rel=1e-3)
    assert ws.canvas.y_override(keys[0]) == (-10.0, 99.0)

    # Zoom X again, focus EventSearchForm's editable signal combo & threshold spinbox,
    # and verify typing R / F / X / M / - / Left / Backspace does NOT hijack waveform canvas!
    ws.canvas.set_view_window(zoom_x[0], zoom_x[1], coarse=False)
    es_panel = w.event_search.show_panel(esd.MODE_DOCK)
    QApplication.processEvents()
    sig_edit = es_panel.form.signal_combo.lineEdit()
    assert sig_edit is not None
    sig_edit.setFocus()
    sig_edit.clear()
    QApplication.processEvents()

    before_view = ws.current_view_window()
    before_max = w._plot_maximized
    for key_qt in (Qt.Key.Key_R, Qt.Key.Key_F, Qt.Key.Key_X, Qt.Key.Key_M, Qt.Key.Key_Minus):
        ev_ov = QKeyEvent(QEvent.Type.ShortcutOverride, key_qt, Qt.KeyboardModifier.NoModifier, chr(key_qt).lower())
        QApplication.sendEvent(sig_edit, ev_ov)
        assert ev_ov.isAccepted(), f"ShortcutOverride should be accepted by focused input for {key_qt}"
        QTest.keyClick(sig_edit, key_qt)
    QApplication.processEvents()
    assert ws.current_view_window() == pytest.approx(before_view, abs=1e-4)
    assert w._plot_maximized == before_max
    assert len(sig_edit.text()) >= 4

    # Focus in left signal filter box: typing Delete / Backspace NEVER deletes signals,
    # and Esc blurs focus WITHOUT clearing active A/B cursors!
    ws.btn_ab.setChecked(True)
    ws.canvas.set_cursor_time("a", zoom_x[0])
    ws.canvas.set_cursor_time("b", zoom_x[1])
    QApplication.processEvents()
    assert ws.ab_range() is not None

    panel.edit_filter.setFocus()
    panel.edit_filter.setText("Spd")
    QApplication.processEvents()
    before_keys = list(panel.keys())
    QTest.keyClick(panel.edit_filter, Qt.Key.Key_Backspace)
    QTest.keyClick(panel.edit_filter, Qt.Key.Key_Delete)
    QApplication.processEvents()
    assert panel.keys() == before_keys

    QTest.keyClick(panel.edit_filter, Qt.Key.Key_Escape)
    QApplication.processEvents()
    assert not panel.edit_filter.hasFocus()
    assert ws.ab_range() is not None, "Esc while editing an input must not clear active A/B cursors"

    # ShortcutsDialog documents all Phase 3 shortcuts
    dlg = ShortcutsDialog(w)
    try:
        joined = " ".join(lbl.text() for lbl in dlg.findChildren(QLabel))
        assert "Ctrl + Shift + D" in joined and "Ctrl + Shift + F" in joined and "F11" in joined and "F10" in joined
    finally:
        dlg.deleteLater()


# ---------------------------------------------------------------------------
# 6. Multi-screen unplug live clamping & Reset Default Layout preserves project
# ---------------------------------------------------------------------------
def test_screen_change_preserves_maximized_window(workbench) -> None:
    w, _ = workbench
    w.showMaximized()
    _wait(w.isMaximized)
    # Windows at 200% can round the client bottom one pixel past the work area.
    area = w.geometry().adjusted(0, 0, 0, -1)
    normal = w.normalGeometry()
    w.workspace_prototype.layout.ensure_all_windows_on_screen([("PRIMARY", area)])
    QApplication.processEvents()
    assert w.isMaximized()
    assert w.normalGeometry() == normal


@pytest.mark.skipif(os.getenv("FBLF_DUAL_SCREEN") not in ("simulate", "live"),
                    reason="requires an extended desktop with two screens")
def test_extended_desktop_recovery(loaded_workbench) -> None:
    """Move real windows across screens. Only live mode waits for actual display events."""
    w, ws, keys, _ = loaded_workbench
    app = QApplication.instance()
    assert len(app.screens()) == 2
    primary = app.primaryScreen()
    secondary = next(s for s in app.screens() if s != primary)
    session = ws.canvas.session
    w.showMaximized()
    _wait(lambda: w.isMaximized() and w.screen() == primary)
    ws.popout_legend_panel()
    ws.popout_live_readouts()
    ws.popout_axis_panel()
    w.event_search.show_panel(esd.MODE_FLOAT)
    w.annotations_dock.show_panel(workspace_aux_dock.MODE_FLOAT)
    ui = w.workspace_prototype
    ui.open_manager()
    windows = (ws.legend_popover, ws.readout_popover, ws.view_popover,
               w.event_search.window(), w.annotations_dock.window(), ui.manager)

    def on_screen(win, screen):
        area = screen.availableGeometry()
        return (win.isVisible() and win.screen() == screen
                and win.devicePixelRatioF() == screen.devicePixelRatio()
                and area.contains(win.geometry().topLeft())
                and area.contains(win.geometry().topRight()))

    for win in windows:
        win.move(secondary.availableGeometry().topLeft() + QPoint(60, 60))
    _wait(lambda: all(on_screen(win, secondary) for win in windows))
    live = os.environ["FBLF_DUAL_SCREEN"] == "live"
    if live:
        removed = QSignalSpy(app.screenRemoved)
        added = QSignalSpy(app.screenAdded)
        print("Disconnect the secondary display now.", flush=True)
        _wait(lambda: removed.count() > 0 and len(app.screens()) == 1, 120)
    else:
        ui.layout.ensure_all_windows_on_screen([(primary.name(), primary.availableGeometry())])
    _wait(lambda: all(on_screen(win, primary) for win in windows))
    assert w.isMaximized()
    if live:
        print("Reconnect the secondary display now.", flush=True)
        _wait(lambda: added.count() > 0 and len(app.screens()) == 2, 120)
        _wait(lambda: all(any(on_screen(win, s) for s in app.screens()) for win in windows))
    for pop in windows[:3]:
        QTest.mouseClick(pop.btn_close, Qt.MouseButton.LeftButton)
        assert not pop.isVisible()
    for dock in (w.event_search, w.annotations_dock):
        dock.toggle_dock_float()
        assert dock.mode() == "dock"
    assert w.isMaximized() and ws.canvas.session is session
    assert set(ws.canvas.keys()) == set(keys)


def test_live_unplug_clamping_and_reset_layout_preserves_project(loaded_workbench) -> None:
    w, ws, keys, _tmp = loaded_workbench
    ui = w.workspace_prototype
    session_before = ws.canvas.session

    # Add co-axis group, annotation, and event search results to prove reset preserves ALL user data
    ws.create_axis_group("电压共轴", keys[:2])
    w.annotation_store.add(ea.Annotation(start=0.1, end=0.4, label="重要异常", note="不可清空"))
    es_panel = w.event_search.show_panel(esd.MODE_FLOAT)
    events = _run_event_search(es_panel)
    assert len(events) >= 1

    # Float Signals, Detailed Readouts, and Annotations onto a simulated disconnected 2nd monitor
    ws.popout_legend_panel()
    ws.popout_live_readouts()
    w.annotations_dock.show_panel(workspace_aux_dock.MODE_FLOAT)
    QApplication.processEvents()

    off_rect = QRect(3200, 140, 520, 320)
    for win in (
        ws.legend_popover,
        ws.readout_popover,
        w.event_search.window(),
        w.annotations_dock.window(),
    ):
        assert win is not None and win.isVisible()
        win.setGeometry(off_rect)

    single = [("PRIMARY", QRect(0, 0, 1280, 720))]
    adjusted = ui.layout.ensure_all_windows_on_screen(single)
    assert adjusted >= 4
    for win in (
        ws.legend_popover,
        ws.readout_popover,
        w.event_search.window(),
        w.annotations_dock.window(),
    ):
        g = win.geometry()
        assert single[0][1].contains(g.topLeft())
        assert single[0][1].contains(g.topRight())
        assert win.btn_close.isVisible() and not hasattr(win, "btn_redock")

    # Distort layout: hide menu bar, hide view bar, narrow sidebar, widen Y column, enter clean mode
    ui.set_menu_visible(False)
    ui.set_tabs_visible(False)
    w.selected_panel.set_val_col_width(190)
    ws.live_readouts.set_docked_height(210, persist=True)
    ui.set_clean(True)
    QApplication.processEvents()

    # Trigger "视图 → 恢复默认布局"
    ui.commands.reset_layout.trigger()
    QApplication.processEvents()

    # Layout restored cleanly
    assert ui.clean is False
    assert w.menuBar().isVisible() and w.global_top_bar.isVisible()
    assert w._preview_sidebar_open is True and w._sidebar_pinned is True
    assert not ws.legend_popover.isVisible()
    assert w.selected_panel.parentWidget() is w.preview_sidebar
    assert not ws.readout_popover.isVisible()
    assert ws.live_readouts.parentWidget() is ws._main_col
    assert ws.live_readouts.docked_height() == ws.live_readouts.DOCKED_TABLE_HEIGHT
    assert not ws.floating_hud.isWindow()
    assert w.event_search.mode() == esd.MODE_HIDDEN
    assert w.annotations_dock.mode() == workspace_aux_dock.MODE_HIDDEN

    # Project, data sources, selection, co-axis, annotations, event search results, and PlotSession 100% preserved!
    assert len(w.entries) == 1
    assert set(w.dbc_by_channel.keys()) == {1, 2}
    assert set(ws.canvas.keys()) == set(keys)
    assert ws.canvas.axis_groups() == {"电压共轴": keys[:2]}
    assert w.annotation_store.count() == 1
    assert w.annotation_store.annotations()[0].label == "重要异常"
    assert len(es_panel.events()) == len(events)
    assert ws.canvas.session is session_before


# ---------------------------------------------------------------------------
# 7. Corrupt ui_prefs.v1 never crashes startup or blocks opening an .fbc project
# ---------------------------------------------------------------------------
def test_corrupt_layout_file_falls_back_and_opens_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg_dir = tmp_path / "corrupt-cfg"
    log_dir = tmp_path / "corrupt-logs"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("FBLF_CONFIG_DIR", str(cfg_dir))
    monkeypatch.setenv("FAST_BLF_LOG_DIR", str(log_dir))
    monkeypatch.setenv("FBLF_NO_RESTORE_WORKSPACE", "1")
    monkeypatch.setenv("FBLF_NO_AUTO_UPDATE", "1")
    presets._DIR_CACHE.clear()

    # Step 1: Create a real .fbc project first
    app = QApplication.instance() or QApplication([])
    w1 = main.build_main_window(prototype=False)
    w1.preview_cache_dir = str(tmp_path / "cache")
    w1.quiet_dialogs = True
    w1._restore_last_workspace_enabled = False
    w1._suppress_workspace_save = True
    fbc_path = tmp_path / "safe_project.fbc"
    try:
        w1.add_blf_paths([str(FIXTURES / "multi_channel.blf")])
        _wait(lambda: w1.scan_worker is None)
        w1.bind_dbc_to_channel(1, str(FIXTURES / "demo.dbc"))
        w1.start_parse_signals()
        _wait(lambda: w1.scan_worker is None and w1.dbc_worker is None)
        w1.annotation_store.add(ea.Annotation(start=0.2, end=0.5, label="保留标注"))
        assert w1.save_fbc_project(str(fbc_path)) is not None
    finally:
        w1.close()
        app.processEvents()

    # Step 2: Corrupt ui_prefs.v1 with invalid JSON, then with corrupt field types & bad schema version
    prefs_file = cfg_dir / "ui_prefs.v1"
    for payload in (
        "{not valid json!!!",
        json.dumps(["wrong", "root", "type"]),
        json.dumps({
            "theme": "light",
            "workspace_layout_version": 99,
            "main_window": {"w": "NaN", "h": -100},
            "preview_splitter": ["oops", None],
            "event_search": "broken",
            "annotations_dock": {"dock_height": "bad", "float": {"x": "bad"}},
            "live_readout_dock_height": -999,
        }),
    ):
        prefs_file.write_text(payload, encoding="utf-8")
        w2 = main.build_main_window(prototype=False)
        w2.preview_cache_dir = str(tmp_path / "cache")
        w2.quiet_dialogs = True
        w2._restore_last_workspace_enabled = False
        w2._suppress_workspace_save = True
        try:
            app.processEvents()
            assert w2.menuBar().isVisible() and w2.global_top_bar.isVisible()
            assert w2.open_fbc_project(str(fbc_path)) is not None
            _wait(lambda: w2.scan_worker is None and w2.dbc_worker is None)
            assert len(w2.entries) == 1
            assert 1 in w2.dbc_by_channel
            assert w2.annotation_store.count() == 1
            assert w2.annotation_store.annotations()[0].label == "保留标注"
        finally:
            w2.close()
            app.processEvents()
