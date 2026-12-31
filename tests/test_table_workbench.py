"""Desktop regression paths for device workbooks, state intervals and missed mouse releases."""
import json
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QEnterEvent, QMouseEvent

import fast_blf_core as core
from gui import external_data_panel, external_recipes, state_annotations
from gui.event_annotations import AnnotationStore
from tests.test_export_formula import _window, _wait, app  # noqa: F401
from tests.test_external_drop_routing import _event


def _device_book(path):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", (
            '<x:workbook xmlns:x="urn:main" xmlns:d="urn:rel"><x:workbookPr date1904="true"/>'
            '<x:sheets><x:sheet name="说明" d:id="r9"/><x:sheet\nname = "数据&amp;记录" d:id="r2"/>'
            '</x:sheets></x:workbook>').encode("utf-16"))
        z.writestr("xl/_rels/workbook.xml.rels", (
            '<p:Relationships xmlns:p="urn:rels"><p:Relationship Id="r9" Target="worksheets/a.xml"/>'
            '<p:Relationship Id="r2" Target="/xl/worksheets/b.xml"/></p:Relationships>'))
        z.writestr("xl/sharedStrings.xml", '<x:sst xmlns:x="urn:main"><x:si/><x:si><x:r><x:t>放</x:t></x:r>'
                   '<x:r><x:t>&#x7535;</x:t></x:r></x:si><x:si><x:t>静置</x:t></x:si></x:sst>')
        z.writestr("xl/worksheets/a.xml", '<x:worksheet xmlns:x="urn:main"><x:sheetData/></x:worksheet>')
        cells = ''.join(f'<x:c t="inlineStr"><x:is><x:t>{name}</x:t></x:is></x:c>'
                        for name in ("Time(s)", "工步", "启用", "电流"))
        rows = [f'<x:row>{cells}</x:row>']
        for t, mode, enabled, current in [(0,2,0,1), (1,1,1,-3), (2,1,1,-2), (3,1,0,-2),
                                          (4,2,1,1), (5,1,1,-3), (6,2,0,0)]:
            rows.append(f'<x:row><x:c><x:v>{t}</x:v></x:c><x:c t="s"><x:v>{mode}</x:v></x:c>'
                        f'<x:c t="b"><x:v>{enabled}</x:v></x:c><x:c><x:v>{current}</x:v></x:c></x:row>')
        z.writestr("xl/worksheets/b.xml", '<x:worksheet xmlns:x="urn:main"><x:sheetData>'
                   + ''.join(rows) + '</x:sheetData></x:worksheet>')


def _nebula_book(path):
    """Synthetic six-sheet export based only on the device's anonymized XML layout."""
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pkg = "http://schemas.openxmlformats.org/package/2006"
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    sheets = {"S1": [[f"说明{i}-{j}" for j in range(3 + i % 2)] for i in range(8)]}
    for i in range(2, 7):
        rows = [["Time(s)", "工步", "备注", *[f"通道{n}" for n in range(10)], "电流(A)"]]
        for t in range(23 if i == 4 else i + 4):
            rows.append([t, "放电" if 1 <= t <= 4 else "静置", "" if t % 2 else "A&B",
                         *range(10), -i if t < 4 else i])
        sheets[f"S{i}"] = rows

    def xml(body):
        return ('<?xml version="1.0" encoding="utf-8"?>' + body).encode("utf-8-sig")

    def cell(v):
        kind = "str" if isinstance(v, str) else "n"
        return f'<x:c t="{kind}"><x:v>{escape(str(v))}</x:v></x:c>'

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        entries, targets, overrides = [], [], []
        for i, (name, rows) in enumerate(sheets.items(), 1):
            # S1 lives in sheet.xml, S2 in sheet1.xml, etc. Guessing by sheetId must fail.
            part = f'xl/worksheets/sheet{i - 1 or ""}.xml'
            rid = f"rId{10 + i}"
            entries.append(f'<x:sheet name="{name}" sheetId="{i}" xmlns:r="{rel}" r:id="{rid}"/>')
            targets.append(f'<Relationship Id="{rid}" Type="{rel}/worksheet" Target="/{part}"/>')
            overrides.append(f'<Override PartName="/{part}" ContentType="{mime}.worksheet+xml"/>')
            data = "".join("<x:row>" + "".join(map(cell, row)) + "</x:row>" for row in rows)
            z.writestr(part, xml(f'<x:worksheet xmlns:x="{main}"><x:sheetData>{data}</x:sheetData></x:worksheet>'))
        z.writestr("xl/workbook.xml", xml(
            f'<x:workbook xmlns:x="{main}"><x:sheets>{"".join(entries)}</x:sheets></x:workbook>'))
        z.writestr("xl/_rels/workbook.xml.rels", xml(
            f'<Relationships xmlns="{pkg}/relationships">{"".join(targets)}</Relationships>'))
        z.writestr("_rels/.rels", xml(
            f'<Relationships xmlns="{pkg}/relationships">'
            f'<Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>'))
        z.writestr("[Content_Types].xml", xml(
            f'<Types xmlns="{pkg}/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{mime}.sheet.main+xml"/>'
            f'{"".join(overrides)}</Types>'))
    return sheets


def test_nebula_six_sheets_without_cell_addresses(tmp_path):
    path = tmp_path / "星云模拟.xlsx"
    sheets = _nebula_book(path)
    info = core.inspect_external_table(str(path), None, 50)
    assert info["selected_sheet"] == "S4"
    assert [(s["name"], s["total_rows"]) for s in info["sheets"]] == [
        (name, len(rows)) for name, rows in sheets.items()]
    for name, rows in sheets.items():
        preview = core.inspect_external_table(str(path), name, 50)
        assert preview["preview_rows"] == [list(map(str, row)) for row in rows]

    recipe = external_recipes.make_default_recipe_from_inspect(info)
    recipe["columns"] = [dict(index=13, name="电流", unit="A")]
    rec = external_data_panel.ExternalSourceRecord("bench", str(path), recipe)
    session = core.open_empty_plot_session(str(tmp_path / "cache"))
    try:
        external_data_panel.ExternalSourceManager().add_or_update(rec, session)
        assert rec.sheet_name == "S4" and rec.parsed_rows == 23, rec.error_message
        current, = rec.signals
        assert current["count"] == 23
        # Text matches [1, 5), negative current matches [0, 4). Read both from the same sheet.
        conditions = [dict(source_id="bench", index=1, op="eq", value="放电"),
                      dict(key=current["key"], op="lt", value=0)]
        assert session.state_ranges(json.dumps(dict(conditions=conditions))) == [(1., 4.)]
    finally:
        session.close()


def _record(path):
    info = core.inspect_external_table(str(path), None, 50)
    recipe = external_recipes.make_default_recipe_from_inspect(info)
    recipe["time_config"].update(col_index=0, format="relative_s")
    recipe["columns"] = [dict(index=3, name="电流", unit="A")]
    return external_data_panel.ExternalSourceRecord("bench", str(path), recipe)


def test_prefixed_ooxml_and_state_ranges(tmp_path):
    p = tmp_path / "device.xlsx"
    _device_book(p)
    info = core.inspect_external_table(str(p), None, 50)
    assert info["date1904"] and info["selected_sheet"] == "数据&记录"
    assert [s["name"] for s in info["sheets"]] == ["说明", "数据&记录"]
    assert info["preview_rows"][2] == ["1", "放电", "1", "-3"]
    session = core.open_empty_plot_session(str(tmp_path / "cache"))
    try:
        rec = _record(p)
        external_data_panel.ExternalSourceManager().add_or_update(rec, session)
        assert rec.signals[0]["count"] == 7
        conditions = [dict(source_id="bench", index=1, op="eq", value="放电"),
                      dict(source_id="bench", index=2, op="eq", value=True),
                      dict(key=rec.signals[0]["key"], op="lt", value=0)]
        def ranges(**kw):
            return session.state_ranges(json.dumps(dict(conditions=conditions, **kw)))
        assert ranges() == [(1., 3.), (5., 6.)]
        assert ranges(min_duration=1.5) == [(1., 3.)]
        assert ranges(any=True) == [(1., 6.)]
        p.write_bytes(b"changed")
        with pytest.raises(Exception, match="已变化"):
            ranges()
    finally:
        session.close()


def test_conditions_preview_and_commit(app, tmp_path):
    p = tmp_path / "device.xlsx"
    _device_book(p)
    rec = _record(p)
    session = core.open_empty_plot_session(str(tmp_path / "cache"))
    store = AnnotationStore()
    try:
        external_data_panel.ExternalSourceManager().add_or_update(rec, session)
        dlg = state_annotations.StateAnnotationDialog(session, state_annotations.available_inputs(session, [rec]), store)
        dlg.show()
        dlg.rows[0].source.setCurrentIndex(0)
        dlg.rows[0].value.setText("放电")
        dlg.add_row()
        dlg.rows[1].source.setCurrentIndex(1)
        dlg.rows[1].kind.setCurrentIndex(2)
        dlg.rows[1].boolean.setCurrentIndex(0)
        dlg.preview.click()
        _wait(app, lambda: not dlg.runner.busy, 5, "state ranges")
        assert dlg.results.count() == 2, dlg.status.text()
        assert not store.count()
        dlg.duration.setValue(1.5)
        assert not dlg.matches and dlg.preview_spec is None
        dlg.preview.click()
        _wait(app, lambda: not dlg.runner.busy, 5, "duration filter")
        dlg.label.setText("放电")
        dlg.apply.click()
        assert [(a.label, a.start, a.end) for a in store.annotations()] == [("放电", 1., 3.)]
        dlg.close()
    finally:
        session.close()


def test_manager_drop_and_remove(app, tmp_path):
    p = tmp_path / "device.XLSX"
    _device_book(p)
    with _window(app, with_dbc=False) as w:
        w._init_workspace_workbench()
        w.switch_workspace("preview", animate=False, persist=False)
        ui = w.workspace_prototype
        ui.open_manager()
        app.processEvents()
        enter = _event(QDragEnterEvent, [p])
        app.sendEvent(ui.manager, enter)
        assert enter.isAccepted() and w.external_side_panel.property("dropActive")
        drop = _event(QDropEvent, [p])
        app.sendEvent(ui.manager, drop)
        assert drop.isAccepted()
        _wait(app, lambda: bool(w.external_sources.list_sources()), 5, "manager xlsx import")
        rec, = w.external_sources.list_sources()
        keys = [s["key"] for s in rec.signals]
        assert len(keys) == 3, rec.error_message
        for k in keys[1:]:
            w._on_external_panel_signal_toggled(k, True)
        app.processEvents()
        assert keys[1] in w.preview_workspace.canvas.keys()
        leaf = w._find_signal_item(keys[1])
        w.signal_view.setCurrentIndex(w.signal_proxy.mapFromSource(leaf.index()))
        assert ui.remove_external.isVisible() and "信号" in ui.remove_external.text()
        ui.remove_external.click()
        assert w._find_signal_item(keys[1]) is None
        assert keys[1] not in w.preview_workspace.canvas.keys()
        assert keys[2] in w.preview_workspace.canvas.keys()
        assert len(rec.build_load_spec()["columns"]) == 2
        file_item = w._find_signal_item(keys[2]).parent()
        w.signal_view.setCurrentIndex(w.signal_proxy.mapFromSource(file_item.index()))
        assert ui.remove_external.isVisible() and "数据源" in ui.remove_external.text()
        ui.remove_external.click()
        assert not w.external_sources.list_sources()
        assert not set(keys).intersection(w._selected_order)
        assert p.is_file()


def test_crosshair_recovers_after_missing_release(app):
    with _window(app, with_dbc=False) as w:
        canvas = w.preview_workspace.canvas
        canvas.resize(960, 560)
        canvas._view = [0., 10.]
        rect = canvas._time_rect()
        a = QPointF(rect.left() + rect.width() * .2, rect.center().y())
        b = QPointF(rect.left() + rect.width() * .7, rect.center().y())
        no = Qt.MouseButton.NoButton
        for button in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton):
            canvas.mousePressEvent(QMouseEvent(QEvent.Type.MouseButtonPress, a, a, button, button, Qt.NoModifier))
            canvas.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, b, b, no, no, Qt.NoModifier))
            assert canvas._hover_t == pytest.approx(7.)
            assert canvas._hover_pos == b and canvas._readout_t == pytest.approx(7.)
            assert canvas._drag_anchor is None and canvas._select_anchor is None
            canvas.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, a, a, no, no, Qt.NoModifier))
            assert canvas._hover_t == pytest.approx(2.)
        canvas.leaveEvent(QEvent(QEvent.Type.Leave))
        assert canvas._hover_t is None
        canvas.enterEvent(QEnterEvent(b, b, b))
        assert canvas._hover_t == pytest.approx(7.)


def test_conditions_cross_source_offset_unknown_and_duplicate_times(tmp_path):
    session = core.open_empty_plot_session(str(tmp_path / "cache"))
    try:
        manager = external_data_panel.ExternalSourceManager()
        for source, rows in (
            ("a", "0,放电\n2,放电\n4,静置\n7,静置\n"),
            ("b", "0,False\n0,TRUE\n1,\n2,TRUE\n4,FALSE\n")
        ):
            p = tmp_path / f"{source}.csv"
            p.write_text("Time,Mode\n" + rows, encoding="utf-8")
            recipe = external_recipes.make_default_recipe_from_inspect(core.inspect_external_table(str(p), None, 50))
            recipe.update(header_row=0, data_start_row=1, columns=[dict(index=1, name="Mode")])
            recipe["time_config"].update(col_index=0, format="relative_s")
            manager.add_or_update(external_data_panel.ExternalSourceRecord(source, str(p), recipe), session)
        manager.set_offset("b", 1.0, session)
        query = dict(conditions=[dict(source_id="a", index=1, op="eq", value="放电"),
                                 dict(source_id="b", index=1, op="ne", value=False)])
        assert session.state_ranges(json.dumps(query)) == [(1., 2.), (3., 4.)]
        query["any"] = True
        assert session.state_ranges(json.dumps(query)) == [(0., 5.)]
    finally:
        session.close()


def test_manager_child_drop_and_leave(app, tmp_path, monkeypatch):
    from PySide6.QtGui import QDragLeaveEvent

    with _window(app, with_dbc=False) as w:
        w._init_workspace_workbench()
        ui = w.workspace_prototype
        ui.open_manager()
        app.processEvents()
        routed = []
        monkeypatch.setattr(w, "_handle_external_files_drop", lambda paths: routed.append(paths))
        p = tmp_path / "记录.xlsx"
        for target in (w.signal_view.viewport(), w.preview_search_edit):
            enter = _event(QDragEnterEvent, [p])
            app.sendEvent(target, enter)
            assert enter.isAccepted()
            assert "导入" in ui.summary.text()
            app.sendEvent(target, QDragLeaveEvent())
            assert not w.external_side_panel.property("dropActive")
            enter = _event(QDragEnterEvent, [p])
            app.sendEvent(target, enter)
            drop = _event(QDropEvent, [p])
            app.sendEvent(target, drop)
            assert drop.isAccepted()
            app.processEvents()
            # QUrl.toLocalFile() uses forward slashes even on Windows.
            assert [[Path(path) for path in batch] for batch in routed] == [[p]]
            routed.clear()
