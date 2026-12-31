"""Signal filters must act on samples before aggregation, not on pixel centers."""
import json
import math

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

import fast_blf_core as core
from gui import external_data_panel, external_recipes, state_annotations
from gui.event_annotations import AnnotationStore
from tests.test_dbc_enum_native import recording  # noqa: F401
from tests.test_export_formula import _wait, _window, app  # noqa: F401
from tests.test_external_import_regression import _make_blf_session
from tests.test_time_range_matrix import _open_ws, _close_ws


def _table(tmp_path):
    p = tmp_path / "states.csv"
    p.write_text("Time(s),Mode,Enable,I,U\n"
                 "0,静置,0,999,11\n1,放电,1,-1,12\n2,放电,1,-2,13\n3,放电,0,777,14\n"
                 "4,静置,0,888,15\n5,放电,1,-3,16\n6,静置,1,666,17\n7,静置,0,555,18\n",
                 encoding="utf8")
    recipe = external_recipes.make_default_recipe_from_inspect(core.inspect_external_table(str(p)))
    recipe["columns"] = recipe["columns"][-2:]
    session = core.open_empty_plot_session(str(tmp_path / "cache"))
    rec = external_data_panel.ExternalSourceRecord("bench", str(p), recipe)
    external_data_panel.ExternalSourceManager().add_or_update(rec, session)
    keys = [s["key"] for s in rec.signals]
    session.add_signals(keys)
    return session, rec, keys


def _query(any_match=False):
    return dict(conditions=[dict(source_id="bench", index=1, op="eq", value="放电"),
                            dict(source_id="bench", index=2, op="eq", value=True)],
                any=any_match, min_duration=0.)


def test_filtered_aggregation_and_xy(tmp_path):
    session, _, keys = _table(tmp_path)
    try:
        ranges = session.state_ranges(json.dumps(_query()))
        assert ranges == [(1., 3.), (5., 6.)]
        assert session.state_ranges(json.dumps(_query(True))) == [(1., 4.), (5., 7.)]
        # Two disjoint intervals in a single pixel must not include any of the positive spikes.
        view = session.view_filtered(0, 7, 1, ranges, [keys[0]])
        assert view["t"] == [2., 5.5]
        assert view["series"][0]["mean"] == [-1.5, -3.]
        assert max(view["series"][0]["max"]) == -1
        assert session.view_filtered(3, 4, 30, ranges)["t"] == []
        assert session.view_filtered(0, 7, 30, [])["t"] == []
        xy = session.xy_series(keys[1], [keys[0]], 0, 7, intervals=ranges)
        assert xy["series"][0]["y"] == [-1., -2., -3.]
        assert xy["series"][0]["t"] == [1., 2., 5.]
        assert session.view_keys(0, 7, 1, [keys[0]])["series"][0]["max"] == [999.]
        with pytest.raises(Exception, match="区间"):
            session.view_filtered(0, 7, 1, [(1, 4), (2, 6)])
    finally:
        session.close()


def test_actual_blf_half_open_and_unix_display(tmp_path):
    session = _make_blf_session(tmp_path)
    try:
        key = next(s["key"] for s in session.info()["signals"] if s["signal"] == "BlfCurr")
        session.add_signals([key])
        ranges = [(1., 3.), (7., 8.)]
        res = session.view_filtered(0, 11, 200, ranges, [key])
        assert len(res["t"]) == 3
        assert all(1 <= t < 3 or 7 <= t < 8 for t in res["t"])
        session.set_time_format("unix_s")
        start = session.info()["t_min"]
        unix = session.view_filtered(start, start+11, 200, ranges, [key])
        assert [t-start for t in unix["t"]] == pytest.approx(res["t"], abs=1e-6)
    finally:
        session.close()


def test_condition_editor_filter_and_restore(app, tmp_path):
    session, rec, keys = _table(tmp_path)
    store = AnnotationStore()
    ws = _open_ws(session, keys, {"selected": {}, "time_format": "relative_s"})
    try:
        dlg = state_annotations.StateAnnotationDialog(
            session, state_annotations.available_inputs(session, [rec]), store, filter_mode=True, initial=_query())
        dlg.show()
        assert not dlg.label.isVisible()
        assert [row.condition() for row in dlg.rows] == _query()["conditions"]
        dlg.preview.click()
        _wait(app, lambda: not dlg.runner.busy, 5, "filter")
        assert dlg.results.count() == 2, dlg.status.text()
        dlg.join.setCurrentIndex(1)
        assert not dlg.matches and dlg.preview_spec is None
        dlg.join.setCurrentIndex(0)
        dlg.preview.click()
        _wait(app, lambda: not dlg.runner.busy, 5, "new filter")
        dlg.plot.click()
        assert dlg.filter_spec == _query() and store.count() == 0
        mask = tuple((e["start"], e["end"]) for e in dlg.matches)
        canvas = ws.canvas
        canvas.set_view_window(1, 2, coarse=False)
        ws.set_condition_filter(mask, dlg.filter_spec)
        app.processEvents()
        assert ws.current_view_window() == (1., 6.)
        assert ws.condition_bar.isVisible()
        assert list(canvas.cache_for(keys[0]).means) == [-1., -2., -3.]
        assert canvas._reading(keys[0], 3.).value is None
        assert len(canvas._ensure_geometry(keys[0])["isolated"]) == 1
        canvas.set_view_window(3, 4, coarse=False)
        assert not canvas.cache_for(keys[0]).times
        ws.set_condition_filter(mask, dlg.filter_spec)
        assert ws.current_view_window() == (1., 6.)
        assert list(canvas.cache_for(keys[0]).means) == [-1., -2., -3.]
        canvas.set_view_window(0, 7, coarse=False)
        canvas._refine_now()
        _wait(app, lambda: not canvas.refinement_pending(), 5, "refinement")
        assert list(canvas.cache_for(keys[0]).means) == [-1., -2., -3.]
        ws.btn_condition_clear.click()
        assert not ws.condition_bar.isVisible() and canvas.condition_intervals is None
        assert ws.current_view_window() == (0., 7.)
        assert max(v for v in canvas.cache_for(keys[0]).means if math.isfinite(v)) == 999
    finally:
        _close_ws(ws)


def test_menu_filters_without_annotations(app, tmp_path, monkeypatch):
    path = tmp_path / "states.csv"
    path.write_text("Time,Mode,I\n0,idle,1\n1,run,-3\n2,idle,2\n", encoding="utf-8")
    with _window(app, with_dbc=False) as w:
        w.import_external_data_paths([str(path)], auto_recipe=False)
        def accept(dlg):
            if len(dlg.rows) == 1:
                dlg.rows[0].source.setCurrentIndex(0)
                dlg.rows[0].value.setText("run")
                group = dlg.root.add_group()
                group.items[0].source.setCurrentIndex(1)
                group.items[0].op.setCurrentIndex(group.items[0].op.findData("lt"))
                group.items[0].value.setText("0")
            dlg.search()
            _wait(app, lambda: not dlg.runner.busy, 5, "menu filter")
            dlg.commit_filter()
            return dlg.result()
        monkeypatch.setattr(state_annotations.StateAnnotationDialog, "exec", accept)
        w._menu_plot_conditions.trigger()
        assert w.preview_workspace.canvas.condition_intervals == ((1., 2.),)
        assert not w.annotation_store.count()
        assert "run" in w.preview_workspace.condition_label.toolTip()
        w.preview_workspace.btn_condition_edit.click()
        assert w.preview_workspace.canvas.condition_intervals == ((1., 2.),)
        def annotate(dlg):
            assert "Mode = run" in dlg.expression.text() and "(I < 0)" in dlg.expression.text()
            assert dlg.rows[0].value.text() == "run"
            dlg.search()
            _wait(app, lambda: not dlg.runner.busy, 5, "reuse filter for annotation")
            dlg.label.setText("运行")
            dlg.commit()
            return dlg.result()

        monkeypatch.setattr(state_annotations.StateAnnotationDialog, "exec", annotate)
        w._menu_annotation_conditions.trigger()
        assert [(a.start, a.end) for a in w.annotation_store.annotations()] == [(1., 2.)]
        assert w.preview_workspace.canvas.condition_intervals == ((1., 2.),)
        w.clear_external_sources()
        assert not w.preview_workspace.condition_spec
        assert w.preview_workspace.canvas.condition_intervals is None


def _nested_query():
    mode, enabled = _query()["conditions"]
    positive = dict(source_id="bench", index=3, op="gt", value=0.)
    return dict(conditions=[mode, dict(conditions=[enabled, positive], any=True)], any=False, min_duration=0.)


def test_nested_conditions_change_together_and_use_final_duration(tmp_path):
    session, _, keys = _table(tmp_path)
    try:
        query = _nested_query()
        # At 3 s enable turns off exactly as positive current takes over.
        group = query["conditions"][1]
        group["conditions"][1] = dict(key=keys[0], op="gt", value=0)
        assert session.state_ranges(json.dumps(query)) == [(1., 4.), (5., 6.)]
        query["min_duration"] = 2.5
        assert session.state_ranges(json.dumps(query)) == [(1., 4.)]
        query["min_duration"] = 0.
        group["any"] = False
        assert session.state_ranges(json.dumps(query)) == []
        query["any"] = True
        assert session.state_ranges(json.dumps(query)) == [(1., 4.), (5., 7.)]
    finally:
        session.close()


def test_nested_conditions_limits(tmp_path):
    session, _, _ = _table(tmp_path)
    try:
        leaf = _query()["conditions"][0]
        child = dict(conditions=[leaf] * 31)
        query = dict(conditions=[leaf, child])
        assert session.state_ranges(json.dumps(query)) == [(1., 4.), (5., 6.)]
        child["conditions"].append(leaf)
        with pytest.raises(Exception, match="32"):
            session.state_ranges(json.dumps(query))
        child["conditions"].clear()
        with pytest.raises(Exception, match="至少"):
            session.state_ranges(json.dumps(query))
        query = leaf
        for _ in range(2):
            query = dict(conditions=[query])
        assert session.state_ranges(json.dumps(query)) == [(1., 4.), (5., 6.)]
        with pytest.raises(Exception, match="2 层"):
            session.state_ranges(json.dumps(dict(conditions=[query])))
    finally:
        session.close()


def test_nested_editor_plot_and_annotate(app, tmp_path):
    session, rec, keys = _table(tmp_path)
    store = AnnotationStore()
    ws = _open_ws(session, keys, {"selected": {}, "time_format": "relative_s"})
    try:
        choices = state_annotations.available_inputs(session, [rec])
        dlg = state_annotations.StateAnnotationDialog(session, choices, store, filter_mode=True)
        dlg.show()
        dlg.root.add_group_button.click()
        group = dlg.root.items[1]
        group.add.click()
        query = _nested_query()
        subgroup = query["conditions"][1]["conditions"]
        leaves = [query["conditions"][0], *subgroup]
        for row, spec in zip(dlg.rows, leaves):
            row.restore(spec)
        assert "Mode = 放电" in dlg.expression.text() and "(Enable = True" in dlg.expression.text()
        dlg.preview.click()
        _wait(app, lambda: not dlg.runner.busy, 5, "nested")
        assert dlg.results.count() == 2, dlg.status.text()
        group.join.setCurrentIndex(0)
        assert dlg.preview_spec is None and not dlg.results.count()
        group.join.setCurrentIndex(1)
        dlg.preview.click()
        _wait(app, lambda: not dlg.runner.busy, 5, "nested filter")
        dlg.plot.click()
        assert dlg.filter_spec == query
        mask = tuple((e["start"], e["end"]) for e in dlg.matches)
        assert mask == ((1., 4.), (5., 6.))
        ws.set_condition_filter(mask, dlg.filter_spec)
        assert "2 " in ws.condition_label.text()
        assert list(ws.canvas.cache_for(keys[0]).means) == [-1., -2., 777., -3.]
        annotate = state_annotations.StateAnnotationDialog(session, choices, store, initial=ws.condition_spec)
        annotate.show()
        assert annotate.expression.text() == dlg.expression.text()
        annotate.preview.click()
        _wait(app, lambda: not annotate.runner.busy, 5, "nested annotations")
        annotate.label.setText("放电")
        annotate.apply.click()
        assert [(a.start, a.end) for a in store.annotations()] == list(mask)
        assert " (" in store.annotations()[0].note and "Enable" in store.annotations()[0].note
        assert store.annotations()[0].note == dlg.condition_description()
    finally:
        _close_ws(ws)


def test_sibling_groups_and_removal_invalidate_preview(app, tmp_path):
    session, rec, _ = _table(tmp_path)
    try:
        mode, enabled = _query()["conditions"]
        current = dict(source_id="bench", index=3, op="lt", value=-1)
        voltage = dict(source_id="bench", index=4, op="gt", value=16)
        spec = dict(conditions=[dict(conditions=[mode, enabled], any=True),
                                dict(conditions=[current, voltage], any=True)])
        dlg = state_annotations.StateAnnotationDialog(
            session, state_annotations.available_inputs(session, [rec]), AnnotationStore(), initial=spec)
        dlg.show()
        assert "(Mode = 放电" in dlg.expression.text() and "(I < -1" in dlg.expression.text()
        dlg.preview.click()
        _wait(app, lambda: not dlg.runner.busy, 5, "two OR groups")
        assert [(m["start"], m["end"]) for m in dlg.matches] == [(2., 3.), (5., 7.)]
        dlg.root.items[0].remove.click()
        assert dlg.preview_spec is None
        assert not dlg.matches and not dlg.results.count()
        assert "(I < -1" in dlg.expression.text() and "Mode" not in dlg.expression.text()
        assert dlg.rows[0].condition() == current
        dlg.preview.click()
        dlg.root.items[0].remove.click()
        assert not dlg.runner.busy
        assert len(dlg.rows) == 1 and not dlg.rows[0].tree()["field"]
        assert not dlg.matches
        dlg.close()
    finally:
        session.close()


@pytest.mark.parametrize("filter_mode", [True, False])
def test_condition_dialog_fits_available_screen(app, filter_mode):
    choices = [("Mode", dict(source_id="bench", index=1), None, "text")]
    dlg = state_annotations.StateAnnotationDialog(None, choices, AnnotationStore(), filter_mode=filter_mode)
    try:
        area = dlg.screen().availableGeometry()
        dlg.resize(min(1000, area.width()), area.height() + 80)
        dlg.show()
        app.processEvents()
        action = dlg.plot if filter_mode else dlg.apply
        assert dlg.frameGeometry().height() <= area.height()
        assert area.contains(action.mapToGlobal(action.rect().bottomRight()))
    finally:
        dlg.close()


def test_nested_editor_limits_and_scroll(app):
    choices = [("Mode", dict(source_id="bench", index=1), None, "text")]
    dlg = state_annotations.StateAnnotationDialog(None, choices, AnnotationStore())
    try:
        dlg.show()
        group = dlg.root.add_group()
        assert not hasattr(group, "add_group_button")
        with pytest.raises(ValueError):
            group.add_group()
        for _ in range(30):
            dlg.root.add.click()
        _wait(app, lambda: dlg.scroll.verticalScrollBar().value() > 0, 3, "scroll to new row")
        assert len(dlg.rows) == 32
        assert not dlg.root.add.isEnabled() and not group.add.isEnabled()
        assert not dlg.root.add_group_button.isEnabled()
        dlg.rows[-1].remove.click()
        assert dlg.root.add.isEnabled() and group.add.isEnabled()
        assert not hasattr(group, "add_group_button")
    finally:
        dlg.close()


def test_lock_connectors_reindex_and_remove_empty_group(app):
    choices = [("Mode", dict(source_id="bench", index=1), None, "text")]
    dlg = state_annotations.StateAnnotationDialog(None, choices, AnnotationStore(), filter_mode=True)
    try:
        dlg.show()
        assert len(dlg.rows) == 1 and not dlg.join.isVisible()
        first, = dlg.rows
        second, third, fourth = [dlg.add_row() for _ in range(3)]
        app.processEvents()
        assert first.word.isVisible() and not second.word.isVisible()
        assert dlg.join.parentWidget() is second.connector
        assert third.word.isVisible() and third.word.text() == fourth.word.text()
        assert len({r.source.mapTo(dlg, r.source.rect().topLeft()).x() for r in dlg.rows}) == 1
        prev = third.word.text()
        dlg.join.setCurrentIndex(1)
        assert prev != third.word.text() == fourth.word.text()
        assert dlg.tree["logic"] == "OR"
        ids = [c["id"] for c in dlg.tree["children"]]
        assert len(set(ids)) == 4
        first.remove.click()
        app.processEvents()
        assert second.word.isVisible() and third.connector is dlg.join.parentWidget()
        assert [c["id"] for c in dlg.tree["children"]] == ids[1:]
        third.remove.click()
        app.processEvents()
        assert fourth.connector is dlg.join.parentWidget() and dlg.join.isVisible()
        group = dlg.root.add_group()
        assert len(group.items) == 1 and not group.join.isVisible()
        group.add.click()
        app.processEvents()
        assert group.join.isVisible() and group.join.currentIndex() == 0
        group.items[0].remove.click()
        assert not group.join.isVisible()
        group.items[0].remove.click()
        assert len(dlg.root.items) == 2
        assert json.loads(dlg.json_view.toPlainText()) == dlg.tree
        dlg.duration.setValue(3.)
        dlg.reset.click()
        assert dlg.duration.value() == 0 and len(dlg.rows) == 1
        assert not dlg.tree["children"][0]["field"] and dlg.tree["logic"] == "AND"
        assert not dlg.plot.isEnabled()
    finally:
        dlg.close()


def test_advanced_picker_and_apply_without_preview(app, tmp_path):
    session, rec, _ = _table(tmp_path)
    dlg = state_annotations.StateAnnotationDialog(
        session, state_annotations.available_inputs(session, [rec]), AnnotationStore(), filter_mode=True)
    try:
        dlg.show()
        row = dlg.rows[0]
        row.source.setCurrentIndex(0)
        row.op.setCurrentIndex(row.op.findData("in"))
        row.tags.choose.click()
        _wait(app, lambda: row.tags.options.count() == 2, 5, "column labels")
        options = row.tags.options
        for i in range(2):
            QTest.mouseClick(options.viewport(), Qt.MouseButton.LeftButton,
                             pos=options.visualItemRect(options.item(i)).center())
        assert row.tags.popup.isVisible()
        assert set(row.tags.values) == {"放电", "静置"}
        row.tags.toggle(options.findItems("静置", Qt.MatchFlag.MatchExactly)[0])
        row.tags.popup.close()
        assert row.tree()["value"] == ["放电"]
        assert json.loads(dlg.json_view.toPlainText())["children"][0] == row.tree()
        row.source.setCurrentIndex(2)
        assert row.kind.currentData() == "number"
        assert not row.tags.values and not row.value.text() and row.op.currentData() == "eq"
        assert row.op.findData("in") == -1
        row.op.setCurrentIndex(row.op.findData("empty"))
        assert row.value.isHidden() and row.tags.isHidden() and row.boolean.isHidden()
        assert row.tree()["value"] is None
        row.source.setCurrentIndex(0)
        assert row.op.currentData() == "eq" and row.value.isVisible()
        row.op.setCurrentIndex(row.op.findData("notin"))
        row.tags.set_values(["静置"])
        dlg.plot.click()
        _wait(app, lambda: not dlg.runner.busy, 5, "apply directly")
        assert dlg.filter_spec["conditions"][0]["value"] == ["静置"]
        assert [(m["start"], m["end"]) for m in dlg.matches] == [(1., 4.), (5., 6.)]
    finally:
        dlg.close()
        session.close()


def test_empty_and_multi_value_matching(tmp_path):
    p = tmp_path / "labels.csv"
    p.write_text("Time,I,Mode\n0,1,run\n1,2,\n2,3,idle\n3,4\n4,5,stop\n5,6,end\n", encoding="utf8")
    recipe = external_recipes.make_default_recipe_from_inspect(core.inspect_external_table(str(p)))
    session = core.open_empty_plot_session(str(tmp_path / "cache"))
    try:
        rec = external_data_panel.ExternalSourceRecord("bench", str(p), recipe)
        external_data_panel.ExternalSourceManager().add_or_update(rec, session)
        def match(op, value=None):
            rule = dict(source_id="bench", index=2, op=op, value=value)
            return session.state_ranges(json.dumps(dict(conditions=[rule])))
        assert match("empty") == [(1., 2.), (3., 4.)]
        assert match("notempty") == [(0., 1.), (2., 3.), (4., 5.)]
        assert match("in", ["run", "idle"]) == [(0., 1.), (2., 3.)]
        assert match("notin", ["run", "idle"]) == [(4., 5.)]
        with pytest.raises(Exception, match="不匹配"):
            match("in", [])
        with pytest.raises(Exception, match="不匹配"):
            match("empty", "run")
    finally:
        session.close()


def test_filter_dbc_enums_by_label(app, recording, tmp_path):
    session = core.open_plot_session(dict(recording, cache_dir=str(tmp_path / "cache")))
    try:
        key = "ch1/Twin/State"
        session.add_signals([key])
        choices = state_annotations.available_inputs(session, [])
        dlg = state_annotations.StateAnnotationDialog(session, choices, AnnotationStore(), selected_key=key)
        row = dlg.rows[0]
        row.op.setCurrentIndex(row.op.findData("in"))
        assert "Two" in row.tags.choice[4]
        row.tags.set_values(["Zero", "Two"])
        assert session.state_ranges(json.dumps(dlg.root.condition())) == [(0., .75)]
        row.op.setCurrentIndex(row.op.findData("notin"))
        assert session.state_ranges(json.dumps(dlg.root.condition())) == [(.75, 1.)]
        dlg.close()
    finally:
        session.close()
