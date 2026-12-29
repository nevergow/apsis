"""Canvas and signal menus for the opt-in workspace."""
from __future__ import annotations

import math
from typing import Callable
from PySide6.QtCore import QPoint
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu

try:
    import i18n, icons, palettes, plot_color_actions, plot_enum, plot_signal_menu, plot_y_range, theme_tokens
    from plot_format import _fmt_num
    from plot_selected_list import (
        _SEL_COMPUTED_ROLE,
        _SEL_GROUP_COLLAPSED_ROLE,
        _SEL_GROUP_HEADER_ROLE,
        _SEL_GROUP_ROLE,
        _SEL_KEY_ROLE,
        _SEL_VIS_ROLE,
    )
except ImportError:
    from gui import i18n, icons, palettes, plot_color_actions, plot_enum, plot_signal_menu, plot_y_range, theme_tokens
    from gui.plot_format import _fmt_num
    from gui.plot_selected_list import (
        _SEL_COMPUTED_ROLE,
        _SEL_GROUP_COLLAPSED_ROLE,
        _SEL_GROUP_HEADER_ROLE,
        _SEL_GROUP_ROLE,
        _SEL_KEY_ROLE,
        _SEL_VIS_ROLE,
    )


def text(zh: str, en: str) -> str:
    return en if i18n.current_language() == "en" else zh


def _menu_binder(dispatch):
    def _bind(parent_menu: QMenu, label: str, fn: Callable[[], None], *, icon_name: str = "",
              enabled: bool = True, checkable: bool = False, checked: bool = False) -> QAction:
        act = (
            parent_menu.addAction(icons.icon(icon_name, size=14), label)
            if icon_name
            else parent_menu.addAction(label)
        )
        act.setProperty("i18nSkip", True)
        act.setEnabled(enabled)
        if checkable:
            act.setCheckable(True)
            act.setChecked(checked)
        dispatch[act] = fn
        return act

    return _bind


class WorkspaceMenus:
    def exec_canvas_menu(self, global_pos: QPoint) -> None:
        """精简画布右键菜单：根级控制在 7 项以内，按对象与操作职责归组，无重复触发。"""
        plot = self.ui.plot
        canvas = plot.canvas
        if not plot.has_data():
            return
        menu = QMenu(plot)
        dispatch: dict[QAction, Callable[[], None]] = {}

        _bind = _menu_binder(dispatch)

        # 命中上下文定位（曲线 / Y 轴 / 参考线位置）
        in_xy = plot.x_mode() == "xy"
        y_axis_hit = None if in_xy else plot_y_range.hit_y_axis(canvas, canvas._last_context_pos)  # noqa: SLF001
        xy_y_hit = plot_y_range.hit_xy_y_axis(plot.xy_canvas, plot.xy_canvas._last_context_pos) if in_xy else None  # noqa: SLF001
        if in_xy:
            preferred_key = plot_color_actions.nearest_xy_series_key(plot.xy_canvas, plot.xy_canvas._last_context_pos)  # noqa: SLF001
        elif canvas.mode in ("lanes", "unit_lanes"):
            preferred_key = canvas._hit_lane_key(canvas._last_context_pos) if canvas._last_context_pos is not None else None  # noqa: SLF001
        else:
            preferred_key = plot_color_actions.nearest_overlay_key(canvas, canvas._last_context_pos)  # noqa: SLF001
        hit_key, hit_y = (None, None) if in_xy else canvas.hit_y_at(canvas._last_context_pos)  # noqa: SLF001

        if y_axis_hit is not None or xy_y_hit is not None:
            y_sub = menu.addMenu(icons.icon("fit-y", size=14), text("Y 轴设置", "Y axis"))
            y_sub.menuAction().setProperty("i18nSkip", True)
            is_locked = bool(y_axis_hit[3] if y_axis_hit is not None else xy_y_hit[2])
            if y_axis_hit is not None:
                y_keys = list(y_axis_hit[1] or [])
                grp = canvas.group_for_key(y_keys[0]) if y_keys else None
                if canvas.mode == "lanes" and grp:
                    aid = f"coaxis:{grp}"
                else:
                    aid = plot._axis_id_for_keys(y_keys)
                _bind(
                    y_sub,
                    text("坐标轴范围…", "Axis range…"),
                    lambda a=aid: self.open_plot_settings(category="axes", focus_axis_id=a),
                    icon_name="fit-y",
                )
                _bind(
                    y_sub,
                    text("恢复自动范围", "Auto Y range"),
                    lambda ks=y_keys: (canvas.set_y_override_keys(ks, None, None), plot._sync_style_drawer(), plot._emit_settings()),  # noqa: SLF001
                    icon_name="undo",
                    enabled=is_locked,
                )
                _bind(
                    y_sub,
                    text("适配当前 Y 轴", "Fit this Y axis"),
                    plot._on_fit_y_clicked,  # noqa: SLF001
                )
                y_sub.addSeparator()
                _bind(
                    y_sub,
                    text("单位与显示精度…", "Unit & display precision…"),
                    lambda ks=y_keys: self.open_plot_settings(
                        category="curves", selected_keys=list(ks), focus_key=(ks[0] if ks else None)
                    ),
                    icon_name="sliders-h",
                )
                raw_enum_meta = (
                    canvas._signal_meta.get(y_keys[0]) if len(y_keys) == 1 else None  # noqa: SLF001
                )
                if plot_enum.has_enum(raw_enum_meta):
                    val_tbl = raw_enum_meta.get("enum_values") or {}
                    enum_on = bool(canvas.show_enum_ticks()) if hasattr(canvas, "show_enum_ticks") else True
                    _bind(
                        y_sub,
                        text(f"枚举刻度 ({len(val_tbl)} 项)", f"Enum ticks ({len(val_tbl)} states)"),
                        lambda cur=enum_on: canvas.set_show_enum_ticks(not cur),
                        checkable=True,
                        checked=enum_on,
                    )
                y_sub.addSeparator()
                y_target = y_keys[0] if y_keys else hit_key
                _bind(
                    y_sub,
                    text("添加水平参考线…", "Add horizontal ref line…"),
                    lambda tk=y_target, hy=hit_y: plot._on_add_ref_line_requested(default_target=tk, default_value=hy),  # noqa: SLF001
                    icon_name="ref-line",
                )
                _bind(
                    y_sub,
                    text("管理参考线…", "Manage ref lines…"),
                    lambda: self.open_plot_settings(category="refs"),
                )
            else:
                _bind(
                    y_sub,
                    text("坐标轴范围…", "Axis range…"),
                    lambda: self.open_plot_settings(category="axes", focus_axis_id="__xy_y__"),
                    icon_name="fit-y",
                )
                _bind(
                    y_sub,
                    text("恢复自动范围", "Auto Y range"),
                    lambda: (plot.xy_canvas.set_y_override(None, None), plot._sync_y_axes_panel(selected_axis_id="__xy_y__")),  # noqa: SLF001
                    icon_name="undo",
                    enabled=is_locked,
                )
            menu.addSeparator()

        # 1. 添加信号…
        _bind(menu, text("添加信号…", "Add signals…"), self.open_add_signals, icon_name="plus")

        # 2. 绘图设置…（若命中某条曲线则直接定位到该行）
        _bind(
            menu,
            text("绘图设置…", "Plot settings…"),
            lambda fk=preferred_key: self.open_plot_settings(
                category="curves",
                selected_keys=[fk] if fk else None,
                focus_key=fk,
            ),
            icon_name="sliders-h",
        )
        menu.addSeparator()

        # 3. 适配
        fit_sub = menu.addMenu(icons.icon("fit-all", size=14), text("适配", "Fit"))
        fit_sub.menuAction().setProperty("i18nSkip", True)
        _bind(fit_sub, text("适配全部\tR", "Fit all\tR"), plot._on_fit_all_clicked, icon_name="fit-all")  # noqa: SLF001
        _bind(fit_sub, text("适配时间轴\tX", "Fit time axis\tX"), plot._on_fit_x_clicked, icon_name="fit-x")  # noqa: SLF001
        _bind(fit_sub, text("适配 Y 轴", "Fit Y axis"), plot._on_fit_y_clicked, icon_name="fit-y")  # noqa: SLF001
        if not in_xy and canvas.mode in ("lanes", "unit_lanes"):
            _bind(
                fit_sub,
                text("均分泳道高度", "Equal lane heights"),
                plot._on_reset_lane_heights,  # noqa: SLF001
                enabled=canvas.has_custom_lane_heights(),
            )
        fit_sub.addSeparator()
        _bind(fit_sub, text("撤销缩放\tCtrl+Z", "Undo zoom\tCtrl+Z"), canvas.undo_view, icon_name="undo")
        _bind(fit_sub, text("重做缩放\tCtrl+Y", "Redo zoom\tCtrl+Y"), canvas.redo_view, icon_name="redo")

        # 4. 游标
        cur_sub = menu.addMenu(icons.icon("ruler", size=14), text("游标", "Cursors"))
        cur_sub.menuAction().setProperty("i18nSkip", True)
        single_on = bool(canvas._single_cursor_enabled)  # noqa: SLF001
        ab_on = bool(canvas._ab_enabled)  # noqa: SLF001
        _bind(
            cur_sub,
            text("C 游标", "Cursor C"),
            lambda: plot.btn_single_cursor.setChecked(not single_on),
            checkable=True,
            checked=single_on,
        )
        _bind(
            cur_sub,
            text("A/B 双游标", "A/B cursors"),
            lambda: plot.btn_ab.setChecked(not ab_on),
            checkable=True,
            checked=ab_on,
        )
        cur_sub.addSeparator()
        _bind(
            cur_sub,
            text("清除游标", "Clear cursors"),
            plot._clear_all_cursors,  # noqa: SLF001
            enabled=(single_on or ab_on),
        )

        # 5. 标注与参考线（含事件检索、计算信号与动态标注项）
        ann_sub = menu.addMenu(icons.icon("ref-line", size=14), text("标注与参考线", "Annotations & ref lines"))
        ann_sub.menuAction().setProperty("i18nSkip", True)
        ref_lbl = (
            text(f"在此添加参考线 (Y={_fmt_num(hit_y, 5)})…", f"Add ref line here (Y={_fmt_num(hit_y, 5)})…")
            if (hit_key and hit_y is not None and math.isfinite(hit_y))
            else text("添加水平参考线…", "Add horizontal ref line…")
        )
        _bind(
            ann_sub,
            ref_lbl,
            lambda hk=hit_key, hy=hit_y: plot._on_add_ref_line_requested(default_target=hk, default_value=hy),  # noqa: SLF001
            icon_name="ruler",
        )
        _bind(
            ann_sub,
            text("管理参考线…", "Manage ref lines…"),
            lambda: self.open_plot_settings(category="refs"),
        )
        hook = getattr(plot, "_annotation_menu_hook", None)
        if callable(hook):
            try:
                ann_actions = hook(ann_sub, canvas._last_context_pos) or {}  # noqa: SLF001
                for act_a, cb_a in ann_actions.items():
                    if callable(cb_a):
                        dispatch[act_a] = cb_a
            except Exception:  # noqa: BLE001
                pass
        ann_sub.addSeparator()
        _bind(
            ann_sub,
            text("事件检索…\tCtrl+Shift+F", "Event search…\tCtrl+Shift+F"),
            self.events.trigger,
            checkable=True,
            checked=self.window.event_search.is_visible(),
        )
        _bind(ann_sub, text("新建计算信号…", "New computed signal…"), self.formula.trigger)
        comp_candidates = [
            k for k in ([preferred_key] if preferred_key else []) + list(canvas.visible_keys())
            if k and plot_signal_menu.is_computed_key(k)
        ]
        comp_candidates = list(dict.fromkeys(comp_candidates))
        if comp_candidates:
            ann_sub.addSeparator()
            pairs = [
                (k, str((canvas._signal_meta.get(k) or {}).get("signal") or k))  # noqa: SLF001
                for k in comp_candidates
            ]
            e_map, d_map = plot_signal_menu.populate_computed_formula_actions(ann_sub, computed_targets=pairs)
            for act_e, ck in e_map.items():
                dispatch[act_e] = lambda key=ck: plot.computed_edit_requested.emit(key)
            for act_d, ck in d_map.items():
                dispatch[act_d] = lambda key=ck: plot.computed_delete_requested.emit(key)

        # 6. 导出
        exp_sub = menu.addMenu(icons.icon("image", size=14), text("导出", "Export"))
        exp_sub.menuAction().setProperty("i18nSkip", True)
        _bind(
            exp_sub,
            text("复制波形图像\tCtrl+Shift+C", "Copy plot image\tCtrl+Shift+C"),
            plot.copy_waveform_screenshot,
            icon_name="image",
        )
        _bind(exp_sub, text("保存波形图像 (PNG)…", "Save plot image (PNG)…"), plot.export_view_png)
        _bind(exp_sub, text("导出当前视窗 (CSV)…", "Export visible window (CSV)…"), plot.export_window_csv, icon_name="table")

        # 7. 显示与泳道
        disp_sub = menu.addMenu(text("显示与泳道", "Display & lanes"))
        disp_sub.menuAction().setProperty("i18nSkip", True)
        cur_mode = "xy" if in_xy else canvas.mode
        for m_code, zh, en in (
            ("lanes", "独立泳道", "Stacked lanes"),
            ("unit_lanes", "按单位分组", "Group by unit"),
            ("multi_axis", "多轴叠加", "Multi-axis overlay"),
            ("single_axis", "单轴叠加", "Single-axis overlay"),
            ("xy", "X-Y 轨迹", "X-Y trajectory"),
        ):
            _bind(
                disp_sub,
                text(zh, en),
                lambda mc=m_code: (plot.set_x_mode("xy") if mc == "xy" else (plot.set_x_mode("time"), plot.apply_mode(mc))),
                checkable=True,
                checked=(cur_mode == m_code),
            )
        disp_sub.addSeparator()
        if not in_xy and preferred_key and canvas.mode in ("lanes", "unit_lanes"):
            grp_for_lane = canvas.group_for_key(preferred_key) if canvas.mode == "lanes" else None
            lane_keys = (
                list(canvas.axis_groups().get(grp_for_lane) or [preferred_key])
                if grp_for_lane
                else [preferred_key]
            )
            lane_title = grp_for_lane or self.ui.panel.signal_label(preferred_key)
            _bind(
                disp_sub,
                text("独立大图窗口打开此泳道", "Open lane in popup window"),
                lambda lt=lane_title, lk=lane_keys: plot._open_lane_popup(lt, lk),  # noqa: SLF001
                icon_name="popout",
            )
            _bind(
                disp_sub,
                text("均分泳道高度", "Equal lane heights"),
                plot._on_reset_lane_heights,  # noqa: SLF001
                enabled=canvas.has_custom_lane_heights(),
            )
            disp_sub.addSeparator()
        grid_on = bool(canvas.show_grid()) if hasattr(canvas, "show_grid") else True
        _bind(
            disp_sub,
            text("显示网格线", "Show grid"),
            lambda g=grid_on: canvas.set_show_grid(not g),
            checkable=True,
            checked=grid_on,
        )
        mean_on = bool(getattr(canvas, "_show_mean", True))
        _bind(
            disp_sub,
            text("显示均值线", "Show mean line"),
            lambda m=mean_on: plot._on_style_mean_toggled(not m),  # noqa: SLF001
            checkable=True,
            checked=mean_on,
        )
        pal_sub = disp_sub.addMenu(text("曲线配色方案", "Color palette"))
        pal_sub.menuAction().setProperty("i18nSkip", True)
        cur_pal_id = plot.palette_id()
        for spec in palettes.PALETTES:
            _bind(
                pal_sub,
                spec.name,
                lambda pid=spec.id: plot.apply_palette(pid, recolor_all=True),
                checkable=True,
                checked=(spec.id == cur_pal_id),
            )
        theme_sub = disp_sub.addMenu(text("背景主题", "Theme / background"))
        theme_sub.menuAction().setProperty("i18nSkip", True)
        cur_theme = theme_tokens.get_mode()
        _bind(
            theme_sub,
            text("浅色背景", "Light theme"),
            lambda: self.window.set_theme_mode(theme_tokens.LIGHT_MODE),
            checkable=True,
            checked=(cur_theme == theme_tokens.LIGHT_MODE),
        )
        _bind(
            theme_sub,
            text("深色背景", "Dark theme"),
            lambda: self.window.set_theme_mode(theme_tokens.DARK_MODE),
            checkable=True,
            checked=(cur_theme == theme_tokens.DARK_MODE),
        )
        disp_sub.addSeparator()
        mm_vis = plot.is_minimap_visible()
        _bind(
            disp_sub,
            text("时间概览", "Time overview"),
            lambda: plot.set_minimap_visible(not mm_vis),
            checkable=True,
            checked=mm_vis,
        )
        _bind(
            disp_sub,
            text("纯净模式\tF11", "Focus mode\tF11"),
            lambda: self.ui.set_clean(not self.ui.clean),
            checkable=True,
            checked=self.ui.clean,
        )
        _bind(
            disp_sub,
            text("显示菜单栏\tF10", "Show menu bar\tF10"),
            lambda: self.ui.set_menu_visible(not self.menu_bar.isChecked()),
            checkable=True,
            checked=self.menu_bar.isChecked(),
            enabled=not self.ui.clean,
        )
        _bind(
            disp_sub,
            text("显示视图栏", "Show view bar"),
            lambda: self.ui.set_tabs_visible(not self.view_bar.isChecked()),
            checkable=True,
            checked=self.view_bar.isChecked(),
            enabled=not self.ui.clean,
        )
        _bind(
            disp_sub,
            text("工具栏归位", "Dock plot toolbar"),
            self.grip.dock,
            enabled=plot.floating_hud.isWindow(),
        )
        disp_sub.addSeparator()
        _bind(
            disp_sub,
            text("恢复默认布局", "Reset default layout"),
            self.ui.reset_default_layout,
            icon_name="undo",
        )

        try:
            chosen = menu.exec(global_pos)
        finally:
            menu.deleteLater()
        if chosen is not None and chosen in dispatch:
            dispatch[chosen]()

    def exec_signal_menu_for_key(
        self,
        key: str,
        global_pos: QPoint,
        *,
        selected_keys: list[str] | None = None,
    ) -> None:
        """统一信号右键 / 「⋯」菜单（供信号栏、实时读数表和泳道标题栏复用同一套动作）。"""
        panel = self.ui.panel
        plot = self.ui.plot
        canvas = plot.canvas
        item = panel._items_by_key.get(key)  # noqa: SLF001
        vis = bool(item.data(_SEL_VIS_ROLE)) if item is not None else bool(canvas.is_key_visible(key))
        grp_name = (
            str(item.data(_SEL_GROUP_ROLE) or "")
            if item is not None
            else str(canvas.group_for_key(key) or "")
        )
        is_comp = bool(item.data(_SEL_COMPUTED_ROLE)) if item is not None else plot_signal_menu.is_computed_key(key)
        sel_keys = list(selected_keys) if selected_keys is not None else panel.highlighted_keys()
        if key and key not in sel_keys:
            sel_keys = [key]
        active_session = bool(panel._session_active) or plot.has_data()  # noqa: SLF001

        menu = QMenu(panel)
        dispatch: dict[QAction, Callable[[], None]] = {}
        _bind = _menu_binder(dispatch)

        _bind(
            menu,
            text("隐藏曲线" if vis else "显示曲线", "Hide curve" if vis else "Show curve"),
            lambda: [panel.visibility_toggled.emit(k, not vis) for k in sel_keys],
            icon_name="eye-off" if vis else "eye",
        )
        _bind(
            menu,
            text("仅显示此曲线", "Show only this curve"),
            lambda: panel.signal_double_clicked.emit(key),
            icon_name="waveform",
            enabled=active_session and bool(key),
        )
        menu.addSeparator()

        _bind(
            menu,
            text("绘图设置…", "Plot settings…"),
            lambda: self.open_plot_settings(
                category="curves",
                selected_keys=list(sel_keys),
                focus_key=key,
            ),
            icon_name="sliders-h",
            enabled=self.batch.isEnabled() and key in canvas.keys(),
        )
        _bind(
            menu,
            text("曲线颜色…", "Curve color…"),
            lambda: panel._pick_color(key),  # noqa: SLF001
            enabled=bool(key),
        )

        # 样式、移动泳道、共轴与公式统一二级菜单（保持根菜单 <= 7 项）
        sub_more = menu.addMenu(text("样式、泳道与更多", "Style, lane & more"))
        sub_more.menuAction().setProperty("i18nSkip", True)

        if active_session and key in canvas.keys():
            cur_style = canvas.style(key)
            style_sub = sub_more.addMenu(text("线型与线宽", "Line style & width"))
            style_sub.menuAction().setProperty("i18nSkip", True)
            for pen_code, zh_p, en_p in (
                ("solid", "实线", "Solid"),
                ("dash", "虚线", "Dashed"),
                ("dot", "点线", "Dotted"),
                ("dashdot", "点划线", "Dash-dot"),
            ):
                _bind(
                    style_sub,
                    text(zh_p, en_p),
                    lambda pc=pen_code: [plot._on_style_pen_style_changed(k, pc) for k in sel_keys],  # noqa: SLF001
                    checkable=True,
                    checked=(cur_style.pen_style == pen_code),
                )
            style_sub.addSeparator()
            for lw in (1.0, 1.5, 2.0, 3.0):
                _bind(
                    style_sub,
                    f"{lw:g} px",
                    lambda w=lw: [plot._on_style_line_width_changed(k, w) for k in sel_keys],  # noqa: SLF001
                    checkable=True,
                    checked=(abs(float(cur_style.line_width) - lw) < 0.05),
                )
            style_sub.addSeparator()
            for ls_code, zh_l, en_l in (("line", "折线", "Line"), ("step", "阶梯", "Step"), ("scatter", "散点", "Scatter")):
                _bind(
                    style_sub,
                    text(zh_l, en_l),
                    lambda lc=ls_code: [plot._on_style_line_style_changed(k, lc) for k in sel_keys],  # noqa: SLF001
                    checkable=True,
                    checked=(cur_style.line_style == ls_code),
                )

            lane_sub = sub_more.addMenu(text("移动泳道", "Move lane"))
            lane_sub.menuAction().setProperty("i18nSkip", True)
            order = list(panel.keys())
            pos_idx = order.index(key) if key in order else -1
            _bind(
                lane_sub,
                text("上移泳道", "Move lane up"),
                lambda k=key: self._nudge_signal_lane(k, -1),
                enabled=(pos_idx > 0),
            )
            _bind(
                lane_sub,
                text("下移泳道", "Move lane down"),
                lambda k=key: self._nudge_signal_lane(k, +1),
                enabled=(0 <= pos_idx < len(order) - 1),
            )
            existing_groups = list(canvas.axis_groups().keys())
            if existing_groups:
                lane_sub.addSeparator()
                for g_target in existing_groups:
                    if g_target == grp_name:
                        continue
                    _bind(
                        lane_sub,
                        text(f"移入共轴组「{g_target}」", f"Move into “{g_target}”"),
                        lambda gt=g_target, ks=list(sel_keys): self._move_keys_into_group(ks, gt),
                    )
            if grp_name:
                lane_sub.addSeparator()
                _bind(
                    lane_sub,
                    text("移出为独立泳道", "Move to own lane"),
                    lambda ks=list(sel_keys): panel.group_ungroup_requested.emit(ks),
                )
            lane_sub.addSeparator()
            _bind(
                lane_sub,
                text("独立大图窗口打开", "Open lane popup"),
                lambda k=key: plot._open_lane_popup(panel.signal_label(k), [k]),  # noqa: SLF001
                icon_name="popout",
            )
            sub_more.addSeparator()

        _bind(
            sub_more,
            text(f"合并为共轴组 ({len(sel_keys)})…", f"Merge into co-axis ({len(sel_keys)})…"),
            lambda: panel.group_create_requested.emit(list(sel_keys)),
            enabled=len(sel_keys) >= 2,
        )
        grouped_sel = [
            k for k in sel_keys
            if (li := panel._items_by_key.get(k)) is not None and str(li.data(_SEL_GROUP_ROLE) or "")  # noqa: SLF001
        ]
        if grp_name:
            _bind(sub_more, text("重命名共轴组…", "Rename co-axis…"), lambda: panel.group_rename_requested.emit(grp_name))
        if grouped_sel:
            _bind(sub_more, text("移出共轴组", "Remove from co-axis"), lambda: panel.group_ungroup_requested.emit(grouped_sel))
        sub_more.addSeparator()
        if active_session:
            _bind(sub_more, text("设为 X 轴信号", "Set as X axis"), lambda: panel.set_xy_x_requested.emit(key))
            _bind(sub_more, text("设为 Y 轴信号", "Set as Y axis"), lambda: panel.set_xy_y_requested.emit(key))
        if is_comp:
            _bind(sub_more, text("编辑计算公式…", "Edit formula…"), lambda: panel.computed_edit_requested.emit(key))
            _bind(sub_more, text("删除计算信号", "Delete computed signal"), lambda: panel.computed_delete_requested.emit(key))
        _bind(sub_more, text("新建计算信号…", "New computed signal…"), panel.computed_add_requested.emit)
        _bind(sub_more, text("在信号库中定位", "Locate in signal library"), lambda: panel.locate_requested.emit(key))
        _bind(
            sub_more,
            text("显示单位", "Show units"),
            lambda: panel.set_show_units(not panel.show_units(), emit=True),
            checkable=True,
            checked=panel.show_units(),
        )
        hidden_keys = [
            k for k in panel.keys()
            if (li := panel._items_by_key.get(k)) is not None and not bool(li.data(_SEL_VIS_ROLE))  # noqa: SLF001
        ]
        sub_more.addSeparator()
        if hidden_keys:
            _bind(
                sub_more,
                text(f"移除隐藏信号 ({len(hidden_keys)})", f"Remove hidden ({len(hidden_keys)})"),
                lambda: panel.remove_requested.emit(hidden_keys),
            )
        _bind(sub_more, text("移除全部信号", "Remove all signals"), panel.clear_all_requested.emit)

        _bind(menu, text("添加信号…", "Add signals…"), self.open_add_signals, icon_name="plus")
        menu.addSeparator()
        _bind(
            menu,
            text("移除信号", "Remove signal") if len(sel_keys) <= 1 else text(f"移除选中信号 ({len(sel_keys)})", f"Remove selected ({len(sel_keys)})"),
            lambda: panel.remove_requested.emit(list(sel_keys)),
            icon_name="remove",
        )
        try:
            chosen = menu.exec(global_pos)
        finally:
            menu.deleteLater()
        if chosen in dispatch:
            dispatch[chosen]()

    def _nudge_signal_lane(self, key: str, delta: int) -> None:
        order = list(self.ui.panel.keys())
        if key not in order:
            return
        idx = order.index(key)
        target = idx + int(delta)
        if not (0 <= target < len(order)):
            return
        order[idx], order[target] = order[target], order[idx]
        canvas = self.ui.plot.canvas
        self.window.apply_lane_order(order, canvas.axis_groups(), canvas.lane_weights())

    def _move_keys_into_group(self, keys: list[str], target_group: str) -> None:
        canvas = self.ui.plot.canvas
        groups = {g: list(ms) for g, ms in canvas.axis_groups().items()}
        existing = list(groups.get(target_group) or [])
        reason = self.ui.lane_incompatibility(keys, existing)
        if reason:
            self.window._notify(reason, level="warning", toast=True)  # noqa: SLF001
            return
        for g in list(groups.keys()):
            groups[g] = [k for k in groups[g] if k not in keys]
            if len(groups[g]) < 2 and g != target_group:
                groups.pop(g, None)
        members = groups.setdefault(target_group, [])
        for k in keys:
            if k not in members:
                members.append(k)
        self.window.apply_lane_order(list(self.ui.panel.keys()), groups, canvas.lane_weights())

    def exec_source_summary_menu(self, global_pos: QPoint) -> None:
        """统一数据源上下文菜单（复用于左侧数据源摘要栏右键与「⋯」按钮）。"""
        w = self.window
        menu = QMenu(w)
        dispatch: dict[QAction, Callable[[], None]] = {}
        _bind = _menu_binder(dispatch)

        _bind(menu, text("数据源与信号管理…\tCtrl+Shift+D", "Data sources and signals…\tCtrl+Shift+D"),
              lambda: self.ui.open_manager(focus_sources=True), icon_name="folder-open")
        menu.addSeparator()
        _bind(menu, text("添加日志文件…", "Add log files…"), w.add_blf_dialog, icon_name="folder-plus")
        _bind(menu, text("绑定 DBC 数据库…", "Bind DBC database…"), w.add_dbc_quick_dialog, icon_name="file-dbc")
        _bind(menu, text("导入外部数据…", "Import external data…"), w.add_external_data_dialog, icon_name="table")
        menu.addSeparator()
        busy = bool(w.scan_worker or w.dbc_worker or w.plot_worker)
        has_inputs = bool(w.entries or w.dbc_by_channel)
        _bind(menu, text("重新解析信号\tF5", "Parse / rescan signals\tF5"),
              w.start_parse_signals, icon_name="play", enabled=(has_inputs and not busy))
        try:
            chosen = menu.exec(global_pos)
        finally:
            menu.deleteLater()
        if chosen in dispatch:
            dispatch[chosen]()

    def exec_signal_menu(self, pos: QPoint) -> None:
        """精简信号行右键菜单：保留显示、仅显示、属性（定位当前行）、移除，多选与共轴归入二级菜单。"""
        panel = self.ui.panel
        lst = panel.list
        item = lst.itemAt(pos)
        gpos = lst.viewport().mapToGlobal(pos)

        # 1) 共轴组头右键
        if lst.is_group_header(item) and item is not None:
            menu = QMenu(panel)
            dispatch: dict[QAction, Callable[[], None]] = {}
            _bind = _menu_binder(dispatch)
            gname = str(item.data(_SEL_GROUP_HEADER_ROLE) or "").strip()
            member_keys = [
                str(it.data(_SEL_KEY_ROLE) or "")
                for it in lst._group_member_items(item)  # noqa: SLF001
                if it.data(_SEL_KEY_ROLE)
            ]
            collapsed = bool(item.data(_SEL_GROUP_COLLAPSED_ROLE))
            _bind(
                menu,
                text("展开分组" if collapsed else "折叠分组", "Expand group" if collapsed else "Collapse group"),
                lambda: lst.toggle_group(item),
                icon_name="chevron-right" if collapsed else "chevron-down",
            )
            _bind(
                menu,
                text("绘图设置…", "Plot settings…"),
                lambda: self.open_plot_settings(category="axes", focus_axis_id=f"coaxis:{gname}"),
                enabled=self.batch.isEnabled(),
                icon_name="sliders-h",
            )
            menu.addSeparator()
            _bind(menu, text("重命名共轴组…", "Rename group…"), lambda: panel.group_rename_requested.emit(gname))
            _bind(
                menu,
                text("解除共轴组", "Ungroup"),
                lambda: panel.group_ungroup_requested.emit(list(member_keys)),
                icon_name="remove",
            )
            try:
                chosen = menu.exec(gpos)
            finally:
                menu.deleteLater()
            if chosen in dispatch:
                dispatch[chosen]()
            return

        # 2) 信号行右键（委托统一信号动作菜单）
        if item is not None:
            key = str(item.data(_SEL_KEY_ROLE) or "")
            self.exec_signal_menu_for_key(key, gpos)
            return

        # 3) 空白区右键
        menu = QMenu(panel)
        dispatch = {}
        _bind = _menu_binder(dispatch)
        _bind(menu, text("添加信号…", "Add signals…"), self.open_add_signals, icon_name="plus")
        _bind(menu, text("新建计算信号…", "New computed signal…"), panel.computed_add_requested.emit)
        if panel.count() > 0:
            _bind(menu, text("绘图设置…", "Plot settings…"), self.show_batch, icon_name="sliders-h", enabled=self.batch.isEnabled())
            menu.addSeparator()
            _bind(
                menu,
                text("显示单位", "Show units"),
                lambda: panel.set_show_units(not panel.show_units(), emit=True),
                checkable=True,
                checked=panel.show_units(),
            )
            _bind(menu, text("移除全部信号", "Remove all signals"), panel.clear_all_requested.emit, icon_name="trash")
        try:
            chosen = menu.exec(gpos)
        finally:
            menu.deleteLater()
        if chosen in dispatch:
            dispatch[chosen]()
