"""Real-entry lifecycle, reverse-restore, close->destroy->relaunch persistence,
and narrow/i18n anti-truncation integration tests covering Phase 2 & Phase 3 changes.
"""
from __future__ import annotations

import gc
import json
import os
from pathlib import Path
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QRect, QSize, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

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
from gui.plot_selected_list import _SEL_KEY_ROLE


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _wait(predicate, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline
        QTest.qWait(15)
    QApplication.processEvents()


def _destroy_window(app: QApplication, window) -> None:
    """Close normally (flushing disk prefs) and destroy the QWidget instance completely."""
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    gc.collect()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def _launch_real_window(tmp_path: Path) -> main.MainWindow:
    """Launch through the application's real formal startup entry ``build_main_window``."""
    w = main.build_main_window(prototype=False)
    w.preview_cache_dir = str(tmp_path / "cache")
    w.quiet_dialogs = True
    w._restore_last_workspace_enabled = False
    w._suppress_workspace_save = True
    QApplication.processEvents()
    return w


def _load_demo_four_signals(w: main.MainWindow) -> list[str]:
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
        assert item is not None, f"Missing signal {k}"
        item.setCheckState(Qt.CheckState.Checked)
    ws = w.preview_workspace
    ws.btn_start_preview.click()
    _wait(
        lambda: w.plot_worker is None
        and ws.has_data()
        and set(keys) <= set(ws.canvas.keys())
        and not ws.loading_keys()
    )
    return keys


def _visible_signal_row_keys(panel) -> list[str]:
    out: list[str] = []
    for i in range(panel.list.count()):
        it = panel.list.item(i)
        if it is None or it.isHidden() or panel.list.is_group_header(it):
            continue
        k = it.data(_SEL_KEY_ROLE)
        if k:
            out.append(str(k))
    return out


@pytest.fixture
def isolated_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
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
    try:
        yield app, tmp_path, cfg_dir
    finally:
        i18n.set_language_pref(old_lang)
        main.load_theme(app, old_mode)
        presets._DIR_CACHE.clear()


# ---------------------------------------------------------------------------
# 1. Real entry: state changes & full reverse restoration
# ---------------------------------------------------------------------------
def test_real_entry_state_change_and_reverse_restore(isolated_app) -> None:
    app, tmp_path, _cfg = isolated_app
    w = _launch_real_window(tmp_path)
    try:
        w.resize(1366, 768)
        app.processEvents()
        keys = _load_demo_four_signals(w)
        ws = w.preview_workspace
        ui = w.workspace_prototype
        panel = w.selected_panel
        session_before = ws.canvas.session

        ws.create_axis_group("车速共轴", keys[:2])
        ws.btn_ab.setChecked(True)
        t0, t1 = ws.current_view_window()
        ws.canvas.set_cursor_time("a", t0 + (t1 - t0) * 0.25)
        ws.canvas.set_cursor_time("b", t0 + (t1 - t0) * 0.65)
        ws.set_live_readouts_expanded(True)
        app.processEvents()

        orig_canonical = list(panel.keys())
        orig_visual = _visible_signal_row_keys(panel)
        assert set(orig_visual) == set(keys)

        # (a) Hide signal -> reverse restore show (data & session preserved, readout restores)
        panel.visibility_toggled.emit(keys[0], False)
        app.processEvents()
        assert not ws.canvas.is_key_visible(keys[0])
        assert keys[0] in panel.keys()
        assert ws.canvas.session is session_before
        row0 = next(r for r in range(ws.live_readouts.model.rowCount()) if ws.live_readouts.model.row_key(r) == keys[0])
        assert ws.live_readouts.model.data(ws.live_readouts.model.index(row0, 5)) == "—"

        panel.visibility_toggled.emit(keys[0], True)
        app.processEvents()
        assert ws.canvas.is_key_visible(keys[0])
        # Restoring a hidden lane may reactivate its key before the worker
        # delivers A. Wait for the public cell, not an intermediate idle worker.
        _wait(lambda: ws.live_readouts.model.data(ws.live_readouts.model.index(row0, 5)) != "—")
        assert ws.live_readouts.model.data(ws.live_readouts.model.index(row0, 5)) != "—"
        assert ws.canvas.session is session_before

        # (b) Local filter -> unmatched empty hint -> clear filter reverse restore
        panel.edit_filter.setText("Temp1")
        app.processEvents()
        assert panel.filter_text() == "Temp1"
        assert panel.list.property("dragLocked") is True
        assert _visible_signal_row_keys(panel) == ["ch1/BattTemp/Temp1"]
        assert set(ws.canvas.keys()) == set(keys)

        panel.edit_filter.setText("UNMATCHED_SIGNAL_ZZZ")
        app.processEvents()
        assert panel._filter_empty_wrap.isVisible()
        panel.btn_clear_filter.click()
        app.processEvents()
        assert panel.filter_text() == ""
        assert not panel._filter_empty_wrap.isVisible()
        assert panel.list.property("dragLocked") is False
        assert _visible_signal_row_keys(panel) == orig_visual

        # (c) Sort (Y snapshot desc -> Unit asc) -> 1-click Restore Default reverse restore
        panel.sort_by_column("y", False, resnapshot=True)
        app.processEvents()
        assert panel.sort_banner.isVisible()
        assert panel.sort_banner.btn_refresh.isVisible()
        assert panel.list.property("dragLocked") is True
        assert list(panel.keys()) == orig_canonical

        panel.sort_by_column("unit", True, resnapshot=False)
        app.processEvents()
        assert panel.sort_state().column == "unit"
        assert not panel.sort_banner.btn_refresh.isVisible()
        assert "单位" in panel._lbl_name_col.text()

        panel.sort_banner.btn_restore.click()
        app.processEvents()
        assert panel.sort_state().is_default is True
        assert not panel.sort_banner.isVisible()
        assert panel.list.property("dragLocked") is False
        assert list(panel.keys()) == orig_canonical
        assert _visible_signal_row_keys(panel) == orig_visual

        # (d) Top bars independent fold -> merged strip -> reverse restore both
        ui.commands.bars.fold_tabs.click()
        app.processEvents()
        assert w.menuBar().isVisible() and not w.global_top_bar.isVisible()
        ui.commands.bars.fold_menu.click()
        app.processEvents()
        assert not w.menuBar().isVisible() and not w.global_top_bar.isVisible()
        assert ui.commands.bars.strip.isVisible()

        ui.commands.bars.strip_menu.click()
        ui.commands.bars.restore_tabs.click()
        app.processEvents()
        assert w.menuBar().isVisible() and w.global_top_bar.isVisible()
        assert not ui.commands.bars.strip.isVisible()

        # (e) Grid & Enum ticks toggle -> reverse restore
        ws.canvas.set_show_grid(False)
        ws.canvas.set_show_enum_ticks(False)
        assert ws.canvas.show_grid() is False
        assert ws.canvas.show_enum_ticks() is False
        ws.canvas.set_show_grid(True)
        ws.canvas.set_show_enum_ticks(True)
        assert ws.canvas.show_grid() is True
        assert ws.canvas.show_enum_ticks() is True
    finally:
        _destroy_window(app, w)


# ---------------------------------------------------------------------------
# 2. Real entry: modify -> normal close -> destroy -> relaunch persistence roundtrip
# ---------------------------------------------------------------------------
def test_real_entry_close_destroy_relaunch_layout_persistence(isolated_app) -> None:
    app, tmp_path, cfg_dir = isolated_app

    # --- Instance 1: launch via formal entry, mutate Phase 2 + Phase 3 layout prefs, close & destroy ---
    w1 = _launch_real_window(tmp_path)
    w1.resize(1420, 820)
    app.processEvents()
    ws1 = w1.preview_workspace
    ui1 = w1.workspace_prototype

    w1.preview_splitter.setSizes([360, 1420 - 360 - 5])
    w1.btn_pin_sidebar.setChecked(False)
    w1.selected_panel.set_val_col_width(142, persist=True)

    # Fold both top bars (using real arrow button for view bar to cover immediate persistence!)
    ui1.set_menu_visible(False)
    ui1.commands.bars.fold_tabs.click()
    app.processEvents()
    assert not w1.menuBar().isVisible() and not w1.global_top_bar.isVisible()

    # Manager window split, size (within 800x600 offscreen screen), and BLF section collapse (no outer B6 bar)
    ui1.open_manager(focus_sources=True)
    ui1.manager.resize(760, 500)
    app.processEvents()
    ui1.management_split.setSizes([290, 470])
    app.processEvents()
    expected_sources_w = ui1.sources_host.width()
    assert expected_sources_w >= 260
    assert not hasattr(ui1.sources_host, "header")
    w1.set_sidebar_section_collapsed("blf", True)
    app.processEvents()
    ui1.manager.hide()
    app.processEvents()

    # Live Readouts custom docked height & column widths
    custom_cols = [30, 220, 80, 140, 120, 120, 120, 110]
    ws1.live_readouts.set_docked_height(196, persist=True)
    ws1.live_readouts.set_column_widths(custom_cols, persist=True)

    # Event Annotations dock height + float geometry -> immediate redock (must NOT lose moved float rect!)
    w1.annotations_dock.show_panel(workspace_aux_dock.MODE_DOCK)
    w1.annotations_dock.container().set_dock_height(188)
    w1.annotations_dock.toggle_dock_float()
    app.processEvents()
    ann_win1 = w1.annotations_dock.window()
    ann_win1.apply_saved_geometry(QRect(140, 130, 620, 320))
    w1.annotations_dock.panel().btn_dock.click()
    app.processEvents()
    assert w1.annotations_dock.mode() == workspace_aux_dock.MODE_DOCK

    # Event Search dock height + float geometry -> immediate redock (must NOT lose moved float rect!)
    w1.event_search.show_panel(esd.MODE_DOCK)
    w1.event_search.container().set_dock_height(396)
    w1.event_search.toggle_dock_float()
    app.processEvents()
    es_win1 = w1.event_search.window()
    es_win1.apply_saved_geometry(QRect(160, 150, 700, 440))
    w1.event_search.panel().btn_dock.click()
    app.processEvents()
    assert w1.event_search.mode() == esd.MODE_DOCK

    # Floating Readouts popover custom geometry persisted
    ws1.popout_live_readouts()
    app.processEvents()
    ws1.readout_popover.apply_saved_geometry(QRect(180, 160, 740, 300))
    ws1.readout_popover.geometry_changed.emit()
    ws1.readout_popover.btn_close.click()
    app.processEvents()

    _destroy_window(app, w1)
    del w1, ws1, ui1, ann_win1, es_win1

    # Verify disk file is clean & valid JSON with zero fallback warnings
    prefs_path = cfg_dir / "ui_prefs.v1"
    assert prefs_path.exists()
    raw_disk = json.loads(prefs_path.read_text(encoding="utf-8"))
    _sanitized, fell_back = workspace_layout.sanitize_layout_prefs(raw_disk)
    assert fell_back is False
    assert raw_disk.get("workspace_layout_version") == workspace_layout.LAYOUT_SCHEMA_VERSION

    # --- Instance 2: relaunch fresh from formal entry & verify EVERY persisted layout field ---
    w2 = _launch_real_window(tmp_path)
    try:
        ws2 = w2.preview_workspace
        ui2 = w2.workspace_prototype

        assert ui2.layout.fell_back_from_corrupt_prefs is False
        assert w2._preview_sidebar_width == 360
        assert w2._sidebar_pinned is False
        assert not w2.btn_pin_sidebar.isChecked()
        assert w2.selected_panel.val_col_width() == 142
        assert not w2.menuBar().isVisible()
        assert not w2.global_top_bar.isVisible()
        assert ui2.commands.bars.strip.isVisible()

        assert ui2.sources_host.saved_width() == expected_sources_w
        assert w2.is_sidebar_section_collapsed("blf") is True
        assert ui2.manager.size() == QSize(760, 500)

        assert ws2.live_readouts.docked_height() == 196
        assert ws2.live_readouts.column_widths()[1] == 220

        # Auxiliary docks restore BOTH docked height AND moved float size!
        w2.annotations_dock.show_panel(workspace_aux_dock.MODE_DOCK)
        app.processEvents()
        assert w2.annotations_dock.container().dock_height() == 188
        w2.annotations_dock.toggle_dock_float()
        app.processEvents()
        ann_win2 = w2.annotations_dock.window()
        assert ann_win2.width() == 620 and ann_win2.height() == 320

        w2.event_search.show_panel(esd.MODE_DOCK)
        app.processEvents()
        assert w2.event_search.container().dock_height() >= 396
        w2.event_search.toggle_dock_float()
        app.processEvents()
        es_win2 = w2.event_search.window()
        assert es_win2.width() == 700 and es_win2.height() == 440

        ws2.popout_live_readouts()
        app.processEvents()
        assert ws2.readout_popover.width() == 740 and ws2.readout_popover.height() == 300

        # Reset default layout -> close -> destroy -> relaunch Instance 3 and verify reset persisted!
        ui2.commands.reset_layout.trigger()
        app.processEvents()
    finally:
        _destroy_window(app, w2)
        del w2

    # --- Instance 3: relaunch after Reset Default Layout ---
    w3 = _launch_real_window(tmp_path)
    try:
        ws3 = w3.preview_workspace
        ui3 = w3.workspace_prototype
        assert w3.menuBar().isVisible()
        assert w3.global_top_bar.isVisible()
        assert w3._preview_sidebar_open is True
        assert w3._sidebar_pinned is True
        assert w3.selected_panel.val_col_width() is None
        assert ws3.live_readouts.docked_height() == ws3.live_readouts.DOCKED_TABLE_HEIGHT
        assert w3.is_sidebar_section_collapsed("blf") is False
    finally:
        _destroy_window(app, w3)


# ---------------------------------------------------------------------------
# 3. Regression: closing while in clean mode (F11) must NOT lose sidebar state
# ---------------------------------------------------------------------------
def test_close_in_clean_mode_preserves_sidebar_open_on_relaunch(isolated_app) -> None:
    app, tmp_path, _cfg = isolated_app

    w1 = _launch_real_window(tmp_path)
    assert w1._preview_sidebar_open is True
    w1.workspace_prototype.set_clean(True)
    app.processEvents()
    assert w1.workspace_prototype.clean is True
    assert w1._preview_sidebar_open is False
    _destroy_window(app, w1)
    del w1

    w2 = _launch_real_window(tmp_path)
    try:
        assert w2._preview_sidebar_open is True
        assert w2.menuBar().isVisible()
        assert w2.global_top_bar.isVisible()
    finally:
        _destroy_window(app, w2)


# ---------------------------------------------------------------------------
# 4. Regression: narrow header, collapsed top strip, and manager EN switch
#    never truncate buttons or clobber BLF filenames
# ---------------------------------------------------------------------------
def test_narrow_header_top_strip_and_manager_en_switch_no_truncation(isolated_app) -> None:
    app, tmp_path, _cfg = isolated_app
    w = _launch_real_window(tmp_path)
    try:
        w.resize(1366, 768)
        app.processEvents()
        _load_demo_four_signals(w)
        ui = w.workspace_prototype
        panel = w.selected_panel

        for lang in ("zh", "en"):
            w.set_language_mode(lang, persist=False)
            app.processEvents()

            # Narrow sidebar width sweep: detail button must never be squeezed narrower than sizeHint
            panel.sort_by_column("y", False, resnapshot=True)
            for sw in (252, 272, 292, 324):
                w.preview_splitter.setSizes([sw, 1366 - sw - 5])
                app.processEvents()
                assert ui.detail.width() >= ui.detail.sizeHint().width() - 2, (
                    f"detail button truncated at lang={lang} sw={sw}: "
                    f"w={ui.detail.width()} hint={ui.detail.sizeHint().width()} text={ui.detail.text()!r}"
                )
                assert panel.sort_banner.btn_refresh.width() >= panel.sort_banner.btn_refresh.sizeHint().width() - 2
                assert panel.sort_banner.btn_restore.width() >= panel.sort_banner.btn_restore.sizeHint().width() - 2
            panel.restore_default_sort()

            # Collapsed merged top strip: restore buttons must fit sizeHint cleanly
            ui.set_menu_visible(False)
            ui.set_tabs_visible(False)
            app.processEvents()
            bars = ui.commands.bars
            assert bars.strip.isVisible()
            assert bars.strip_menu.width() >= bars.strip_menu.sizeHint().width() - 2
            assert bars.strip_tabs.width() >= bars.strip_tabs.sizeHint().width() - 2
            ui.set_menu_visible(True)
            ui.set_tabs_visible(True)

            # Manager window at min size (700x410): compact BLF add button stays icon-only (no "+ Ad" clip)
            # and BLF filename is never clobbered to "..." by i18n!
            ui.open_manager(focus_sources=True)
            ui.manager.resize(700, 410)
            app.processEvents()
            assert w.btn_blf_accordion_add.width() >= w.btn_blf_accordion_add.sizeHint().width() - 2
            blf_texts = [lbl.text() for lbl in w.blf_side_list.findChildren(QLabel)]
            assert any("multi_channel" in t for t in blf_texts), f"BLF filename clobbered in {lang}: {blf_texts}"
            ui.manager.hide()
            app.processEvents()
    finally:
        _destroy_window(app, w)
