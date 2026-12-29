"""Task #2 regression: preview green == import success (Rust single source of truth),
Excel-like custom time formats, trailing `s` cleaning, instant pending refresh.
"""

from __future__ import annotations

import json

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

import fast_blf_core as core
from gui import external_data_panel, external_preview, external_recipes, external_source_preflight
from gui.external_import_dialog import ExternalImportDialog
from tests.test_c1_c3_external_bench import _write_minimal_xlsx
from tests.test_export_formula import _window
from tests.test_export_formula import app as app  # noqa: F401

GREEN = QColor("#E4F3EA")
RED = QColor("#FBE6E5")


def _suffix_rows(n=10):
    rows = [["时间", "转速", "电压"]]
    for i in range(n):
        rows.append([f"2026/11/24 18:52:{33 + i:02d}.0s", 1000 + i, 12.0 + i])
    return rows


def _write_csv(path, rows):
    path.write_text("\n".join(",".join(map(str, r)) for r in rows) + "\n", encoding="utf-8")
    return path


def _rec_from_dialog(dlg, source_id="src"):
    recipe = external_recipes.validate_recipe(dlg.build_recipe())
    return external_data_panel.ExternalSourceRecord(
        source_id=source_id, path=dlg._file_path, recipe=recipe
    )


def _custom_preview_and_import(path, tmp_path):
    dlg = ExternalImportDialog(file_path=path)
    try:
        dlg._apply_custom_format_preset(external_preview.PREVIEW_TIME_FORMAT_PRESETS[0])
        assert dlg.combo_time_fmt.currentData() == external_preview.CUSTOM_FORMAT_OPTION
        assert dlg.edit_custom_fmt.isEnabled()
        assert dlg.edit_custom_fmt.text() == 'yyyy/MM/dd HH:mm:ss.f"s"'
        ev = dlg._evaluate_preview()
        assert ev["ok_time"] == 10 and ev["fail_time"] == 0, ev
        assert dlg.table.item(1, 0).background().color() == GREEN
        rec = _rec_from_dialog(dlg)
        assert rec.recipe["time_config"]["format"].startswith("custom:")
    finally:
        dlg.close()
        dlg.deleteLater()

    sess = core.open_empty_plot_session(str(tmp_path / "custom_cache"))
    try:
        mgr = external_data_panel.ExternalSourceManager()
        mgr.add_or_update(rec, session=sess)
        assert rec.status == "ready", rec.error_message
        assert rec.parsed_rows == 10
        assert len(rec.signals) == 2
    finally:
        sess.close()
    return rec


@pytest.mark.parametrize("kind", ["csv", "xlsx"])
def test_suffix_preview_green_then_import_succeeds(app, tmp_path, kind, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FBC_LANG", "zh")
    rows = _suffix_rows()
    if kind == "csv":
        path = _write_csv(tmp_path / "suffix.csv", rows)
    else:
        path = tmp_path / "suffix.xlsx"
        _write_minimal_xlsx(path, {"Sheet1": rows})

    dlg = ExternalImportDialog(file_path=path)
    try:
        # default: auto + strip_time_suffix=True → every data time cell green
        assert dlg.chk_time_suffix.isChecked()
        ev = dlg._evaluate_preview()
        assert ev["ok_time"] == 10, ev
        assert ev["fail_time"] == 0, ev
        assert ev["data_rows"] == 10
        assert dlg.table.item(1, 0).background().color() == GREEN
        assert "有效时间 10 行" in dlg.lbl_stats.text()
        rec = _rec_from_dialog(dlg)
        assert rec.recipe["cleaning"]["strip_time_suffix"] is True
        assert rec.recipe["time_config"]["format"] == "auto"
    finally:
        dlg.close()
        dlg.deleteLater()

    sess = core.open_empty_plot_session(str(tmp_path / f"{kind}_cache"))
    try:
        mgr = external_data_panel.ExternalSourceManager()
        mgr.add_or_update(rec, session=sess)
        assert rec.status == "ready", rec.error_message
        assert rec.parsed_rows == 10
        assert len(rec.signals) == 2
        info = sess.info()
        keys = {s["key"] for s in (info.get("signals") or [])}
        assert {s["key"] for s in rec.signals} <= keys
    finally:
        sess.close()

    # custom Excel-like format (preset includes the "s" literal) also works.
    _custom_preview_and_import(path, tmp_path)


def test_cleaning_suffix_toggle_and_custom_literal(app, tmp_path):  # noqa: F811
    path = _write_csv(tmp_path / "suffix_off.csv", _suffix_rows())
    dlg = ExternalImportDialog(file_path=path)
    try:
        dlg.chk_time_suffix.setChecked(False)
        dlg._apply_custom_format_preset(external_preview.PREVIEW_TIME_FORMAT_PRESETS[0])
        ev = dlg._evaluate_preview()
        assert ev["ok_time"] == 10, ev  # raw "…s" matches the literal "s"
        assert dlg.table.item(1, 0).background().color() == GREEN
        assert dlg.build_recipe()["cleaning"]["strip_time_suffix"] is False
    finally:
        dlg.close()
        dlg.deleteLater()


def test_bad_custom_format_turns_preview_red_with_warning(app, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FBC_LANG", "zh")
    path = _write_csv(tmp_path / "badfmt.csv", _suffix_rows())
    dlg = ExternalImportDialog(file_path=path)
    try:
        dlg._apply_custom_format_preset("yyyy/MM/dd HH:mm:ss\"unclosed")
        ev = dlg._evaluate_preview()
        assert ev["ok_time"] == 0, ev
        assert "格式" in str(ev.get("format_error") or "") or ev.get("format_error")
        assert dlg.table.item(1, 0).background().color() == RED
        assert "有效时间 0 行" in dlg.lbl_stats.text()
        assert dlg.lbl_warning.isVisible() or dlg.lbl_warning.text()
        with pytest.raises(Exception):
            dlg.build_recipe()
    finally:
        dlg.close()
        dlg.deleteLater()


def test_recipe_validation_accepts_custom_and_suffix(tmp_path):
    path = _write_csv(tmp_path / "r.csv", _suffix_rows())
    insp = core.inspect_external_table(str(path), None, 50)
    recipe = external_recipes.make_default_recipe_from_inspect(insp)
    recipe["time_config"]["format"] = 'custom:yyyy/MM/dd HH:mm:ss.f"s"'
    recipe["cleaning"]["strip_time_suffix"] = True
    ok = external_recipes.validate_recipe(recipe)
    assert ok["time_config"]["format"].startswith("custom:")
    assert ok["cleaning"]["strip_time_suffix"] is True
    bad = dict(recipe)
    bad["time_config"] = dict(recipe["time_config"], format="custom:")
    with pytest.raises(Exception):
        external_recipes.validate_recipe(bad)

    schema = json.loads(open("docs/schemas/external_recipe_v1.schema.json", encoding="utf-8").read())
    assert "strip_time_suffix" in schema["properties"]["cleaning"]["properties"]
    assert "oneOf" in schema["properties"]["time_config"]["properties"]["format"]


def test_pending_refreshes_immediately_without_session(tmp_path):
    path = _write_csv(tmp_path / "pending.csv", _suffix_rows())
    insp = core.inspect_external_table(str(path), None, 50)
    recipe = external_recipes.make_default_recipe_from_inspect(insp)
    recipe["time_config"]["format"] = "auto"
    mgr = external_data_panel.ExternalSourceManager()
    rec = external_data_panel.ExternalSourceRecord(source_id="pend", path=str(path), recipe=recipe)
    mgr.add_or_update(rec, session=None)
    assert rec.status == "pending"
    res = external_source_preflight.refresh_record_without_session(rec)
    assert res["ok"], res
    assert rec.status == "ready"
    assert rec.parsed_rows == 10 and len(rec.signals) == 2
    assert rec.error_message == ""

    # bad recipe without a session → concrete error, never silently pending
    rec.recipe["time_config"]["format"] = "custom:yyyy/MM/dd QQ"
    res = external_source_preflight.refresh_record_without_session(rec)
    assert not res["ok"]
    assert rec.status == "error" and rec.error_message
    assert rec.signals == []


def test_gui_import_csv_and_xlsx_with_suffix_no_bad_config(app, tmp_path):  # noqa: F811
    csv_path = _write_csv(tmp_path / "gui.csv", _suffix_rows())
    xlsx_path = tmp_path / "gui.xlsx"
    _write_minimal_xlsx(xlsx_path, {"Sheet1": _suffix_rows()})
    with _window(app, with_dbc=False) as win:
        ids = win.import_external_data_paths([str(csv_path), str(xlsx_path)])
        assert len(ids) == 2
        for sid in ids:
            rec = win.external_sources.get(sid)
            assert rec is not None
            assert rec.status == "ready", rec.error_message
            assert "未解析出任何有效时间行" not in rec.error_message
            assert rec.parsed_rows == 10 and len(rec.signals) == 2
        assert win._active_plot_session() is not None
        app.processEvents()


@pytest.mark.parametrize("fmt, rows, start, step", [
    ("relative_s", [["Time", "U", "State"], ["0", 3, "on"], ["0.25", 5, "off"]], 0, 0.25),
    ("relative_ms", [["Time_ms", "U", "State"], ["0", 3, "on"], ["250", 5, "off"]], 0, 0.25),
    ("excel_serial_1900", [["Stamp", "U", "State"], ["45292", 3, "on"],
                           ["45292.5", 5, "off"]], 1704067200, 43200),
    ("unix_ms", [["Stamp", "U", "State"], ["1704067200000", 3, "on"],
                 ["1704067200250", 5, "off"]], 1704067200, 0.25),
    ("auto", [["Date", "Time", "U", "State"], ["2024-01-01", "00:00:00", 3, "on"],
              ["2024-01-01", "00:00:01", 5, "off"]], 1704067200, 1),
    ("custom:yyyy/MM/dd HH:mm:ss.f", [["Stamp", "U", "State"], ["2024/01/01 00:00:00.0", 3, "on"],
                                        ["2024/01/01 00:00:00.5", 5, "off"]], 1704067200, 0.5),
])
def test_parsed_axis_and_mapped_unit_match_session(app, tmp_path, fmt, rows, start, step):  # noqa: F811
    dlg = ExternalImportDialog(file_path=_write_csv(tmp_path / "source.csv", rows))
    session = core.open_empty_plot_session(str(tmp_path / "cache"))
    try:
        if fmt == "relative_ms":
            assert dlg.combo_time_fmt.currentData() == fmt
        if len(rows[0]) == 4:
            dlg.combo_time_col.setCurrentIndex(dlg.combo_time_col.findData(1))
            dlg.combo_date_col.setCurrentIndex(dlg.combo_date_col.findData(0))
        if fmt.startswith("custom:"):
            dlg._apply_custom_format_preset(fmt[7:])
        else:
            dlg.combo_time_fmt.setCurrentIndex(dlg.combo_time_fmt.findData(fmt))
        i = len(rows[0]) - 2
        dlg.col_table.item(i, 0).setCheckState(Qt.Checked)
        dlg.btn_numeric.click()
        dlg.col_table.item(i, 2).setText("Voltage")
        dlg.col_table.item(i, 3).setText("V")
        dlg.search_columns.setText("voltage")
        assert not dlg.col_table.isRowHidden(i)
        assert dlg.col_table.isRowHidden(i + 1)
        assert "Voltage [V]" in dlg.table.horizontalHeaderItem(i).text()
        ev = dlg._evaluate_preview()
        assert ev["fail_values"] == 0
        seconds = [r["parsed_seconds"] for r in ev["rows"] if r["kind"] == "data"]
        assert seconds == pytest.approx([start, start + step], abs=1e-6, rel=0)
        assert dlg.table.item(2, len(rows[0])).text().endswith(" UTC" if start else " s")
        record = _rec_from_dialog(dlg)
        manager = external_data_panel.ExternalSourceManager()
        manager.add_or_update(record, session=session)
        assert record.status == "ready", record.error_message
        assert [(sig["name"], sig["unit"]) for sig in record.signals] == [("Voltage", "V")]
        session.add_signals([record.signals[0]["key"]])
        info = session.info()
        data = session.view(float(info["t_min"]), float(info["t_max"]), 200)
        # view() returns pixel-bucket centres. Compare the actual source bounds.
        if start:
            assert record.origin_unix_s == pytest.approx(seconds[0], abs=1e-6, rel=0)
        assert float(info["t_max"]) - float(info["t_min"]) == pytest.approx(seconds[1] - seconds[0])
        assert list(data["t"]) == pytest.approx([0, step], abs=step / 400 + 1e-8)
        assert len(data["series"]) == 1
        assert data["series"][0]["key"] == record.signals[0]["key"]
    finally:
        dlg.close()
        session.close()


def test_csv_override_change_reinspect_recipe_and_real_session(app, tmp_path):  # noqa: F811
    path = tmp_path / "semicolon.csv"
    path.write_bytes("Time_ms;电压[V];状态\n0;3;开\n250;4;关\n".encode("gb18030"))
    dlg = ExternalImportDialog(file_path=path)
    session = core.open_empty_plot_session(str(tmp_path / "csv-cache"))
    try:
        dlg.details.click()
        dlg.csv_delimiter.setCurrentIndex(dlg.csv_delimiter.findData(","))
        assert dlg.col_table.rowCount() == 1 and not dlg.btn_ok.isEnabled()
        dlg.csv_encoding.setCurrentIndex(dlg.csv_encoding.findData("gb18030"))
        dlg.csv_delimiter.setCurrentIndex(dlg.csv_delimiter.findData(";"))
        assert dlg.col_table.rowCount() == 3
        dlg.btn_numeric.click()
        record = _rec_from_dialog(dlg)
        assert record.recipe["encoding"] == "gb18030" and record.recipe["delimiter"] == ";"
        assert dlg.table.item(2, 3).text().endswith("0.25 s")
        manager = external_data_panel.ExternalSourceManager()
        manager.add_or_update(record, session=session)
        assert record.status == "ready", record.error_message
        assert [(v["name"], v["unit"]) for v in record.signals] == [("电压", "V")]
        reopened = ExternalImportDialog(file_path=path, initial_recipe=record.recipe)
        try:
            assert reopened._preview_spec() == dlg._preview_spec()
            assert reopened.build_recipe()["columns"] == record.recipe["columns"]
        finally:
            reopened.close()
    finally:
        dlg.close()
        session.close()
