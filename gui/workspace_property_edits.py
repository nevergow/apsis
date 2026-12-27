"""Stage edits without mutating the live view until Apply."""
from __future__ import annotations

import math
import time
from typing import Any
from PySide6.QtWidgets import QComboBox, QDialog

try:
    import icons as ui_icons, theme_tokens
    from plot_dialogs import CurveColorPickerDialog, ReferenceLineDialog
    from plot_format import ReferenceLine, _color_dot_icon
    from workspace_property_widgets import (
        _t,
        MIXED_TOKEN,
        WIDTH_CHOICES,
        PEN_CHOICES,
        INTERP_CHOICES,
        OutlierDetailDialog,
    )
except ImportError:
    from gui import icons as ui_icons, theme_tokens
    from gui.plot_dialogs import CurveColorPickerDialog, ReferenceLineDialog
    from gui.plot_format import ReferenceLine, _color_dot_icon
    from gui.workspace_property_widgets import (
        _t,
        MIXED_TOKEN,
        WIDTH_CHOICES,
        PEN_CHOICES,
        INTERP_CHOICES,
        OutlierDetailDialog,
    )


class PropertyEdits:
    def _set_curve_field(self, keys: list[str], field: str, value: Any) -> None:
        self._clear_error()
        if field in ("y_mode", "y_min", "y_max"):
            affected = [aid for aid, rec in self._axis_draft.items()
                        if aid != "__xy_y__" and set(keys).intersection(rec["keys"])]
            if not affected:
                self._show_error(_t("请在坐标轴页设置当前视图的范围。", "Set the range on the Axes page."))
                return
            self._set_axis_field(affected, "mode" if field == "y_mode" else field, value)
            return
        self.tbl_curves.setSortingEnabled(False)
        try:
            for k in keys:
                rec = self._curve_draft.get(k)
                orig = self._curve_orig.get(k)
                if rec is None or orig is None:
                    continue
                rec[field] = value
                if rec[field] == orig[field]:
                    self._curve_dirty[k].discard(field)
                else:
                    self._curve_dirty[k].add(field)
                r = self._row_for_curve_key(k)
                if r >= 0:
                    self._write_curve_row(r, k, rec)
        finally:
            self.tbl_curves.setSortingEnabled(True)
        if field == "unit":
            for aid, axis in self._axis_draft.items():
                axis["unit"] = " / ".join(dict.fromkeys(
                    self._curve_draft[k]["unit"] for k in axis["keys"] if self._curve_draft[k]["unit"]))
            self._populate_axes_table()
            self._populate_refs_table()
        self._select_curve_keys(keys)
        self._sync_batch_bar()
        self._refresh_footer_status()

    def _on_curve_cell_clicked(self, row: int, col: int) -> None:
        if self._guard:
            return
        if col == 1:  # 显示切换
            targets = self._target_curve_keys_for_row(row)
            if not targets:
                return
            k0 = self.curve_key_at_row(row)
            new_vis = not bool(self._curve_draft[k0]["visible"])
            self._set_curve_field(targets, "visible", new_vis)

    def _on_curve_cell_double_clicked(self, row: int, col: int) -> None:
        if self._guard:
            return
        targets = self._target_curve_keys_for_row(row)
        if not targets:
            return
        k0 = self.curve_key_at_row(row)
        rec0 = self._curve_draft[k0]
        if col == 2:
            chosen = CurveColorPickerDialog.pick_color(
                rec0["color"],
                palette_id=self.plot.palette_id(),
                title=_t("选择曲线颜色", "Choose curve color"),
                parent=self,
            )
            if chosen is not None and chosen.isValid():
                self._set_curve_field(targets, "color", chosen.name().upper())
        elif col == 12:
            dlg = OutlierDetailDialog(rec0["display"], rec0["outlier"], parent=self)
            try:
                if dlg.exec() == QDialog.DialogCode.Accepted:
                    spec = dlg.result_spec()
                    self._set_curve_field(targets, "outlier", dict(spec) if isinstance(spec, dict) else None)
            finally:
                dlg.deleteLater()

    def _on_curve_cell_committed(self, row: int, col: int, val: Any) -> None:
        targets = self._target_curve_keys_for_row(row)
        if not targets:
            return
        if col == 3:
            try:
                num = float(str(val).replace("px", "").strip())
            except ValueError:
                return self._show_error(_t("线宽必须为 0.5–6 px 之间的数值。", "Line width must be between 0.5 and 6 px."))
            if not (0.5 <= num <= 6.0):
                return self._show_error(_t("线宽超出有效范围（0.5–6 px）。", "Line width out of range (0.5–6 px)."))
            self._set_curve_field(targets, "line_width", round(num, 2))
        elif col == 4 and val in ("solid", "dash", "dot", "dashdot"):
            self._set_curve_field(targets, "pen_style", str(val))
        elif col == 5 and val in ("line", "step", "scatter"):
            self._set_curve_field(targets, "line_style", str(val))
        elif col == 6:
            self._set_curve_field(targets, "unit", str(val or "").strip())
        elif col == 7:
            self._set_curve_field(targets, "decimals", None if val is None else int(val))
        elif col == 8:
            g = str(val or "").strip()
            if g in (_t("独立", "Independent"), "—"):
                g = ""
            self._set_curve_field(targets, "group", g)
        elif col == 9 and val in ("auto", "manual"):
            self._set_curve_field(targets, "y_mode", str(val))
        elif col in (10, 11):
            try:
                num = float(str(val))
                if not math.isfinite(num):
                    raise ValueError
            except ValueError:
                return self._show_error(_t("Y 轴上下限请输入有限数值。", "Enter a finite number for Y range."))
            field = "y_min" if col == 10 else "y_max"
            self._set_curve_field(targets, field, num)
            self._set_curve_field(targets, "y_mode", "manual")

    def _sync_batch_bar(self) -> None:
        if self._guard:
            return
        self._batch_guard = True
        try:
            keys = self.selected_curve_keys()
            n = len(keys)
            enabled = n > 0
            for w in (
                self.combo_batch_vis,
                self.btn_batch_color,
                self.combo_batch_width,
                self.combo_batch_pen,
                self.combo_batch_interp,
                self.combo_batch_group,
                self.btn_batch_group_apply,
            ):
                w.setEnabled(enabled)
            self.lbl_batch_sel.setText(
                _t(f"已选 {n} 行", f"{n} selected") if n else _t("选择行以批量编辑", "Select rows to batch edit")
            )
            self.batch_bar.setVisible(enabled)
            if not keys:
                for cb in (self.combo_batch_vis, self.combo_batch_width, self.combo_batch_pen, self.combo_batch_interp):
                    cb.clear()
                self.combo_batch_group.clear()
                self.btn_batch_color.setText(_t("颜色…", "Color…"))
                return

            def _populate_mixed(cb: QComboBox, field: str, choices: list[tuple[str, Any]]) -> None:
                cb.clear()
                vals = {self._curve_draft[k][field] for k in keys}
                if len(vals) > 1:
                    cb.addItem(_t("不同", "Mixed"), MIXED_TOKEN)
                for lbl, data in choices:
                    cb.addItem(lbl, data)
                if len(vals) == 1:
                    only = next(iter(vals))
                    idx = cb.findData(only)
                    if idx < 0:
                        cb.insertItem(0, str(only), only)
                        idx = 0
                    cb.setCurrentIndex(idx)
                else:
                    cb.setCurrentIndex(0)

            _populate_mixed(
                self.combo_batch_vis,
                "visible",
                [(_t("显示", "Shown"), True), (_t("隐藏", "Hidden"), False)],
            )
            _populate_mixed(
                self.combo_batch_width,
                "line_width",
                [(f"{w:g} px", float(w)) for w in WIDTH_CHOICES],
            )
            _populate_mixed(
                self.combo_batch_pen,
                "pen_style",
                [(_t(zh, en), code) for code, zh, en in PEN_CHOICES],
            )
            _populate_mixed(
                self.combo_batch_interp,
                "line_style",
                [(_t(zh, en), code) for code, zh, en in INTERP_CHOICES],
            )
            colors = {self._curve_draft[k]["color"] for k in keys}
            if len(colors) == 1:
                c_only = next(iter(colors))
                self.btn_batch_color.setIcon(_color_dot_icon(c_only, 10))
                self.btn_batch_color.setText(c_only)
            else:
                self.btn_batch_color.setIcon(ui_icons.icon("sliders-h", size=12))
                self.btn_batch_color.setText(_t("颜色：不同", "Color: Mixed"))

            self.combo_batch_group.clear()
            grps = {self._curve_draft[k]["group"] for k in keys}
            if len(grps) > 1:
                self.combo_batch_group.addItem(_t("不同", "Mixed"), MIXED_TOKEN)
            self.combo_batch_group.addItem(_t("独立", "Independent"), "")
            for g in self.known_group_names():
                self.combo_batch_group.addItem(g, g)
            if len(grps) == 1:
                only_g = next(iter(grps))
                idx = self.combo_batch_group.findData(only_g)
                if idx >= 0:
                    self.combo_batch_group.setCurrentIndex(idx)
            else:
                self.combo_batch_group.setCurrentIndex(0)
        finally:
            self._batch_guard = False
        self._refresh_footer_status()

    def _on_batch_vis_activated(self, idx: int) -> None:
        if self._batch_guard:
            return
        data = self.combo_batch_vis.itemData(idx)
        if data != MIXED_TOKEN and self.selected_curve_keys():
            self._set_curve_field(self.selected_curve_keys(), "visible", bool(data))

    def _on_batch_width_activated(self, idx: int) -> None:
        if self._batch_guard:
            return
        data = self.combo_batch_width.itemData(idx)
        if data != MIXED_TOKEN and self.selected_curve_keys():
            self._set_curve_field(self.selected_curve_keys(), "line_width", float(data))

    def _on_batch_pen_activated(self, idx: int) -> None:
        if self._batch_guard:
            return
        data = self.combo_batch_pen.itemData(idx)
        if data != MIXED_TOKEN and self.selected_curve_keys():
            self._set_curve_field(self.selected_curve_keys(), "pen_style", str(data))

    def _on_batch_interp_activated(self, idx: int) -> None:
        if self._batch_guard:
            return
        data = self.combo_batch_interp.itemData(idx)
        if data != MIXED_TOKEN and self.selected_curve_keys():
            self._set_curve_field(self.selected_curve_keys(), "line_style", str(data))

    def _on_batch_color_clicked(self) -> None:
        keys = self.selected_curve_keys()
        if not keys:
            return
        chosen = CurveColorPickerDialog.pick_color(
            self._curve_draft[keys[0]]["color"],
            palette_id=self.plot.palette_id(),
            title=_t("批量设置曲线颜色", "Batch curve color"),
            parent=self,
        )
        if chosen is not None and chosen.isValid():
            self._set_curve_field(keys, "color", chosen.name().upper())

    def _on_batch_group_clicked(self) -> None:
        keys = self.selected_curve_keys()
        if not keys:
            return
        txt = self.combo_batch_group.currentText().strip()
        if txt in (_t("不同", "Mixed"),):
            return
        g = "" if txt in (_t("独立", "Independent"), "") else txt
        self._set_curve_field(keys, "group", g)

    # ----------------------------------------------------------- Axis Edits --
    def _set_axis_field(self, aids: list[str], field: str, value: Any) -> None:
        self._clear_error()
        self.tbl_axes.setSortingEnabled(False)
        self.tbl_curves.setSortingEnabled(False)
        try:
            for aid in aids:
                rec = self._axis_draft.get(aid)
                orig = self._axis_orig.get(aid)
                if rec is None or orig is None:
                    continue
                rec[field] = value
                if rec[field] == orig[field]:
                    self._axis_dirty[aid].discard(field)
                else:
                    self._axis_dirty[aid].add(field)
                if field in ("mode", "y_min", "y_max") and aid != "__xy_y__":
                    for key in rec["keys"]:
                        curve = self._curve_draft[key]
                        curve["y_mode" if field == "mode" else field] = value
                        self._write_curve_row(self._row_for_curve_key(key), key, curve)
                r = self._row_for_axis_id(aid)
                if r >= 0:
                    self._write_axis_row(r, aid, rec)
        finally:
            self.tbl_axes.setSortingEnabled(True)
            self.tbl_curves.setSortingEnabled(True)
        self._refresh_footer_status()

    def _on_axis_cell_committed(self, row: int, col: int, val: Any) -> None:
        targets = self._target_axis_ids_for_row(row)
        if not targets:
            return
        if col == 0:
            aid = self.axis_id_at_row(row)
            nm = str(val or "").strip()
            if not nm:
                return self._show_error(_t("共轴组名称不能为空。", "Co-axis group name cannot be empty."))
            self._set_axis_field([aid], "name", nm)
        elif col == 3 and val in ("auto", "manual"):
            self._set_axis_field(targets, "mode", str(val))
        elif col in (4, 5):
            try:
                num = float(str(val))
                if not math.isfinite(num):
                    raise ValueError
            except ValueError:
                return self._show_error(_t("坐标轴上下限必须为有限数值。", "Axis bounds must be finite numbers."))
            field = "y_min" if col == 4 else "y_max"
            self._set_axis_field(targets, field, num)
            self._set_axis_field(targets, "mode", "manual")

    def _on_axis_cell_clicked(self, row: int, col: int) -> None:
        if col == 6:
            aid = self.axis_id_at_row(row)
            if aid:
                self._fit_axis_ids_to_visible([aid])

    def _visible_axes(self) -> list[str]:
        return [self.axis_id_at_row(r) for r in range(self.tbl_axes.rowCount())
                if not self.tbl_axes.isRowHidden(r)]

    def _on_axes_set_auto(self) -> None:
        aids = self.selected_axis_ids() or self._visible_axes()
        self._set_axis_field(aids, "mode", "auto")

    def _on_axes_fit_visible(self) -> None:
        aids = self.selected_axis_ids() or self._visible_axes()
        self._fit_axis_ids_to_visible(aids)

    def _fit_axis_ids_to_visible(self, aids: list[str]) -> None:
        for aid in aids:
            rec = self._axis_draft.get(aid)
            if rec is None:
                continue
            keys = [k for k in rec.get("keys", []) if k in self.canvas.keys()]
            if not keys:
                continue
            if aid == "__xy_y__":
                self._set_axis_field([aid], "mode", "auto")
                continue
            span = self.canvas._cache_span(keys)  # noqa: SLF001
            if span is None:
                rngs = [self.canvas.effective_y_range(k) for k in keys]
                span = (min(x[0] for x in rngs), max(x[1] for x in rngs))
            lo, hi = float(span[0]), float(span[1])
            if hi <= lo:
                hi = lo + 1.0
            self._set_axis_field([aid], "y_min", lo)
            self._set_axis_field([aid], "y_max", hi)
            self._set_axis_field([aid], "mode", "manual")

    # ---------------------------------------------------- Ref Line Edits --
    def _set_ref_field(self, lids: list[str], field: str, value: Any) -> None:
        self._clear_error()
        self.tbl_refs.setSortingEnabled(False)
        try:
            for lid in lids:
                rec = self._ref_draft.get(lid)
                if rec is None:
                    continue
                rec[field] = value
                orig = self._ref_orig.get(lid)
                if orig is not None and rec[field] == orig[field]:
                    self._ref_dirty[lid].discard(field)
                else:
                    self._ref_dirty.setdefault(lid, set()).add(field)
                r = self._row_for_ref_id(lid)
                if r >= 0:
                    self._write_ref_row(r, lid, rec)
        finally:
            self.tbl_refs.setSortingEnabled(True)
        self._refresh_footer_status()

    def _on_ref_cell_clicked(self, row: int, col: int) -> None:
        if self._guard:
            return
        if col == 6:
            targets = self._target_ref_ids_for_row(row)
            if not targets:
                return
            lid0 = self.ref_id_at_row(row)
            self._set_ref_field(targets, "visible", not bool(self._ref_draft[lid0]["visible"]))

    def _on_ref_cell_double_clicked(self, row: int, col: int) -> None:
        if self._guard or col != 3:
            return
        targets = self._target_ref_ids_for_row(row)
        if not targets:
            return
        lid0 = self.ref_id_at_row(row)
        chosen = CurveColorPickerDialog.pick_color(
            self._ref_draft[lid0]["color"],
            palette_id=self.plot.palette_id(),
            title=_t("选择参考线颜色", "Choose reference line color"),
            parent=self,
        )
        if chosen is not None and chosen.isValid():
            self._set_ref_field(targets, "color", chosen.name().upper())

    def _on_ref_cell_committed(self, row: int, col: int, val: Any) -> None:
        targets = self._target_ref_ids_for_row(row)
        if not targets:
            return
        if col == 0:
            self._set_ref_field(targets, "target_key", str(val or ""))
        elif col == 1:
            try:
                num = float(str(val))
                if not math.isfinite(num):
                    raise ValueError
            except ValueError:
                return self._show_error(_t("参考线位置必须为有限数值。", "Reference line position must be finite."))
            self._set_ref_field(targets, "value", num)
        elif col == 2:
            self._set_ref_field(targets, "label", str(val or "").strip())
        elif col == 4 and val in ("solid", "dash", "dot", "dashdot"):
            self._set_ref_field(targets, "pen_style", str(val))
        elif col == 5:
            try:
                num = float(str(val).replace("px", "").strip())
            except ValueError:
                return self._show_error(_t("参考线线宽无效。", "Invalid reference line width."))
            if not (0.5 <= num <= 6.0):
                return self._show_error(_t("参考线线宽需在 0.5–6 px 之间。", "Line width must be 0.5–6 px."))
            self._set_ref_field(targets, "width", round(num, 2))

    def _on_ref_add_clicked(self) -> None:
        self._clear_error()
        default_key = next(iter(self._curve_draft), "")
        y0 = 0.0
        if default_key and default_key in self.canvas.keys():
            lo, hi = self.canvas.effective_y_range(default_key)
            y0 = round((lo + hi) * 0.5, 4)
        lid = f"ref_{int(time.time() * 1000)}_{len(self._ref_draft) + 1}"
        rec = {
            "id": lid,
            "target_key": default_key,
            "value": y0,
            "label": "",
            "color": str(theme_tokens.current().error).upper(),
            "pen_style": "dash",
            "width": 1.4,
            "visible": True,
            "axis": "y",
        }
        self._ref_draft[lid] = rec
        self._ref_dirty[lid] = {"new"}
        self._ref_added.append(lid)
        self.edit_search.clear()
        self._populate_refs_table()
        self._sync_nav_counts()
        r = self._row_for_ref_id(lid)
        if r >= 0:
            self.tbl_refs.selectRow(r)
        self._refresh_footer_status()

    def _on_ref_dialog_edit_clicked(self) -> None:
        lids = self.selected_ref_ids()
        if not lids:
            return
        lid = lids[0]
        rec = self._ref_draft[lid]
        existing = ReferenceLine(
            id=lid,
            target_key=rec["target_key"],
            value=rec["value"],
            label=rec["label"],
            color=rec["color"],
            pen_style=rec["pen_style"],
            width=rec["width"],
            visible=rec["visible"],
            axis=rec["axis"],
        )
        items = [
            {"key": k, "name": d["display"], "unit": d["unit"], "color": d["color"]}
            for k, d in self._curve_draft.items()
        ]
        dlg = ReferenceLineDialog(
            items,
            existing=existing,
            allow_x_axis=(self.plot.x_mode() == "xy"),
            parent=self,
        )
        try:
            if dlg.exec() == QDialog.DialogCode.Accepted:
                ln = dlg.result_line()
                for f, v in (
                    ("target_key", ln.target_key),
                    ("value", float(ln.value)),
                    ("label", ln.label),
                    ("color", str(ln.color).upper()),
                    ("pen_style", ln.pen_style),
                    ("width", float(ln.width)),
                    ("axis", ln.axis),
                ):
                    self._set_ref_field([lid], f, v)
        finally:
            dlg.deleteLater()

    def _on_ref_remove_clicked(self) -> None:
        lids = self.selected_ref_ids()
        if not lids:
            return
        for lid in lids:
            if lid in self._ref_added:
                self._ref_added.remove(lid)
                self._ref_draft.pop(lid, None)
                self._ref_dirty.pop(lid, None)
            else:
                self._ref_deleted.add(lid)
        self._populate_refs_table()
        self._sync_nav_counts()
        self._refresh_footer_status()
