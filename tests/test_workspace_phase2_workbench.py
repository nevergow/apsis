"""Phase 2 regression tests for the Left Data & Signal Workbench (UI_REFACTOR_SPEC §4)."""
from __future__ import annotations

import os
from pathlib import Path
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu

from cli.v2_variables import DbcBindingRecord, VARIABLES_FILENAME, VariableStore
import fast_blf_core as core
from gui import computed_expr, i18n, main, presets, theme_tokens, workspace_library, workspace_sources
from gui.plot_format import ReferenceLine
from gui.plot_selected_list import (
    _SEL_GROUP_HEADER_ROLE,
    _SEL_GROUP_ROLE,
    _SEL_KEY_ROLE,
    _SEL_VAL_ROLE,
)
from gui.workspace_signal_sort_drag import (
    WORKBENCH_DRAG_MIME,
    DragPayload,
)
from gui.workspace_signal_sort import status_placeholder

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _wait(predicate, timeout_s: float = 15.0) -> None:
    deadline = time.monotonic() + timeout_s
    while not predicate():
        assert time.monotonic() < deadline, "Timed out waiting for async GUI condition"
        QTest.qWait(15)
    QApplication.processEvents()


def _visual_rows(panel) -> list[tuple[str, str, str]]:
    """Return ``[(kind, key_or_group, parent_group), ...]`` for non-hidden rows in ``panel.list``."""
    out: list[tuple[str, str, str]] = []
    for i in range(panel.list.count()):
        it = panel.list.item(i)
        if it is None or it.isHidden():
            continue
        hdr = str(it.data(_SEL_GROUP_HEADER_ROLE) or "").strip()
        if hdr:
            out.append(("header", hdr, ""))
        else:
            out.append(("signal", str(it.data(_SEL_KEY_ROLE) or ""), str(it.data(_SEL_GROUP_ROLE) or "")))
    return out


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    cfg_dir = tmp_path / "config"
    monkeypatch.setenv("FBLF_CONFIG_DIR", str(cfg_dir))
    monkeypatch.setenv("FBLF_NO_RESTORE_WORKSPACE", "1")
    presets._DIR_CACHE.clear()
    app = QApplication.instance() or QApplication([])
    prev_lang, prev_mode = i18n.get_language_pref(), theme_tokens.get_mode()
    main.load_theme(app, "light")
    presets.save_settings({"language": "zh"})
    i18n.set_language_pref("zh")
    try:
        yield cfg_dir, tmp_path
    finally:
        QApplication.processEvents()
        i18n.set_language_pref(prev_lang)
        main.load_theme(app, prev_mode)


def test_default_formal_entry_partition_ratio_memory_and_upward_collapse(isolated_env) -> None:
    _cfg_dir, tmp_path = isolated_env
    w1 = main.build_main_window()
    w1.quiet_dialogs = True
    w1.preview_cache_dir = str(tmp_path / "cache1")
    w1.resize(1440, 860)
    w1.show()
    QApplication.processEvents()

    try:
        # 1) Default formal startup enables new workbench without prototype title suffix
        assert hasattr(w1, "workspace_prototype")
        assert "Workspace Prototype" not in w1.windowTitle()
        ui = w1.workspace_prototype
        assert ui.source_bar.isVisible()

        # 2) Open Data Sources & Signal Library manager: test upward collapse hard requirement
        ui.open_manager(focus_sources=True)
        QApplication.processEvents()
        host = ui.sources_host
        assert not host.is_sources_collapsed()
        assert not w1.is_sidebar_section_collapsed("blf")
        assert not w1.is_sidebar_section_collapsed("other")

        # Adjust vertical ratio between Logs and External Data, and horizontal ratio vs Signal Library
        w1.preview_sidebar_splitter.setSizes([310, 170])
        host._record_live_heights()  # noqa: SLF001
        ui.management_split.setSizes([410, 550])
        ui._on_manager_split_moved()  # noqa: SLF001
        w1.preview_splitter.setSizes([364, 1070])
        QApplication.processEvents()

        # Collapse BLF logs -> BLF locks to 34px header, External Data expands without blank gap
        w1.set_sidebar_section_collapsed("blf", True)
        QApplication.processEvents()
        assert w1.blf_panel.height() == 34
        assert not host.bottom_fill.isVisible()
        assert w1.external_side_panel.height() > 200

        # Collapse External Data too -> both headers pack tightly at top (<= 75px), bottom_fill absorbs blank space
        w1.set_sidebar_section_collapsed("other", True)
        QApplication.processEvents()
        assert w1.blf_panel.height() == 34
        assert w1.external_side_panel.height() == 34
        assert w1.preview_sidebar_splitter.maximumHeight() <= 75
        assert host.bottom_fill.isVisible()
        assert host.bottom_fill.height() > 200

        # Re-expand both -> bottom_fill hides and saved vertical proportion (310 : 170) restores
        w1.set_sidebar_section_collapsed("blf", False)
        w1.set_sidebar_section_collapsed("other", False)
        QApplication.processEvents()
        assert not host.bottom_fill.isVisible()
        s_blf, s_other = w1.preview_sidebar_splitter.sizes()
        assert s_blf > s_other

        # One-click collapse Data Sources column to widen Signal Library, then re-expand restores 410px width
        host.set_sources_collapsed(True, emit=True)
        QApplication.processEvents()
        assert ui.management_split.sizes()[0] <= 46
        host.set_sources_collapsed(False, emit=True)
        QApplication.processEvents()
        assert ui.management_split.sizes()[0] >= 360

        # Collapse BLF section and set pin=False before closing to verify cross-session persistence
        w1.set_sidebar_section_collapsed("blf", True)
        host.set_pinned(False, emit=True)
        w1._save_window_prefs()  # noqa: SLF001
    finally:
        w1.close()
        QApplication.processEvents()

    # 3) Reopen a fresh MainWindow in the same config dir -> ratios & collapsed/pin states restore!
    w2 = main.build_main_window()
    w2.quiet_dialogs = True
    w2.resize(1440, 860)
    w2.show()
    QApplication.processEvents()
    try:
        ui2 = w2.workspace_prototype
        assert w2.preview_splitter.sizes()[0] == pytest.approx(364, abs=16)
        assert w2.is_sidebar_section_collapsed("blf") is True
        assert w2.is_sidebar_section_collapsed("other") is False
        assert ui2.sources_host.is_pinned() is False
        assert ui2.sources_host.saved_width() == pytest.approx(410, abs=16)
    finally:
        w2.close()
        QApplication.processEvents()


def test_multi_channel_source_anomalies_and_drop_target_hints(isolated_env) -> None:
    _cfg_dir, tmp_path = isolated_env
    w = main.build_main_window()
    w.quiet_dialogs = True
    w.preview_cache_dir = str(tmp_path / "cache")
    w.show()
    QApplication.processEvents()

    try:
        ui = w.workspace_prototype
        # 1) Add multi-channel BLF (has Ch1 & Ch2) with 0 DBC -> left summary bar immediately flags Bind DBC
        w.add_blf_paths([str(FIXTURES / "multi_channel.blf")])
        QApplication.processEvents()
        assert "DBC" in ui.source_bar.lbl_status.text()

        # 2) Bind DBC ONLY to Ch1 and parse -> Ch2 unbound DBC must still be detected when manager is closed!
        w.bind_dbc_to_channel(1, str(FIXTURES / "demo.dbc"))
        w.start_parse_signals()
        _wait(lambda: not w._is_blf_scanning() and not w._is_dbc_parsing() and w.signal_model.rowCount() > 0)
        ui.manager.hide()
        ui.refresh()
        diag = workspace_sources.diagnose_sources(w)
        assert 2 in diag.unbound_channels
        assert "Ch2" in ui.source_bar.lbl_status.text()

        # Clicking left summary bar when collapsed Data Sources has issues auto-expands Data Sources
        ui.sources_host.set_sources_collapsed(True, emit=True)
        QTest.mouseClick(ui.source_bar, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
        assert ui.manager.isVisible()
        assert not ui.sources_host.is_sources_collapsed()

        # 3) Bind Ch2 DBC and re-parse -> unbound warning clears
        w.bind_dbc_to_channel(2, str(FIXTURES / "demo.dbc"))
        w.start_parse_signals()
        _wait(lambda: not w._is_blf_scanning() and not w._is_dbc_parsing())
        diag_ok = workspace_sources.diagnose_sources(w)
        assert diag_ok.unbound_channels == []

        # 4) Drop target description covers .fbc, .blf, .dbc, and .csv
        urls = [
            QUrl.fromLocalFile(str(tmp_path / "demo.fbc")),
            QUrl.fromLocalFile(str(FIXTURES / "multi_channel.blf")),
            QUrl.fromLocalFile(str(FIXTURES / "demo.dbc")),
            QUrl.fromLocalFile(str(tmp_path / "bench.csv")),
        ]
        paths, hint = workspace_sources.describe_drop_urls(urls)
        mime = QMimeData()
        mime.setUrls([urls[2]])
        enter = QDragEnterEvent(QPoint(5, 5), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
        w.dragEnterEvent(enter)
        assert enter.isAccepted() and "绑定 DBC" in ui.source_bar.lbl_status.text()
        w.dragLeaveEvent(QDragLeaveEvent())
        assert not ui.source_bar._drop_hint
        assert len(paths) == 4
        assert ".fbc" in hint and "DBC" in hint

        # Dialog Show retranslation must preserve actual counts, not the initial "0" labels.
        ui.manager.hide()
        w.set_language_mode("en", persist=False)
        ui.open_manager()
        i18n.translate_widget_tree(ui.manager)
        assert ui.done.text() == "Done"
        assert w.lbl_blf_side_badge.text() == "1"
        assert w.lbl_dbc_side_badge.text() == "2 DBC"
        assert ui.facet_bar.cmb_source.currentText() == "Source: All"
        assert w.btn_dbc_collapse.text() == "Signal library"
    finally:
        w.close()
        QApplication.processEvents()


@pytest.fixture
def enum_dbc(tmp_path):
    # demo.dbc has no VAL_ table. Supply actual enum metadata to the parser.
    path = tmp_path / "enum.dbc"
    path.write_text((FIXTURES / "demo.dbc").read_text() + '\nVAL_ 291 SpdValid 0 "No" 1 "Yes" ;\n')
    return path


def test_unified_signal_library_all_sources_facets_and_add_to_target_lane(isolated_env, enum_dbc) -> None:
    cfg_dir, tmp_path = isolated_env
    # Seed a reusable variable in VariableStore before creating signals
    vstore = VariableStore(cfg_dir / VARIABLES_FILENAME)
    saved_var = vstore.upsert(
        var_id="saved_boost",
        name="SavedBoost",
        expr="Spd1 * 2",
        unit="km/h",
        dbc_fingerprint="demo_fp",
        slot_bindings={"Spd1": DbcBindingRecord(slot="Spd1", signal_key="ch1/VehSpd/Spd", source_name="Spd", unit="km/h")},
    )
    vstore.save()

    csv_path = tmp_path / "bench_table.csv"
    csv_path.write_text("Time(s),BenchVolt [V],BenchCurr [A]\n0.0,350.0,15.0\n0.5,352.0,16.5\n1.0,355.0,18.0\n", encoding="utf-8")

    w = main.build_main_window()
    w.quiet_dialogs = True
    w.preview_cache_dir = str(tmp_path / "cache")
    w.show()
    QApplication.processEvents()

    try:
        ui = w.workspace_prototype
        w.add_blf_paths([str(FIXTURES / "multi_channel.blf")])
        w.bind_dbc_to_channel(1, str(enum_dbc))
        w.bind_dbc_to_channel(2, str(enum_dbc))
        w.start_parse_signals()
        _wait(lambda: not w._is_blf_scanning() and not w._is_dbc_parsing() and w.signal_model.rowCount() >= 2)

        assert w._handle_external_files_drop([str(csv_path)]) is True  # noqa: SLF001
        QApplication.processEvents()

        # Register an active computed signal
        calc_spec = computed_expr.ComputedSignalSpec(
            name="SpdDiff",
            unit="km/h",
            expr="a - b",
            vars={"a": "ch1/VehSpd/Spd", "b": "ch2/VehSpd/Spd"},
        )
        w.preview_workspace.register_computed_signal(calc_spec)
        w._populate_signal_tree()  # noqa: SLF001
        QApplication.processEvents()

        # Verify CAN, External, and Computed (active + saved VariableStore) all live in Unified Signal Library
        all_keys = set(w._sig_item_by_key.keys())  # noqa: SLF001
        assert "ch1/VehSpd/Spd" in all_keys
        assert "ch2/VehSpd/Spd" in all_keys
        ext_volt_key = next(k for k in all_keys if k.startswith("ext/") and "BenchVolt" in k)
        assert calc_spec.key in all_keys
        assert saved_var.key in all_keys

        # Verify SignalTreeView drag key extraction preserves KEY_ROLE for ext/ and calc/ leaves!
        for special_key in (ext_volt_key, calc_spec.key, saved_var.key):
            src_item = w._find_signal_item(special_key)  # noqa: SLF001
            assert src_item is not None
            proxy_idx = w.signal_proxy.mapFromSource(w.signal_model.indexFromItem(src_item))
            assert proxy_idx.isValid()
            drag_keys: list[str] = []
            w.signal_view._collect_signal_keys_from_index(proxy_idx, drag_keys, set())  # noqa: SLF001
            assert drag_keys == [special_key]

        # Faceted filtering: filter by source=External and unit=V
        facet = ui.facet_bar
        ext_idx = facet.cmb_source.findData("kind:external")
        assert ext_idx >= 0
        facet.cmb_source.setCurrentIndex(ext_idx)
        QApplication.processEvents()
        assert w.signal_proxy.rowCount() == 1

        v_idx = facet.cmb_unit.findData("V")
        assert v_idx >= 0
        facet.cmb_unit.setCurrentIndex(v_idx)
        QApplication.processEvents()
        ext_parent = w.signal_proxy.index(0, 0)
        file_idx = w.signal_proxy.index(0, 0, ext_parent)
        assert w.signal_proxy.rowCount(file_idx) == 1  # Only BenchVolt [V], BenchCurr [A] filtered out!

        # Reset facets + wildcard search *Boost
        facet.reset_facets()
        w.preview_search_edit.setText("*Boost")
        w._apply_search_filter()  # noqa: SLF001
        QApplication.processEvents()
        assert w.signal_proxy.rowCount() == 1
        w.preview_search_edit.clear()
        w._apply_search_filter()  # noqa: SLF001

        # Keep 2 homonymous Spd + 1 enum SpdValid, start preview, and test Add-to-Target-Lane compatibility
        wanted = ["ch1/VehSpd/Spd", "ch2/VehSpd/Spd", "ch1/VehSpd/SpdValid"]
        w._sync_tree_checks_to_keys(wanted)  # noqa: SLF001
        w._selected_order = list(wanted)  # noqa: SLF001
        w.start_plot_preview()
        _wait(lambda: w.preview_workspace.has_data())

        menu = QMenu()
        workspace_library.populate_add_to_lane_menu(menu, w, [ext_volt_key])
        sub_actions = menu.actions()[0].menu().actions()
        by_text = {a.text(): a for a in sub_actions if not a.isSeparator()}
        # Enum signal SpdValid must be disabled as a co-axis merge target for numeric BenchVolt!
        enum_targets = [a for txt, a in by_text.items() if "SpdValid" in txt]
        assert enum_targets and not enum_targets[0].isEnabled()
        # Compatible numeric Spd target is enabled and merges BenchVolt into co-axis group!
        spd_targets = [a for txt, a in by_text.items() if "Spd (Ch1)" in txt]
        assert spd_targets and spd_targets[0].isEnabled()
        spd_targets[0].trigger()
        QApplication.processEvents()
        groups = w.preview_workspace.canvas.axis_groups()
        assert any("ch1/VehSpd/Spd" in ms and ext_volt_key in ms for ms in groups.values())
    finally:
        w.close()
        QApplication.processEvents()


def test_y_column_drag_paints_complete_units(isolated_env, monkeypatch):
    w = main.build_main_window()
    w.quiet_dialogs = True
    w.resize(1366, 768)
    w.show()
    try:
        values = [16.5, 1.0, 2.5, 3.0, 4.0, 5.0, 6.0, 7.0]
        w.preview_workspace.set_static_data(dict(
            t_min=0.0, t_max=1.0,
            series=[
                dict(channel=1, message="MSG_101", signal=f"Sig{i}", unit=f"u{i}",
                     t=[0.0, 1.0], min=[v, v], max=[v, v], mean=[v, v])
                for i, v in enumerate(values)
            ],
        ))
        w._sync_selected_panel()
        w.preview_splitter.setSizes([310, 1051])
        panel = w.selected_panel
        panel.set_val_col_width(82)
        QApplication.processEvents()
        handle = panel._col_resize_handle
        start = handle.rect().center()
        QTest.mousePress(handle, Qt.LeftButton, pos=start)
        QTest.mouseMove(handle, start - QPoint(110, 0), 20)
        QTest.mouseRelease(handle, Qt.LeftButton, pos=start)
        QApplication.processEvents()
        assert panel._effective_val_col_width() > 150
        panel.update_cursor_readout(dict(
            single_enabled=False, ab_enabled=False,
            rows=[dict(key=f"ch1/MSG_101/Sig{i}", hover_val=v, decimals=3, unit=f"u{i}")
                  for i, v in enumerate(values)],
        ))

        # The model and tooltip can be complete even if the delegate draws only "…".
        drawn = []
        draw_text = QPainter.drawText

        def record_text(painter, *args):
            drawn.append(args[-1])
            return draw_text(painter, *args)

        with monkeypatch.context() as patch:
            patch.setattr(QPainter, "drawText", record_text)
            assert not panel.list.grab().isNull()
        for i, value in enumerate(values):
            assert f"{value:.3f}" in drawn
            assert f" u{i}" in drawn
    finally:
        w.close()


def test_snapshot_sorting_coaxis_hierarchy_and_status_placeholders(isolated_env) -> None:
    _cfg_dir, tmp_path = isolated_env
    w = main.build_main_window()
    w.quiet_dialogs = True
    w.preview_cache_dir = str(tmp_path / "cache")
    w.resize(1366, 768)
    w.show()
    QApplication.processEvents()

    try:
        ws = w.preview_workspace
        k_v1, k_v2, k_zero, k_hide, k_curr = (
            "ch1/M/VoltA",
            "ch2/M/VoltA",
            "ch1/M/ZeroSig",
            "ch1/M/HiddenSig",
            "ch1/M/PackCurr",
        )
        ts = [0.0, 1.0, 2.0]
        ws.set_static_data({
            "t_min": 0.0,
            "t_max": 2.0,
            "t_min_str": "",
            "t_max_str": "",
            "series": [
                {"channel": 1, "message": "M", "signal": "VoltA", "unit": "V", "t": ts, "min": [380.0] * 3, "max": [380.0] * 3, "mean": [380.0] * 3},
                {"channel": 2, "message": "M", "signal": "VoltA", "unit": "V", "t": ts, "min": [12.0] * 3, "max": [12.0] * 3, "mean": [12.0] * 3},
                {"channel": 1, "message": "M", "signal": "ZeroSig", "unit": "A", "t": ts, "min": [0.0] * 3, "max": [0.0] * 3, "mean": [0.0] * 3},
                {"channel": 1, "message": "M", "signal": "HiddenSig", "unit": "V", "t": ts, "min": [999.0] * 3, "max": [999.0] * 3, "mean": [999.0] * 3},
                {"channel": 1, "message": "M", "signal": "PackCurr", "unit": "A", "t": ts, "min": [120.0] * 3, "max": [120.0] * 3, "mean": [120.0] * 3},
            ],
        })
        ws.create_axis_group("电压组", [k_v1, k_v2])
        ws.set_signal_visible(k_hide, False)
        w._sync_selected_panel()  # noqa: SLF001
        QApplication.processEvents()

        panel = w.selected_panel
        canonical_before = list(ws.canvas.keys())

        # Feed live cursor readout with explicit zero value (0.0) and A/B values
        payload1 = {
            "single_enabled": True,
            "cursor_c": 1.0,
            "ab_enabled": True,
            "cursor_a": 0.5,
            "cursor_b": 1.5,
            "dt": 1.0,
            "rows": [
                {"key": k_v1, "val_c": 12.0, "val_a": 10.0, "val_b": 15.0, "delta": 5.0, "decimals": 2, "unit": "V"},
                {"key": k_v2, "val_c": 380.0, "val_a": 370.0, "val_b": 390.0, "delta": 20.0, "decimals": 2, "unit": "V"},
                {"key": k_zero, "val_c": 0.0, "val_a": 0.0, "val_b": 0.0, "delta": 0.0, "decimals": 2, "unit": "A"},
                {"key": k_curr, "val_c": 120.0, "val_a": 100.0, "val_b": 80.0, "delta": -20.0, "decimals": 2, "unit": "A"},
            ],
        }
        panel.update_cursor_readout(payload1)

        # 1) Zero value renders as numeric "0.00", while hidden/missing/calc_error have distinct placeholders!
        assert panel._items_by_key[k_zero].data(_SEL_VAL_ROLE) == "0.00"  # noqa: SLF001
        assert status_placeholder(visible=True, pending=False, loading=False, has_sample=True) is None
        ph_hidden = status_placeholder(visible=False, pending=False, loading=False, has_sample=False)
        ph_nosamp = status_placeholder(visible=True, pending=False, loading=False, has_sample=False)
        ph_miss = status_placeholder(visible=True, pending=False, loading=False, missing_reason="file missing", has_sample=False)
        ph_err = status_placeholder(visible=True, pending=False, loading=False, calc_error="div by zero", has_sample=False)
        assert len({ph_hidden[0], ph_nosamp[0], ph_miss[0], ph_err[0], "0.00"}) == 5

        # 2) Static Name sort: preserves co-axis parent-child hierarchy & collapsed state, locks drag, keeps canvas lanes untouched
        hdr_item = next(
            panel.list.item(i)
            for i in range(panel.list.count())
            if panel.list.is_group_header(panel.list.item(i))
        )
        panel.list.toggle_group(hdr_item)
        assert "电压组" in panel.collapsed_groups()

        QTest.mouseClick(panel._lbl_name_col, Qt.MouseButton.LeftButton)  # noqa: SLF001
        QApplication.processEvents()
        assert panel.sort_state().column == "name" and panel.sort_state().ascending is True
        assert panel.sort_banner.isVisible()
        assert bool(panel.list.property("dragLocked")) is True
        assert list(ws.canvas.keys()) == canonical_before
        assert "电压组" in panel.collapsed_groups()
        hdr_sorted = next(
            panel.list.item(i)
            for i in range(panel.list.count())
            if panel.list.is_group_header(panel.list.item(i))
        )
        panel.list.toggle_group(hdr_sorted)

        # 3) Numeric Y snapshot sort (desc): sorts by frozen snapshot; subsequent live cursor updates MUST NOT jump rows!
        QTest.mouseClick(panel._lbl_val_col, Qt.MouseButton.LeftButton)  # noqa: SLF001
        QApplication.processEvents()
        assert panel.sort_state().column == "y" and panel.sort_state().ascending is False
        order_snap1 = _visual_rows(panel)
        assert order_snap1 == [
            ("header", "电压组", ""),
            ("signal", k_v2, "电压组"),
            ("signal", k_v1, "电压组"),
            ("signal", k_curr, ""),
            ("signal", k_zero, ""),
            ("signal", k_hide, ""),
        ]

        # Move cursor: ZeroSig jumps to 999.5 and VoltA drops to 1.0 -> text updates in-place, rows DO NOT JUMP!
        payload2 = dict(payload1, rows=[
            {"key": k_v1, "val_c": 2.0, "val_a": 10.0, "val_b": 15.0, "delta": 5.0, "decimals": 2, "unit": "V"},
            {"key": k_v2, "val_c": 1.0, "val_a": 370.0, "val_b": 390.0, "delta": 20.0, "decimals": 2, "unit": "V"},
            {"key": k_zero, "val_c": 999.5, "val_a": 0.0, "val_b": 0.0, "delta": 0.0, "decimals": 2, "unit": "A"},
            {"key": k_curr, "val_c": 50.0, "val_a": 100.0, "val_b": 80.0, "delta": -20.0, "decimals": 2, "unit": "A"},
        ])
        panel.update_cursor_readout(payload2)
        assert panel._items_by_key[k_zero].data(_SEL_VAL_ROLE) == "999.50"  # noqa: SLF001
        assert _visual_rows(panel) == order_snap1  # Zero jumping!

        # Re-execute snapshot sort -> fresh snapshot places ZeroSig (999.5) at the very top!
        panel.sort_banner.btn_refresh.click()
        QApplication.processEvents()
        order_snap2 = _visual_rows(panel)
        assert order_snap2[0] == ("signal", k_zero, "")
        assert order_snap2[-1] == ("signal", k_hide, "")

        # Sort by ΔY ascending -> PackCurr (-20.0) first, HiddenSig still at bottom
        panel.sort_by_column("dy", ascending=True)
        assert _visual_rows(panel)[0] == ("signal", k_curr, "")
        assert _visual_rows(panel)[-1] == ("signal", k_hide, "")

        # Restore default order -> matches exact canonical lane & group order and unlocks drag!
        panel.sort_banner.btn_restore.click()
        QApplication.processEvents()
        assert panel.sort_state().is_default
        assert not panel.sort_banner.isVisible()
        assert bool(panel.list.property("dragLocked")) is False
        assert [r[1] for r in _visual_rows(panel) if r[0] == "signal"] == canonical_before
    finally:
        w.close()
        QApplication.processEvents()


def test_cross_lane_drag_group_move_incompatibility_and_cancel(isolated_env, enum_dbc) -> None:
    _cfg_dir, tmp_path = isolated_env
    w = main.build_main_window()
    w.quiet_dialogs = True
    w.preview_cache_dir = str(tmp_path / "cache")
    w.resize(1366, 768)
    w.show()
    QApplication.processEvents()

    try:
        ui = w.workspace_prototype
        ws = w.preview_workspace
        w.add_blf_paths([str(FIXTURES / "multi_channel.blf")])
        w.bind_dbc_to_channel(1, str(enum_dbc))
        w.bind_dbc_to_channel(2, str(enum_dbc))
        w.start_parse_signals()
        _wait(lambda: not w._is_blf_scanning() and not w._is_dbc_parsing() and w.signal_model.rowCount() >= 2)

        k_spd1 = "ch1/VehSpd/Spd"
        k_spd2 = "ch2/VehSpd/Spd"
        k_temp = "ch1/BattTemp/Temp1"
        k_enum = "ch1/VehSpd/SpdValid"
        keys = [k_spd1, k_spd2, k_temp, k_enum]
        w._sync_tree_checks_to_keys(keys)  # noqa: SLF001
        w._selected_order = list(keys)  # noqa: SLF001
        w.start_plot_preview()
        _wait(lambda: ws.canvas.session is not None and w.plot_worker is None)

        ws.create_axis_group("车速组", [k_spd1, k_spd2])
        ws.canvas.set_reference_lines([ReferenceLine(id="r1", target_key=k_temp, value=25.0, label="T_ref")])
        ws.canvas._lane_heights._weights["共轴·车速组"] = 0.55  # noqa: SLF001
        ws.canvas._lane_heights._weights[k_temp] = 0.25  # noqa: SLF001
        w._sync_selected_panel()  # noqa: SLF001
        QApplication.processEvents()
        panel = w.selected_panel
        lst = panel.list

        # 1) Drag entire co-axis group header "车速组" below standalone "Temp1"
        r_temp = lst.visualItemRect(panel._items_by_key[k_temp])  # noqa: SLF001
        grp_payload = DragPayload(kind="group", keys=[k_spd1, k_spd2], group_name="车速组")
        dec_move_grp = lst.evaluate_drop_at(QPoint(r_temp.center().x(), r_temp.bottom() - 2), grp_payload)
        assert dec_move_grp.allowed and dec_move_grp.action == "move_group"
        ui.apply_lane_drop(dec_move_grp, grp_payload)  # noqa: SLF001
        QApplication.processEvents()
        assert list(ws.canvas.keys()) == [k_temp, k_spd1, k_spd2, k_enum]
        assert ws.canvas.axis_groups()["车速组"] == [k_spd1, k_spd2]
        assert ws.canvas._lane_heights.to_dict()["共轴·车速组"] == pytest.approx(0.55)  # noqa: SLF001

        # 2) Intra-group reorder: move k_spd2 before k_spd1 inside "车速组" without changing axis/unit
        r_spd1 = lst.visualItemRect(panel._items_by_key[k_spd1])  # noqa: SLF001
        sig_payload = DragPayload(kind="signals", keys=[k_spd2])
        dec_intra = lst.evaluate_drop_at(QPoint(r_spd1.center().x(), r_spd1.top() + 2), sig_payload)
        assert dec_intra.allowed and dec_intra.action == "reorder_in_group"
        ui.apply_lane_drop(dec_intra, sig_payload)  # noqa: SLF001
        QApplication.processEvents()
        assert ws.canvas.axis_groups()["车速组"] == [k_spd2, k_spd1]
        assert list(ws.canvas.keys()) == [k_temp, k_spd2, k_spd1, k_enum]

        # 3) Incompatible target: dragging discrete enum signal SpdValid onto center of numeric Temp1 is rejected with reason!
        r_temp = lst.visualItemRect(panel._items_by_key[k_temp])  # noqa: SLF001
        enum_payload = DragPayload(kind="signals", keys=[k_enum])
        dec_bad = lst.evaluate_drop_at(r_temp.center(), enum_payload)
        assert not dec_bad.allowed
        assert "枚举" in dec_bad.reason

        # Simulate real Qt dragEnter -> preview shown -> drop rejected -> dragLeave (cancel) -> overlay cleared & state untouched!
        mime = QMimeData()
        mime.setData(WORKBENCH_DRAG_MIME, enum_payload.encode())
        enter_ev = QDragEnterEvent(r_temp.center(), Qt.DropAction.MoveAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        lst.dragEnterEvent(enter_ev)
        assert lst._drop_overlay.isVisible()  # noqa: SLF001
        drop_ev = QDropEvent(r_temp.center(), Qt.DropAction.MoveAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        lst.dropEvent(drop_ev)
        assert not drop_ev.isAccepted()
        lst.dragLeaveEvent(QDragLeaveEvent())
        assert not lst._drop_overlay.isVisible()  # noqa: SLF001
        assert list(ws.canvas.keys()) == [k_temp, k_spd2, k_spd1, k_enum]

        # 4) Cross-lane merge & detach: merge Temp1 into "车速组", then detach Temp1 above "车速组" as independent lane
        hdr_item = next(lst.item(i) for i in range(lst.count()) if lst.is_group_header(lst.item(i)))
        r_hdr = lst.visualItemRect(hdr_item)
        temp_payload = DragPayload(kind="signals", keys=[k_temp])
        dec_merge = lst.evaluate_drop_at(r_hdr.center(), temp_payload)
        assert dec_merge.allowed and dec_merge.action == "merge_group"
        mime.setData(WORKBENCH_DRAG_MIME, temp_payload.encode())
        drop = QDropEvent(r_hdr.center(), Qt.MoveAction, mime, Qt.LeftButton, Qt.NoModifier)
        lst.dropEvent(drop)
        assert drop.isAccepted()
        QApplication.processEvents()
        assert k_temp in ws.canvas.axis_groups()["车速组"]
        assert ws.canvas.reference_lines()[0].target_key == k_temp

        hdr_item2 = next(lst.item(i) for i in range(lst.count()) if lst.is_group_header(lst.item(i)))
        r_hdr2 = lst.visualItemRect(hdr_item2)
        dec_detach = lst.evaluate_drop_at(QPoint(r_hdr2.center().x(), r_hdr2.top() + 1), temp_payload)
        assert dec_detach.allowed and dec_detach.action == "insert_lane"
        ui.apply_lane_drop(dec_detach, temp_payload)  # noqa: SLF001
        QApplication.processEvents()
        assert k_temp not in ws.canvas.axis_groups()["车速组"]
        assert list(ws.canvas.keys())[0] == k_temp
    finally:
        w.close()
        QApplication.processEvents()


def test_multiview_isolation_fbc_project_reopen_and_popout_zero_redecode(isolated_env, monkeypatch) -> None:
    _cfg_dir, tmp_path = isolated_env

    open_session_calls = 0
    orig_open_session = core.open_plot_session

    def _counting_open_session(*args, **kwargs):
        nonlocal open_session_calls
        open_session_calls += 1
        return orig_open_session(*args, **kwargs)

    monkeypatch.setattr(core, "open_plot_session", _counting_open_session)

    w = main.build_main_window()
    w.quiet_dialogs = True
    w.preview_cache_dir = str(tmp_path / "cache_a")
    w.resize(1366, 768)
    w.show()
    QApplication.processEvents()

    fbc_file = tmp_path / "phase2_roundtrip.fbc"
    k_spd1 = "ch1/VehSpd/Spd"
    k_spd2 = "ch2/VehSpd/Spd"
    k_temp = "ch1/BattTemp/Temp1"
    k_temp2 = "ch1/BattTemp/Temp2"

    try:
        ws = w.preview_workspace
        w.add_blf_paths([str(FIXTURES / "multi_channel.blf")])
        w.bind_dbc_to_channel(1, str(FIXTURES / "demo.dbc"))
        w.bind_dbc_to_channel(2, str(FIXTURES / "demo.dbc"))
        w.start_parse_signals()
        _wait(lambda: not w._is_blf_scanning() and not w._is_dbc_parsing() and w.signal_model.rowCount() >= 2)

        # Total available signals in 2 channels > 4; select ONLY 3 specific signals in View 1!
        total_catalog = len(w._sig_item_by_key)  # noqa: SLF001
        assert total_catalog > 4
        sel_v1 = [k_temp, k_spd1, k_spd2]
        w._sync_tree_checks_to_keys(sel_v1)  # noqa: SLF001
        w._selected_order = list(sel_v1)  # noqa: SLF001
        w.start_plot_preview()
        _wait(lambda: ws.canvas.session is not None and w.plot_worker is None)
        assert open_session_calls == 1

        ws.create_axis_group("双通道车速", [k_spd1, k_spd2])
        ws.canvas._lane_heights._weights[k_temp] = 0.35  # noqa: SLF001
        ws.canvas._lane_heights._weights["共轴·双通道车速"] = 0.65  # noqa: SLF001
        ws.canvas.set_reference_lines([ReferenceLine(id="ref_t", target_key=k_temp, value=30.0, label="Limit")])
        f0, f1 = ws.canvas._full  # noqa: SLF001
        custom_t0 = f0 + (f1 - f0) * 0.15
        custom_t1 = f0 + (f1 - f0) * 0.75
        ws.canvas.set_view_window(custom_t0, custom_t1, coarse=False)
        w.selected_panel.sort_by_column("name", ascending=True)
        QApplication.processEvents()

        # 1) Popout floating signal panel + detailed readouts dock + floating readouts -> ZERO extra open_plot_session!
        calls_before_popout = open_session_calls
        w.workspace_prototype.detail.click()
        QApplication.processEvents()
        assert ws.live_readouts.is_expanded()
        ws.live_readouts.btn_popout.click()
        QApplication.processEvents()
        assert ws.readout_popover.isVisible()
        if ws.screen().availableGeometry().width() >= 940:
            assert ws.live_readouts.table.horizontalScrollBar().maximum() == 0
        w.selected_panel.btn_popout.click()
        QApplication.processEvents()
        assert ws.legend_popover.isVisible()
        ws.legend_popover.close()
        ws.readout_popover.close()
        QApplication.processEvents()
        assert open_session_calls == calls_before_popout

        # 2) Remove + re-add reuses active session cache with ZERO new open_plot_session!
        w._on_selected_remove_requested([k_temp])  # noqa: SLF001
        QApplication.processEvents()
        assert k_temp not in ws.canvas.keys()
        w.ensure_signal_added_by_key(k_temp)
        w._selected_order = [k_temp, k_spd1, k_spd2]  # noqa: SLF001
        ws.reorder_keys(w._selected_order)  # noqa: SLF001
        w._sync_selected_panel()  # noqa: SLF001
        QApplication.processEvents()
        assert open_session_calls == calls_before_popout

        # 3) Multi-view isolation: add View 2 with [k_temp2], default sort, no co-axis
        w.selected_panel.edit_filter.setText("Spd")
        w.create_view_tab()
        assert not w.selected_panel.filter_text()
        QApplication.processEvents()
        assert w.selected_panel.sort_state().is_default
        w._sync_tree_checks_to_keys([k_temp2])  # noqa: SLF001
        w._selected_order = [k_temp2]  # noqa: SLF001
        w._sync_preview_after_batch_check(changed_keys=[k_temp2], checked=True)  # noqa: SLF001
        w._sync_selected_panel()  # noqa: SLF001
        QApplication.processEvents()
        assert list(ws.canvas.keys()) == [k_temp2]
        assert ws.canvas.axis_groups() == {}

        # Switch back to View 1 -> View 1's 3 signals, co-axis group, lane heights, and name sort all intact!
        w.switch_view_tab(0)
        QApplication.processEvents()
        assert list(ws.canvas.keys()) == [k_temp, k_spd1, k_spd2]
        assert ws.canvas.axis_groups() == {"双通道车速": [k_spd1, k_spd2]}
        assert w.selected_panel.sort_state().column == "name"
        assert w.selected_panel.filter_text() == "Spd"
        w.selected_panel.edit_filter.clear()
        assert ws.canvas._lane_heights.to_dict()["共轴·双通道车速"] == pytest.approx(0.65)  # noqa: SLF001

        # One physical tree serves two pages. Editing export must leave the active view intact.
        w.switch_workspace("convert", animate=False, persist=False)
        w.uncheck_all_items()
        w._find_signal_item(k_temp2).setCheckState(Qt.Checked)
        w.switch_workspace("preview", animate=False, persist=False)
        assert w._checked_keys_cache == set(sel_v1)
        assert list(ws.canvas.keys()) == sel_v1
        w.switch_workspace("convert", animate=False, persist=False)
        assert w._checked_keys_cache == {k_temp2}
        w.switch_workspace("preview", animate=False, persist=False)

        # Save .fbc project!
        saved = w.save_fbc_project(str(fbc_file))
        assert saved is not None and saved.is_file()
    finally:
        w.close()
        QApplication.processEvents()

    # 4) Reopen .fbc in a brand-new MainWindow, press F5 (start_parse_signals), and start preview:
    #    Must restore ONLY the 3 View-1 signals (NOT all catalog signals!), exact order, co-axis, lane heights, and viewport!
    w2 = main.build_main_window()
    w2.quiet_dialogs = True
    w2.preview_cache_dir = str(tmp_path / "cache_b")
    w2.resize(1366, 768)
    w2.show()
    QApplication.processEvents()
    try:
        loaded = w2.open_fbc_project(str(fbc_file))
        assert loaded is not None and not loaded["missing"]
        w2.start_parse_signals()
        _wait(lambda: not w2._is_blf_scanning() and not w2._is_dbc_parsing() and w2.signal_model.rowCount() >= 2)
        QApplication.processEvents()

        assert w2._selected_order == [k_temp, k_spd1, k_spd2]  # noqa: SLF001
        w2.start_plot_preview()
        ws2 = w2.preview_workspace
        _wait(lambda: ws2.canvas.session is not None and w2.plot_worker is None)
        assert list(ws2.canvas.keys()) == [k_temp, k_spd1, k_spd2]
        assert ws2.canvas.axis_groups() == {"双通道车速": [k_spd1, k_spd2]}
        assert ws2.canvas._lane_heights.to_dict()["共轴·双通道车速"] == pytest.approx(0.65)  # noqa: SLF001
        assert len(ws2.canvas.reference_lines()) == 1
        v0, v1 = ws2.current_view_window()
        assert v0 == pytest.approx(custom_t0, abs=0.05)
        assert v1 == pytest.approx(custom_t1, abs=0.05)

        # Switch to View 2 in reopened project -> [k_temp2] isolated!
        w2.switch_view_tab(1)
        QApplication.processEvents()
        assert list(ws2.canvas.keys()) == [k_temp2]
        assert ws2.canvas.axis_groups() == {}
    finally:
        w2.close()
        QApplication.processEvents()


def test_mdf_channel_facets_and_saved_formula_readd(isolated_env):
    from test_computed_prefetch_and_mdf4 import _build_synthetic_mf4
    from gui.formula_dialog_v2 import _compute_dbc_fingerprint
    from gui.plot_live_readouts import LiveReadoutModel

    cfg_dir, tmp_path = isolated_env
    data = tmp_path / "motor.mf4"
    _build_synthetic_mf4(data)
    w = main.build_main_window()
    w.quiet_dialogs = True
    w.preview_cache_dir = str(tmp_path / "cache")
    w.show()
    try:
        w.add_blf_paths([str(data)])
        w.start_parse_signals()
        _wait(lambda: not w._is_blf_scanning() and not w._is_dbc_parsing() and w.signal_model.rowCount())
        key = "ch100/Inverter_10ms/DcBusVoltage"
        assert w._find_signal_item(key) is not None
        assert not workspace_sources.diagnose_sources(w).unbound_channels
        combo = w.workspace_prototype.facet_bar.cmb_source
        assert combo.findData("kind:mdf") >= 0 and combo.findData("ch:100") == -1
        combo.setCurrentIndex(combo.findData("kind:mdf"))
        w.signal_proxy.set_hide_zero_frame(True)
        assert w.signal_proxy.mapFromSource(w._find_signal_item(key).index()).isValid()
        w.signal_proxy.set_hide_zero_frame(False)
        w.workspace_prototype.facet_bar.reset_facets()

        catalog = workspace_library.catalog_signals(w.signal_model, w._signal_item_key)
        store = VariableStore(cfg_dir / "computed_variables.json")
        var = store.upsert(
            var_id="motor_voltage", name="DcBusVoltage", unit="V", expr="A * 2",
            dbc_fingerprint=_compute_dbc_fingerprint(catalog),
            slot_bindings={"A": DbcBindingRecord(slot="A", signal_key=key, source_name="DcBusVoltage", unit="V")},
        )
        store.save()
        w._populate_signal_tree()
        w.uncheck_all_items()
        assert w.ensure_signal_added_by_key(key)
        assert w.ensure_signal_added_by_key(var.key)
        ws = w.preview_workspace
        assert ws.computed_spec(var.key).vars == {"A": key}
        w.start_plot_preview()
        _wait(lambda: ws.has_data() and var.key in ws.canvas.keys())
        session = ws.canvas.session
        ws.set_signal_visible(key, False)
        assert w._checked_keys_cache == {key, var.key}
        assert key not in ws.visible_keys() and var.key in ws.visible_keys()
        model = LiveReadoutModel()
        model.update_rows([dict(key=k, name="DcBusVoltage", visible=k != key, hover_val=0) for k in [key, var.key]])
        assert model.index(0, 1).data() != model.index(1, 1).data()
        assert model.index(0, 3).data() == "—" and model.index(1, 3).data() != "—"
        w._on_selected_clear_all()
        assert not w.selected_panel.keys() and not ws.canvas.keys()
        assert w.ensure_signal_added_by_key(var.key)
        assert list(ws.canvas.keys()) == [var.key]
        assert ws.canvas.session is session
    finally:
        w.close()
        QApplication.processEvents()


def test_sort_stable_ties_nonfinite_and_mixed_units():
    from gui.workspace_signal_sort import SortState, compute_display_hierarchy
    order = ["a", "b", "c", "d", "e", "f"]
    groups = {"a": "pair", "d": "pair"}
    snapshot = dict(a=float("inf"), b=0, c=-1, d=0, e=float("nan"))
    for asc, expected in ((True, ["c", "d", "a", "b", "e", "f"]), (False, ["d", "a", "b", "c", "e", "f"])):
        units = compute_display_hierarchy(order, groups, {}, {}, SortState("dy", asc, snapshot))
        assert [k for _, members in units for k in members] == expected
    units = compute_display_hierarchy(order, groups, {}, dict(b="V", a="v", d="A"), SortState("unit"))
    assert units[:2] == [("pair", ["d", "a"]), ("", ["b"])]
    assert order == list("abcdef")


def test_project_missing_log_and_dbc_remain_diagnosable(isolated_env):
    from gui import project_session

    _, tmp_path = isolated_env
    broken = tmp_path / "missing.fbc"
    payload = project_session.build_fbc_project(
        project_path=broken, blf_paths=[str(tmp_path / "lost.blf")],
        dbc_by_channel={2: str(tmp_path / "lost.dbc")},
        external_sources=[], computed_signals=[], variables=[], reference_lines=[], view_state={},
    )
    project_session.save_fbc_project(broken, payload)
    w = main.build_main_window()
    w.quiet_dialogs = True
    try:
        loaded = w.open_fbc_project(str(broken))
        assert loaded and loaded["missing"]
        diag = workspace_sources.diagnose_sources(w)
        assert diag.has_error
        assert "日志缺失" in diag.tooltip() and "Ch2 DBC 文件缺失" in diag.tooltip()
        assert "缺失" in w.workspace_prototype.summary.text()
        w.clear_files()
        w.apply_dbc_map({2: str(FIXTURES / "demo.dbc")})
        assert not workspace_sources.diagnose_sources(w).has_error
        w._on_dbc_parse_failed("invalid database")
        assert "invalid database" in workspace_sources.diagnose_sources(w).tooltip()
    finally:
        w.close()
        QApplication.processEvents()


def test_same_channel_different_message_identity_and_filter(isolated_env):
    _, tmp_path = isolated_env
    dbc = tmp_path / "same_name.dbc"
    dbc.write_text((FIXTURES / "demo.dbc").read_text().replace("SG_ Temp1 ", "SG_ Spd "), encoding="utf-8")
    a, b = "ch1/VehSpd/Spd", "ch1/BattTemp/Spd"
    w = main.build_main_window()
    w.quiet_dialogs = True
    w.preview_cache_dir = str(tmp_path / "cache")
    try:
        w.add_blf_paths([str(FIXTURES / "multi_channel.blf")])
        w.bind_dbc_to_channel(1, str(dbc))
        w.start_parse_signals()
        _wait(lambda: not w._is_blf_scanning() and not w._is_dbc_parsing() and b in w._sig_item_by_key)
        w.uncheck_all_items()
        for key in (a, b):
            assert w.ensure_signal_added_by_key(key)
        w.start_plot_preview()
        ws = w.preview_workspace
        _wait(lambda: ws.has_data() and len(ws.canvas.keys()) == 2)
        panel = w.selected_panel
        assert "VehSpd" in panel.signal_label(a) and "BattTemp" in panel.signal_label(b)
        panel.edit_filter.setText("BattTemp")
        assert _visual_rows(panel) == [("signal", b, "")]
        assert w._checked_keys_cache == {a, b} == set(ws.canvas.keys())
        w._on_selected_remove_requested([b])
        assert w._checked_keys_cache == {a} == set(ws.canvas.keys())
        panel.clear_filter()
        assert panel.keys() == [a]
        _wait(lambda: w.plot_worker is None)
        assert w._checked_keys_cache == {a} == set(ws.canvas.keys())
    finally:
        w.close()
        QApplication.processEvents()


@pytest.mark.parametrize("action", ["clear", "remove", "resize"])
def test_streaming_edits_survive_next_chunk_and_final_session(isolated_env, action):
    _, tmp_path = isolated_env
    w = main.build_main_window()
    w.quiet_dialogs = True
    w.preview_cache_dir = str(tmp_path / "cache")
    try:
        w.add_blf_paths([str(FIXTURES / "multi_channel.blf")])
        w.bind_dbc_to_channel(1, str(FIXTURES / "demo.dbc"))
        w.start_parse_signals()
        _wait(lambda: w.scan_worker is None and w.dbc_worker is None and w.signal_model.rowCount())
        keys = ["ch1/VehSpd/Spd", "ch1/BattTemp/Temp1"]
        w.uncheck_all_items()
        for key in keys:
            assert w.ensure_signal_added_by_key(key)
        w.start_plot_preview()
        ws = w.preview_workspace
        # Deliver two worker snapshots synchronously to exercise the time before
        # the real session's completion signal reaches the Qt event loop.
        payload = {"stage": "preview_chunk", "partial_preview": {
            "t_min": 0, "t_max": 1,
            "series": [dict(key=k, channel=1, message=k.split("/")[1], signal=k.split("/")[-1],
                            t=[0, 1], min=[1, 2], max=[1, 2], mean=[1, 2]) for k in keys],
        }}
        w._on_plot_progress(payload)
        assert list(ws.canvas.keys()) == keys
        if action == "clear":
            w._on_selected_clear_all()
            wanted = []
        elif action == "remove":
            w._on_selected_remove_requested([keys[1]])
            wanted = keys[:1]
        else:
            ws.canvas._lane_heights.apply_drag(keys, [100, 100], 0, 45)
            wanted = keys
        assert list(ws.canvas.keys()) == wanted
        w._on_plot_progress(payload)
        assert list(ws.canvas.keys()) == wanted
        _wait(lambda: w.plot_worker is None)
        assert ws.canvas.session is not None
        assert list(ws.canvas.keys()) == wanted == w.selected_panel.keys()
        assert w._checked_keys_cache == set(wanted)
        if action == "resize":
            assert ws.canvas._lane_heights.heights_for(keys, 200) == pytest.approx([145, 100])
    finally:
        w.close()
        QApplication.processEvents()
