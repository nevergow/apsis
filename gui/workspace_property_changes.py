"""Snapshot, validate and commit changes to the current plot view."""
from __future__ import annotations

import math
from typing import Any
from collections import Counter

try:
    import theme_tokens
    from plot_format import ReferenceLine, _fmt_num
    from workspace_property_widgets import _t
except ImportError:
    from gui import theme_tokens
    from gui.plot_format import ReferenceLine, _fmt_num
    from gui.workspace_property_widgets import _t


class PropertyChanges:
    def _all_view_signal_keys(self) -> list[str]:
        return list(self.canvas.keys())

    def _signal_identity_parts(self, key: str, dup_names: set[str]) -> tuple[str, str]:
        meta = self.canvas._signal_meta.get(key) or {}  # noqa: SLF001
        name = str(meta.get("signal") or meta.get("name") or key)
        ch = meta.get("channel")
        msg = str(meta.get("message") or "").strip()
        src_path = str(meta.get("source_path") or "").strip()
        ctx_parts: list[str] = []
        if ch is not None:
            ctx_parts.append(f"Ch{ch}")
        if msg:
            ctx_parts.append(msg)
        elif src_path:
            ctx_parts.append(src_path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1])
        ctx = " · ".join(ctx_parts) if ctx_parts else ""
        if name in dup_names and ctx:
            display = f"{name}  ({ctx})"
        elif ctx:
            display = f"{name}  ·  {ctx}"
        else:
            display = name
        return name, display

    def _load_snapshots(self) -> None:
        self._curve_orig.clear()
        self._curve_draft.clear()
        self._curve_dirty.clear()
        keys = self._all_view_signal_keys()
        vis_set = set(self.plot.visible_keys())
        active_set = set(self.canvas.keys())
        names_list: list[str] = []
        for k in keys:
            meta = self.canvas._signal_meta.get(k) or {}  # noqa: SLF001
            names_list.append(str(meta.get("signal") or k))
        dup_names = {n for n, count in Counter(names_list).items() if count > 1}

        units = self.canvas.unit_overrides()
        decimals = self.canvas.decimals_overrides()
        for k in keys:
            name, display = self._signal_identity_parts(k, dup_names)
            st = self.canvas.style(k)
            orig_unit = self.canvas.original_unit(k)
            unit_ov = units.get(k)
            eff_unit = self.canvas.effective_unit(k)
            dec_ov = decimals.get(k)
            flt = self.canvas.outlier_filter(k)
            grp = self.canvas.group_for_key(k) or ""
            rec = {
                "key": k,
                "name": name,
                "display": display,
                "in_canvas": k in active_set,
                "visible": k in vis_set,
                "color": str(st.color or "#1f77b4").upper(),
                "line_width": float(st.line_width or 1.5),
                "pen_style": str(st.pen_style or "solid"),
                "line_style": str(st.line_style or "line"),
                "orig_unit": orig_unit,
                "unit": eff_unit if unit_ov is None else unit_ov,
                "decimals": dec_ov,
                "group": grp,
                "y_mode": "auto", "y_min": 0.0, "y_max": 1.0,
                "outlier": dict(flt) if isinstance(flt, dict) else None,
            }
            self._curve_orig[k] = dict(rec)
            self._curve_draft[k] = dict(rec)
            self._curve_dirty[k] = set()

        # 坐标轴快照（共轴组按实际共享 Y 轴归并）
        self._axis_orig.clear()
        self._axis_draft.clear()
        self._axis_dirty.clear()
        for ax in self._collect_merged_axes(dup_names):
            aid = ax["id"]
            self._axis_orig[aid] = dict(ax)
            self._axis_draft[aid] = dict(ax)
            self._axis_dirty[aid] = set()
            for k in ax["keys"]:
                for curve in (self._curve_orig[k], self._curve_draft[k]):
                    curve.update(y_mode=ax["mode"], y_min=ax["y_min"], y_max=ax["y_max"])

        self._range_keys = {k for axis in self._axis_draft.values() for k in axis["keys"]}

        # 参考线快照（按稳定 line.id 索引）
        self._ref_orig.clear()
        self._ref_draft.clear()
        self._ref_dirty.clear()
        self._ref_added.clear()
        self._ref_deleted.clear()
        for ln in self.canvas.reference_lines():
            rec = {
                "id": ln.id,
                "target_key": str(ln.target_key or ""),
                "value": float(ln.value),
                "label": str(ln.label or ""),
                "color": str(ln.color or theme_tokens.current().error).upper(),
                "pen_style": str(ln.pen_style or "dash"),
                "width": float(ln.width or 1.4),
                "visible": bool(ln.visible),
                "axis": str(ln.axis or "y"),
            }
            self._ref_orig[ln.id] = dict(rec)
            self._ref_draft[ln.id] = dict(rec)
            self._ref_dirty[ln.id] = set()

    def _collect_merged_axes(self, dup_names: set[str]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if not self.plot.has_data():
            return out
        for entry in self.plot._collect_y_axes_info():
            members = [k for k in entry["keys"] if k in self._curve_draft]
            names = [self._curve_draft[k]["display" if self._curve_draft[k]["name"] in dup_names
                                         or len(members) == 1 else "name"] for k in members]
            units = dict.fromkeys(self._curve_draft[k]["unit"] for k in members if self._curve_draft[k]["unit"])
            aid = str(entry["id"])
            label = str(entry["label"])
            if aid.startswith("key:") and members:
                rec = self._curve_draft[members[0]]
                label = rec["display"] if rec["name"] in dup_names else rec["name"]
            out.append({
                "id": aid, "name": label, "keys": members,
                "orig_group_name": label if aid.startswith("coaxis:") else "",
                "members_text": ", ".join(names) + (f" ({len(names)})" if len(names) > 1 else ""),
                "unit": " / ".join(units),
                "mode": "manual" if entry["locked"] else "auto",
                "y_min": float(entry["lo"]), "y_max": float(entry["hi"]),
            })
        return out

    # ------------------------------------------------------- Table Render --
    def _validate_all(self) -> bool:
        self._clear_error()
        # Validate groups before applying changes.
        group_members: dict[str, list[str]] = {}
        for k, rec in self._curve_draft.items():
            g = str(rec.get("group") or "").strip()
            if g:
                group_members.setdefault(g, []).append(k)

        if any("group" in fields for fields in self._curve_dirty.values()) and any(self._axis_dirty.values()):
            self._show_error(_t("请分开应用轴归属与坐标轴修改，以便核对新的关联曲线。",
                                "Apply group membership and axis edits separately to verify the new members."))
            return False

        for g, members in group_members.items():
            # 若用户将某曲线新设入不足 2 条成员的共轴组，提示至少需要 2 条信号才能构成共轴
            if len(members) < 2 and any("group" in self._curve_dirty.get(k, set()) for k in members):
                self.nav_list.setCurrentRow(0)
                self._select_curve_keys(members)
                self._show_error(
                    _t(
                        f"共轴组「{g}」至少需要包含 2 条曲线（当前仅 1 条）；单独曲线请设为「独立」。",
                        f"Co-axis group '{g}' requires at least 2 curves; use 'Independent' for a single curve.",
                    )
                )
                return False

        # 2) 校验坐标轴范围与重命名冲突
        seen_coaxis_names: set[str] = set()
        for aid, rec in self._axis_draft.items():
            if aid.startswith("coaxis:"):
                nm = str(rec["name"]).strip()
                if not nm:
                    self.nav_list.setCurrentRow(1)
                    self._select_axis_id(aid)
                    self._show_error(_t("共轴组名称不能为空。", "Co-axis group name cannot be empty."))
                    return False
                if nm in seen_coaxis_names:
                    self.nav_list.setCurrentRow(1)
                    self._select_axis_id(aid)
                    self._show_error(_t(f"共轴组名称「{nm}」重复。", f"Duplicate co-axis group name '{nm}'."))
                    return False
                seen_coaxis_names.add(nm)
            dirty = self._axis_dirty.get(aid, set())
            if dirty & {"mode", "y_min", "y_max"} and rec["mode"] == "manual":
                lo, hi = float(rec["y_min"]), float(rec["y_max"])
                if not (math.isfinite(lo) and math.isfinite(hi)) or lo >= hi:
                    self.nav_list.setCurrentRow(1)
                    self._select_axis_id(aid)
                    self._show_error(
                        _t(
                            f"坐标轴「{rec['name']}」的下限 ({_fmt_num(lo, 5)}) 必须严格小于上限 ({_fmt_num(hi, 5)})。",
                            f"Axis '{rec['name']}': min ({_fmt_num(lo, 5)}) must be strictly less than max ({_fmt_num(hi, 5)}).",
                        )
                    )
                    return False
        return True

    def apply_changes(self) -> bool:
        """校验并仅将已改动的字段写回当前视图画布，不触发重复解码。"""
        if (self.canvas.session is not self._session or self._current_tab_id() != self._tab_id
                or set(self._all_view_signal_keys()) != set(self._curve_orig)):
            self._show_error(_t("视图或信号已更改，请重新打开绘图设置。", "View or signals changed. Reopen plot settings."))
            return False
        # macOS buttons can be clicked without taking focus. Finish the active
        # cell first so Apply, OK and Add Signals see the same draft as Tab.
        focus = self.focusWidget()
        if focus is not None:
            for table in (self.tbl_curves, self.tbl_axes, self.tbl_refs):
                if table.isAncestorOf(focus):
                    self._clear_error()
                    table.setFocus()
                    if self.lbl_error.text():
                        return False
                    break
        tools = self.toolbar_page.tools()
        if tools != self.plot.hud_visible_tools() and not any(self.modified_counts()):
            self.plot.configure_toolbar(tools)
            self._refresh_footer_status()
            return True
        if not any(self.modified_counts()):
            return True
        if not self._validate_all():
            return False

        # The native filter can reject a request. Restore earlier filters before
        # committing visual edits so the dialog can stay open with the error.
        filtered = []
        for key, fields in self._curve_dirty.items():
            if "outlier" not in fields:
                continue
            result = self.plot._on_style_outlier_filter_changed(key, self._curve_draft[key]["outlier"])
            if not result.get("ok"):
                for prev in reversed(filtered):
                    self.plot._on_style_outlier_filter_changed(prev, self._curve_orig[prev]["outlier"])
                self._show_error(str(result.get("error") or _t("无法应用过滤条件", "Filter failed")))
                return False
            filtered.append(key)

        # 1) 写回曲线属性（严格按稳定 key 与 dirty 字段集合）
        group_dirty_any = False
        for k, dirty in self._curve_dirty.items():
            if not dirty:
                continue
            rec = self._curve_draft[k]
            if "visible" in dirty:
                self.plot.set_signal_visible(k, bool(rec["visible"]))
            if "color" in dirty:
                self.plot._on_style_color_changed(k, str(rec["color"]))  # noqa: SLF001
            if "line_width" in dirty:
                self.plot._on_style_line_width_changed(k, float(rec["line_width"]))  # noqa: SLF001
            if "pen_style" in dirty:
                self.plot._on_style_pen_style_changed(k, str(rec["pen_style"]))  # noqa: SLF001
            if "line_style" in dirty:
                self.plot._on_style_line_style_changed(k, str(rec["line_style"]))  # noqa: SLF001
            if "unit" in dirty or "decimals" in dirty:
                u_kw: Any = ...
                d_kw: Any = ...
                if "unit" in dirty:
                    u_str = str(rec["unit"] or "").strip()
                    u_kw = None if (not u_str or u_str == rec["orig_unit"]) else u_str
                if "decimals" in dirty:
                    d_kw = rec["decimals"]
                self.plot.set_signal_display_override(k, unit_override=u_kw, decimals_override=d_kw)
            if "group" in dirty:
                group_dirty_any = True

        if group_dirty_any:
            ungrouped = [
                k for k, d in self._curve_dirty.items()
                if "group" in d and not str(self._curve_draft[k]["group"] or "").strip()
            ]
            if ungrouped:
                self.plot.remove_from_axis_groups(ungrouped)
            target_groups: dict[str, list[str]] = {}
            for k, rec in self._curve_draft.items():
                g = str(rec["group"] or "").strip()
                if g:
                    target_groups.setdefault(g, []).append(k)
            for g, members in target_groups.items():
                if len(members) >= 2 and any("group" in self._curve_dirty.get(m, set()) for m in members):
                    self.plot.create_axis_group(g, members)

        # 2) Both pages stage shared ranges by axis id. Commit each range once.
        changed_ranges = set()
        renames = {}
        for aid, dirty in self._axis_dirty.items():
            if not dirty:
                continue
            rec = self._axis_draft[aid]
            if "name" in dirty and aid.startswith("coaxis:"):
                renames[rec["orig_group_name"]] = rec["name"].strip()
            if dirty & {"mode", "y_min", "y_max"}:
                bounds = (None, None) if rec["mode"] == "auto" else (rec["y_min"], rec["y_max"])
                if aid == "__xy_y__":
                    self.plot.xy_canvas.set_y_override(*bounds)
                else:
                    self.canvas.set_y_override_keys(rec["keys"], *bounds)
                    changed_ranges.update(rec["keys"])
        if renames:
            self.canvas.set_axis_groups({renames.get(g, g): members for g, members in self.canvas.axis_groups().items()})
            self.plot._emit_plot_state()
        if any(self._axis_dirty.values()):
            self.plot._sync_style_drawer()
            self.plot._emit_settings()

        # 3) 写回参考线（删除走既有 _on_delete_ref_line_requested 以保留撤销通知）
        for lid in list(self._ref_deleted):
            self.plot._on_delete_ref_line_requested(lid)  # noqa: SLF001
        updated = False
        for lid, rec in self._ref_draft.items():
            if lid in self._ref_deleted:
                continue
            if lid in self._ref_added:
                self.plot.add_reference_line(ReferenceLine(**rec))
            elif self._ref_dirty.get(lid):
                updated |= self.canvas.update_reference_line(ReferenceLine(**rec))
        if updated:
            self.plot._sync_ref_lines_panel()
            self.plot._emit_settings()

        self.plot._refresh_lane_popup_metadata()
        for popup in self.plot._lane_popups:
            if set(filtered).intersection(popup.lane_keys):
                popup.refresh_shared_data()
            for key in changed_ranges.intersection(popup.lane_keys):
                popup.canvas.set_y_override(key, *(self.canvas.y_override(key) or (None, None)))

        if tools != self.plot.hud_visible_tools():
            self.plot.configure_toolbar(tools)
        # 刷新快照，支持继续编辑
        cur_cat = self.nav_list.currentRow()
        sel_c = self.selected_curve_keys(include_hidden=True)
        self._load_snapshots()
        self._populate_all_tables()
        self.nav_list.setCurrentRow(cur_cat)
        if sel_c:
            self._select_curve_keys(sel_c)
        self._sync_batch_bar()
        self._refresh_footer_status()
        return True
