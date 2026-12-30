"""Phase 4 · use the real fixture through the GUI and inspect the resulting CSV."""
from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from gui import batch_export
from tests.test_export_formula import SPD, _csv_tables, _wait, _wait_convert, _window
from tests.test_export_formula import app as app  # noqa: F401


def test_copy_hidden_and_ranges_then_edit_both_pages(app, tmp_path):
    with _window(app) as win:
        win.switch_workspace("preview", animate=False, persist=False)
        ws = win.preview_workspace
        win.uncheck_all_items()
        win._on_signals_dragged_in([SPD], -1)
        extra = "ch1/VehSpd/SpdValid"
        win._on_signals_dragged_in([extra], -1)
        win._on_selected_visibility_toggled(extra, False)
        win.switch_workspace("convert", animate=False, persist=False)
        bar = win.batch_bar
        assert not win.build_selection()
        assert bar.wave.hidden == 1
        bar.copy_btn.click()
        assert bar.keys == {SPD, extra}
        assert win.build_selection() == {"1": {"VehSpd": ["Spd", "SpdValid"]}}
        win.switch_workspace("preview", animate=False, persist=False)
        ws.btn_start_preview.click()
        _wait(app, lambda: win.plot_worker is None and ws.has_data(), 15, "load wave")
        ws.canvas.reset_view()
        ws.canvas.set_cursor_time("a", 3.5)
        ws.canvas.set_cursor_time("b", 1.5)
        win.switch_workspace("convert", animate=False, persist=False)
        assert not win.chk_time_range.isChecked()
        ws.canvas.clear_ab_cursors()
        app.processEvents()
        assert not bar.ab_btn.isEnabled()
        assert bar.ab_btn.toolTip() and not win._fill_time_range_from_ab()
        assert not win.chk_time_range.isChecked()
        ws.canvas.set_cursor_time("a", 3.5)
        ws.canvas.set_cursor_time("b", 1.5)
        app.processEvents()
        assert bar.ab_btn.isEnabled()
        bar.view_btn.click()
        assert win._export_time_range() == pytest.approx((0.0, 4.99))
        bar.ab_btn.click()
        assert win._export_time_range() == (1.5, 3.5)
        win._find_signal_item(extra).setCheckState(Qt.CheckState.Unchecked)
        win.switch_workspace("preview", animate=False, persist=False)
        assert set(win._selected_order) == {SPD, extra}
        ws.canvas.set_cursor_time("a", 2.0)
        win._find_signal_item(SPD).setCheckState(Qt.CheckState.Unchecked)
        win.switch_workspace("convert", animate=False, persist=False)
        assert win._export_time_range() == (1.5, 3.5)
        assert bar.keys == {SPD}
        # The viewport is a point-in-time copy too. Keep this interval after clearing cursors.
        ws.canvas.clear_ab_cursors()
        app.processEvents()
        assert not bar.ab_btn.isEnabled()
        assert not win._fill_time_range_from_ab()
        assert win._export_time_range() == (1.5, 3.5)
        win.chk_split.setChecked(False)
        win.start_convert(out_dir=str(tmp_path / "snapshot"))
        _wait_convert(win, app)
        [(_path, header, rows)] = _csv_tables(tmp_path / "snapshot")
        assert header == ["timestamp", "Spd"]
        assert len(rows) == 201
        assert [float(r["timestamp"]) for r in rows] == pytest.approx([1.5 + i / 100 for i in range(201)])


def test_empty_missing_explicit_all_and_rebound_dbc(app, tmp_path):
    with _window(app) as win:
        bar = win.batch_bar
        bar.clear_btn.click()
        dest = tmp_path / "empty"
        win.start_convert(out_dir=str(dest))
        assert win.convert_worker is None and not dest.exists()
        assert not win.build_selection()
        assert "未选信号" in bar.summary.text()
        win.switch_workspace("preview", animate=False, persist=False)
        assert win.build_selection()
        # A menu/shortcut started from the plot must still honour an explicit clear.
        win._start_export_from_menu()
        assert win.convert_worker is None and not dest.exists()
        win._replace_batch_keys({"ext/file/Spd", "calc/orphan"})
        win.start_convert(out_dir=str(dest))
        assert win.convert_worker is None and not dest.exists()
        bar.all_btn.click()
        assert bar.keys == win._batch_available()
        assert win.build_selection()
        assert "全部信号" in bar.summary.text()
        assert set(win._checked_keys_cache) == bar.keys
        win.start_convert(out_dir=str(tmp_path / "all"))
        _wait_convert(win, app)
        tables = _csv_tables(tmp_path / "all")
        assert any("Spd" in headers for _, headers, _ in tables)
        bar.clear_btn.click()
        win._find_signal_item(SPD).setCheckState(Qt.CheckState.Checked)
        win.switch_workspace("preview", animate=False, persist=False)
        prev = win.dbc_by_channel[1]
        replacement = tmp_path / "different.dbc"
        replacement.write_bytes(Path(prev).read_bytes())
        win.dbc_by_channel[1] = str(replacement)
        win.switch_workspace("convert", animate=False, persist=False)
        assert "DBC" in bar.notice.text()
        win.start_convert(out_dir=str(dest))
        assert win.convert_worker is None and not dest.exists()
        win.dbc_by_channel[1] = prev
        win._replace_batch_keys({SPD, "ch3/VehSpd/Spd"})
        assert "ch3/VehSpd/Spd" in bar.notice.text()
        win.start_convert(out_dir=str(dest))
        assert win.convert_worker is None and not dest.exists()


@pytest.mark.parametrize("points", [(0.2, None), (0.3, 0.3), (0, 0.00001),
                                     (-2, 1), (1, 8), (float("nan"), 2)])
def test_invalid_interval_has_reason(points):
    span, reason = batch_export.time_window((0, 5), points, ready=True, stale=False, scale=1)
    assert span is None and reason


def test_external_and_invalid_formula_have_reasons():
    wave = batch_export.wave_selection([SPD, "ext/file/Spd", "calc/missing"], {SPD}, {SPD}, {})
    assert wave.keys == (SPD,)
    assert wave.hidden == 2
    assert len(wave.rejected) == 2


def test_log_replaced_in_place_blocks_real_launch(app, tmp_path):
    with _window(app) as win:
        copied = tmp_path / "source.blf"
        copied.write_bytes(Path(win.entries[0].path).read_bytes())
        win.entries[0].path = str(copied)
        win._replace_batch_keys({SPD})
        copied.write_bytes(b"replacement")
        dest = tmp_path / "replaced"
        win.start_convert(out_dir=str(dest))
        assert win.convert_worker is None and not dest.exists()
        assert copied.name in win.batch_bar.notice.text()


def test_time_scales_and_reversed_cursors():
    span, reason = batch_export.time_window((100, 5100), (3850, 1350), ready=True, stale=False, scale=1000)
    assert reason == ""
    assert span == (1.25, 3.75)
    for ready, stale in ((False, False), (True, True)):
        span, reason = batch_export.time_window((0, 5), (1, 2), ready=ready, stale=stale, scale=1)
        assert span is None and reason
