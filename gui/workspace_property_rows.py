"""Display, selection and filtering by stable property identity."""
from __future__ import annotations

from typing import Any
from PySide6.QtCore import QItemSelection, QItemSelectionModel, Qt
from PySide6.QtGui import QColor

try:
    import theme_tokens
    from plot_format import _color_dot_icon, _fmt_num
    from workspace_property_widgets import (
        _t,
        RAW_ROLE,
        _pen_label,
        _interp_label,
        _outlier_summary,
        _PropertyItem,
    )
except ImportError:
    from gui import theme_tokens
    from gui.plot_format import _color_dot_icon, _fmt_num
    from gui.workspace_property_widgets import (
        _t,
        RAW_ROLE,
        _pen_label,
        _interp_label,
        _outlier_summary,
        _PropertyItem,
    )


class PropertyRows:
    def known_group_names(self) -> list[str]:
        names = set(self.canvas.axis_groups().keys())
        for rec in self._curve_draft.values():
            g = str(rec.get("group") or "").strip()
            if g:
                names.add(g)
        return sorted(names)

    def ref_target_choices(self) -> list[tuple[str, str]]:
        choices: list[tuple[str, str]] = []
        for k, rec in self._curve_draft.items():
            u = str(rec.get("unit") or "").strip()
            lbl = f"{rec['display']} [{u}]" if u else str(rec["display"])
            choices.append((k, lbl))
        choices.append(("", _t("全部窗口（全局）", "All lanes (global)")))
        return choices

    def _populate_all_tables(self) -> None:
        self._populate_curves_table()
        self._populate_axes_table()
        self._populate_refs_table()
        self._sync_nav_counts()
        self._apply_table_filter(self.edit_search.text())

    def _sync_nav_counts(self) -> None:
        n_c = len(self._curve_draft)
        n_a = len(self._axis_draft)
        n_r = sum(1 for lid in self._ref_draft if lid not in self._ref_deleted)
        labels = (
            _t(f"曲线  ({n_c})", f"Curves  ({n_c})"),
            _t(f"坐标轴  ({n_a})", f"Axes  ({n_a})"),
            _t(f"参考线  ({n_r})", f"Ref lines  ({n_r})"),
        )
        for i, txt in enumerate(labels):
            it = self.nav_list.item(i)
            if it is not None:
                it.setText(txt)

    def _populate_curves_table(self) -> None:
        tbl = self.tbl_curves
        selected = set(self.selected_curve_keys(include_hidden=True))
        self._guard = True
        tbl.setSortingEnabled(False)
        try:
            tbl.setRowCount(len(self._curve_draft))
            for r, (k, rec) in enumerate(self._curve_draft.items()):
                self._write_curve_row(r, k, rec)
                if k in selected:
                    tbl.selectRow(r)
            tbl.setColumnWidth(0, 245)
            tbl.setColumnWidth(1, 62)
            tbl.setColumnWidth(2, 108)
            tbl.setColumnWidth(3, 66)
            tbl.setColumnWidth(4, 72)
            tbl.setColumnWidth(5, 76)
            tbl.setColumnWidth(6, 62)
            tbl.setColumnWidth(7, 58)
            tbl.setColumnWidth(8, 92)
            tbl.setColumnWidth(9, 66)
            tbl.setColumnWidth(10, 78)
            tbl.setColumnWidth(11, 78)
        finally:
            tbl.setSortingEnabled(True)
            self._guard = False

    def _write_curve_row(self, row: int, key: str, rec: dict[str, Any]) -> None:
        tbl = self.tbl_curves
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        center = Qt.AlignmentFlag.AlignCenter

        id_it = _PropertyItem(str(rec["display"]), str(rec["display"]).lower())
        id_it.setData(Qt.ItemDataRole.UserRole, key)
        id_it.setIcon(_color_dot_icon(rec["color"], 10))
        id_it.setToolTip(f"{rec['display']}\nKey: {key}")
        id_it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        tbl.setItem(row, 0, id_it)

        vis = bool(rec["visible"])
        vis_it = _PropertyItem(_t("显示", "Shown") if vis else _t("隐藏", "Hidden"), 1 if vis else 0)
        vis_it.setTextAlignment(center)
        vis_it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        tbl.setItem(row, 1, vis_it)

        col_it = _PropertyItem(rec["color"], rec["color"])
        col_it.setIcon(_color_dot_icon(rec["color"], 11))
        col_it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        col_it.setToolTip(_t("单击选择颜色", "Click to pick color"))
        tbl.setItem(row, 2, col_it)

        lw = float(rec["line_width"])
        lw_it = _PropertyItem(f"{lw:g} px", lw)
        lw_it.setData(RAW_ROLE, lw)
        lw_it.setTextAlignment(right)
        tbl.setItem(row, 3, lw_it)

        ps = str(rec["pen_style"])
        ps_it = _PropertyItem(_pen_label(ps), ps)
        ps_it.setData(RAW_ROLE, ps)
        tbl.setItem(row, 4, ps_it)

        ls = str(rec["line_style"])
        ls_it = _PropertyItem(_interp_label(ls), ls)
        ls_it.setData(RAW_ROLE, ls)
        tbl.setItem(row, 5, ls_it)

        u = str(rec["unit"] or "")
        u_it = _PropertyItem(u or "—", u)
        u_it.setData(RAW_ROLE, u)
        tbl.setItem(row, 6, u_it)

        dec = rec["decimals"]
        dec_txt = _t("自动", "Auto") if dec is None else str(int(dec))
        dec_it = _PropertyItem(dec_txt, -1 if dec is None else int(dec))
        dec_it.setData(RAW_ROLE, dec)
        dec_it.setTextAlignment(center)
        tbl.setItem(row, 7, dec_it)

        grp = str(rec["group"] or "")
        grp_it = _PropertyItem(grp if grp else _t("独立", "Independent"), grp)
        grp_it.setData(RAW_ROLE, grp)
        tbl.setItem(row, 8, grp_it)

        ym = str(rec["y_mode"])
        ym_it = _PropertyItem(_t("手动", "Manual") if ym == "manual" else _t("自动", "Auto"), ym)
        ym_it.setData(RAW_ROLE, ym)
        ym_it.setTextAlignment(center)
        tbl.setItem(row, 9, ym_it)

        ylo = float(rec["y_min"])
        ylo_s = _fmt_num(ylo, 5)
        ylo_it = _PropertyItem(ylo_s, ylo)
        ylo_it.setData(RAW_ROLE, ylo)
        ylo_it.setTextAlignment(right)
        tbl.setItem(row, 10, ylo_it)

        yhi = float(rec["y_max"])
        yhi_s = _fmt_num(yhi, 5)
        yhi_it = _PropertyItem(yhi_s, yhi)
        yhi_it.setData(RAW_ROLE, yhi)
        yhi_it.setTextAlignment(right)
        tbl.setItem(row, 11, yhi_it)

        if self.plot.x_mode() == "xy" or key not in self._range_keys:
            for col in (9, 10, 11):
                cell = tbl.item(row, col)
                cell.setFlags(Qt.ItemFlag.ItemIsSelectable)
                cell.setText("—")
        out_it = _PropertyItem(_outlier_summary(rec["outlier"]))
        out_it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        out_it.setToolTip(_t("单击配置异常值过滤详情", "Click to configure outlier filtering"))
        tbl.setItem(row, 12, out_it)

    def _populate_axes_table(self) -> None:
        tbl = self.tbl_axes
        self._guard = True
        tbl.setSortingEnabled(False)
        try:
            tbl.setRowCount(len(self._axis_draft))
            for r, (aid, rec) in enumerate(self._axis_draft.items()):
                self._write_axis_row(r, aid, rec)
            tbl.setColumnWidth(0, 170)
            tbl.setColumnWidth(1, 250)
            tbl.setColumnWidth(2, 70)
            tbl.setColumnWidth(3, 82)
            tbl.setColumnWidth(4, 96)
            tbl.setColumnWidth(5, 96)
        finally:
            tbl.setSortingEnabled(True)
            self._guard = False

    def _write_axis_row(self, row: int, aid: str, rec: dict[str, Any]) -> None:
        tbl = self.tbl_axes
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        center = Qt.AlignmentFlag.AlignCenter
        is_coaxis = aid.startswith("coaxis:")

        nm_it = _PropertyItem(str(rec["name"]), str(rec["name"]).lower())
        nm_it.setData(Qt.ItemDataRole.UserRole, aid)
        nm_it.setData(RAW_ROLE, str(rec["name"]))
        if not is_coaxis:
            nm_it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        else:
            nm_it.setToolTip(_t("共轴组（单击可重命名）", "Co-axis group (click to rename)"))
        tbl.setItem(row, 0, nm_it)

        mem_it = _PropertyItem(str(rec["members_text"]))
        mem_it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        mem_it.setToolTip(str(rec["members_text"]))
        tbl.setItem(row, 1, mem_it)

        u_it = _PropertyItem(str(rec["unit"] or "—"))
        u_it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        tbl.setItem(row, 2, u_it)

        md = str(rec["mode"])
        md_it = _PropertyItem(_t("手动", "Manual") if md == "manual" else _t("自动", "Auto"), md)
        md_it.setData(RAW_ROLE, md)
        md_it.setTextAlignment(center)
        tbl.setItem(row, 3, md_it)

        ylo = float(rec["y_min"])
        ylo_s = _fmt_num(ylo, 5)
        ylo_it = _PropertyItem(ylo_s, ylo)
        ylo_it.setData(RAW_ROLE, ylo)
        ylo_it.setTextAlignment(right)
        tbl.setItem(row, 4, ylo_it)

        yhi = float(rec["y_max"])
        yhi_s = _fmt_num(yhi, 5)
        yhi_it = _PropertyItem(yhi_s, yhi)
        yhi_it.setData(RAW_ROLE, yhi)
        yhi_it.setTextAlignment(right)
        tbl.setItem(row, 5, yhi_it)

        act_it = _PropertyItem(_t("适配视窗", "Fit visible"))
        act_it.setTextAlignment(center)
        act_it.setForeground(QColor(theme_tokens.current().accent))
        act_it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        tbl.setItem(row, 6, act_it)

    def _populate_refs_table(self) -> None:
        tbl = self.tbl_refs
        active_refs = [(lid, rec) for lid, rec in self._ref_draft.items() if lid not in self._ref_deleted]
        self._guard = True
        tbl.setSortingEnabled(False)
        try:
            tbl.setRowCount(len(active_refs))
            for r, (lid, rec) in enumerate(active_refs):
                self._write_ref_row(r, lid, rec)
            tbl.setColumnWidth(0, 270)
            tbl.setColumnWidth(1, 96)
            tbl.setColumnWidth(2, 160)
            tbl.setColumnWidth(3, 110)
            tbl.setColumnWidth(4, 84)
            tbl.setColumnWidth(5, 76)
        finally:
            tbl.setSortingEnabled(True)
            self._guard = False

    def _write_ref_row(self, row: int, lid: str, rec: dict[str, Any]) -> None:
        tbl = self.tbl_refs
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        center = Qt.AlignmentFlag.AlignCenter
        target_map = dict(self.ref_target_choices())
        tk = str(rec["target_key"] or "")
        tlbl = target_map.get(tk, tk or _t("全部窗口（全局）", "All lanes (global)"))

        t_it = _PropertyItem(tlbl, tlbl.lower())
        t_it.setData(Qt.ItemDataRole.UserRole, lid)
        t_it.setData(RAW_ROLE, tk)
        tbl.setItem(row, 0, t_it)

        v = float(rec["value"])
        vs = _fmt_num(v, 6)
        v_it = _PropertyItem(vs, v)
        v_it.setData(RAW_ROLE, v)
        v_it.setTextAlignment(right)
        tbl.setItem(row, 1, v_it)

        lb = str(rec["label"] or "")
        lb_it = _PropertyItem(lb, lb.lower())
        lb_it.setData(RAW_ROLE, lb)
        tbl.setItem(row, 2, lb_it)

        col = str(rec["color"])
        c_it = _PropertyItem(col, col)
        c_it.setIcon(_color_dot_icon(col, 11))
        c_it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        tbl.setItem(row, 3, c_it)

        ps = str(rec["pen_style"])
        ps_it = _PropertyItem(_pen_label(ps), ps)
        ps_it.setData(RAW_ROLE, ps)
        tbl.setItem(row, 4, ps_it)

        w = float(rec["width"])
        w_it = _PropertyItem(f"{w:g} px", w)
        w_it.setData(RAW_ROLE, w)
        w_it.setTextAlignment(right)
        tbl.setItem(row, 5, w_it)

        vis = bool(rec["visible"])
        vis_it = _PropertyItem(_t("显示", "Shown") if vis else _t("隐藏", "Hidden"), 1 if vis else 0)
        vis_it.setTextAlignment(center)
        vis_it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        tbl.setItem(row, 6, vis_it)

    # ------------------------------------------------- Helpers & Selection --
    def curve_key_at_row(self, row: int) -> str:
        it = self.tbl_curves.item(row, 0)
        return str(it.data(Qt.ItemDataRole.UserRole) or "") if it is not None else ""

    def axis_id_at_row(self, row: int) -> str:
        it = self.tbl_axes.item(row, 0)
        return str(it.data(Qt.ItemDataRole.UserRole) or "") if it is not None else ""

    def ref_id_at_row(self, row: int) -> str:
        it = self.tbl_refs.item(row, 0)
        return str(it.data(Qt.ItemDataRole.UserRole) or "") if it is not None else ""

    def _row_for_curve_key(self, key: str) -> int:
        for r in range(self.tbl_curves.rowCount()):
            if self.curve_key_at_row(r) == key:
                return r
        return -1

    def _row_for_axis_id(self, aid: str) -> int:
        for r in range(self.tbl_axes.rowCount()):
            if self.axis_id_at_row(r) == aid:
                return r
        return -1

    def _row_for_ref_id(self, lid: str) -> int:
        for r in range(self.tbl_refs.rowCount()):
            if self.ref_id_at_row(r) == lid:
                return r
        return -1

    def selected_curve_keys(self, *, include_hidden: bool = False) -> list[str]:
        rows = sorted({idx.row() for idx in self.tbl_curves.selectionModel().selectedRows()})
        keys: list[str] = []
        for r in rows:
            if not include_hidden and self.tbl_curves.isRowHidden(r):
                continue
            k = self.curve_key_at_row(r)
            if k:
                keys.append(k)
        return keys

    def selected_axis_ids(self) -> list[str]:
        rows = sorted({idx.row() for idx in self.tbl_axes.selectionModel().selectedRows()})
        return [
            self.axis_id_at_row(r)
            for r in rows
            if not self.tbl_axes.isRowHidden(r) and self.axis_id_at_row(r)
        ]

    def selected_ref_ids(self) -> list[str]:
        rows = sorted({idx.row() for idx in self.tbl_refs.selectionModel().selectedRows()})
        return [
            self.ref_id_at_row(r)
            for r in rows
            if not self.tbl_refs.isRowHidden(r) and self.ref_id_at_row(r)
        ]

    def _select_curve_keys(self, keys: list[str]) -> None:
        want = set(keys)
        selection = QItemSelection()
        model = self.tbl_curves.model()
        first_row = -1
        for r in range(self.tbl_curves.rowCount()):
            if self.curve_key_at_row(r) in want:
                selection.select(model.index(r, 0), model.index(r, self.tbl_curves.columnCount() - 1))
                if first_row < 0:
                    first_row = r
        self.tbl_curves.selectionModel().select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        if first_row >= 0 and not self.tbl_curves.isVisible():
            self.tbl_curves.scrollToItem(self.tbl_curves.item(first_row, 0))

    def _select_axis_id(self, aid: str) -> None:
        r = self._row_for_axis_id(aid)
        if r >= 0:
            self.tbl_axes.selectRow(r)
            self.tbl_axes.scrollToItem(self.tbl_axes.item(r, 0))

    def _target_curve_keys_for_row(self, row: int) -> list[str]:
        k = self.curve_key_at_row(row)
        sel = self.selected_curve_keys()
        if k and k in sel and len(sel) >= 2:
            return sel
        return [k] if k else []

    def _target_axis_ids_for_row(self, row: int) -> list[str]:
        aid = self.axis_id_at_row(row)
        sel = self.selected_axis_ids()
        if aid and aid in sel and len(sel) >= 2:
            return sel
        return [aid] if aid else []

    def _target_ref_ids_for_row(self, row: int) -> list[str]:
        lid = self.ref_id_at_row(row)
        sel = self.selected_ref_ids()
        if lid and lid in sel and len(sel) >= 2:
            return sel
        return [lid] if lid else []

    # ---------------------------------------------- Filtering & Navigation --
    def _on_category_changed(self, idx: int) -> None:
        if 0 <= idx < self.stack.count():
            self.stack.setCurrentIndex(idx)
            self._apply_table_filter(self.edit_search.text())
            self._refresh_footer_status()

    def _apply_table_filter(self, raw_query: str) -> None:
        toolbar = self.stack.currentIndex() == 3
        self.edit_search.setVisible(not toolbar)
        if toolbar:
            return
        tbl = (self.tbl_curves, self.tbl_axes, self.tbl_refs)[max(0, self.stack.currentIndex())]
        tbl.filter_rows(raw_query)
        self._sync_batch_bar()
        self._refresh_footer_status()
