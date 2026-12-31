"""Workspace layout (approved design A). Reuse the live signal tree, selection and plot session."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSplitter, QToolButton, QVBoxLayout, QWidget,
)

try:
    import event_search_dock
    import external_signal_tree
    import i18n
    import icons
    import theme_tokens
    from plot_format import _scaled_font
    from workspace_controls import WorkspaceCommands, text as _text
    from workspace_signal_sort import SortState
    from workspace_signal_sort_drag import DragPayload, DropDecision, apply_drop_decision, coaxis_incompatibility
    import workspace_layout
    import workspace_library
    import workspace_sources
except ImportError:
    from gui import external_signal_tree
    from gui import event_search_dock, i18n, icons, theme_tokens, workspace_layout, workspace_library, workspace_sources
    from gui.plot_format import _scaled_font
    from gui.workspace_controls import WorkspaceCommands, text as _text
    from gui.workspace_signal_sort import SortState
    from gui.workspace_signal_sort_drag import DragPayload, DropDecision, apply_drop_decision, coaxis_incompatibility


class WorkspacePrototype(QObject):
    """Signal workbench composition. The main window retains all business actions."""

    def __init__(self, window) -> None:
        super().__init__(window)
        self.window = window
        self.plot = window.preview_workspace
        self.panel = window.selected_panel
        self.clean = False
        self.commands = None
        self._narrow_hdr = False
        self._icon_only_hdr = False
        self._tab_sort_states: dict[str, tuple[SortState, set[str], str]] = {}
        self._restoring_prefs = True
        self._manager_shown = False
        self._source_layout_manual = False
        self._library_facets = ("", "")
        self._drop_hint = ""
        window.workspace_prototype = self
        self.plot.workspace_prototype = self
        window.brand_mark.hide()
        window.btn_settings.hide()
        self.plot.set_legend_visible(False)
        self.plot.btn_legend.hide()
        self.plot.signal_chip_strip.hide()
        self.plot.floating_quick_pill.hide()
        self.plot.floating_hud.setFixedHeight(34)
        self.plot.canvas.set_compact_lanes(self._draw_lane_title)
        self.plot._sync_prototype_padding()  # noqa: SLF001
        # 浮窗去掉置顶按钮并清理任何遗留置顶标志；底栏移除重复的弹出信号入口
        for pop in (self.plot.legend_popover, self.plot.view_popover, self.plot.readout_popover):
            pop.set_pin_visible(False)
        if hasattr(window, "event_search"):
            window.event_search.set_pin_allowed(False)
        self.plot._apply_hud_tool_visibility()  # noqa: SLF001
        self._make_manager()
        self._make_current()
        self._make_guide()
        self.layout = workspace_layout.WorkspaceLayoutController(self)
        window.external_data_panel.count_changed.connect(self.refresh)
        self.plot.session_changed.connect(self.refresh)
        window.workspace_stack.currentChanged.connect(self._page_changed)
        self.plot.installEventFilter(self)
        self.panel.installEventFilter(self)
        self.manager.installEventFilter(self)
        # Line edits and the log/tree viewports can accept a file URL first.
        for child in self.manager.findChildren(QWidget):
            if child.acceptDrops():
                child.installEventFilter(self)
        self.load_layout_prefs()
        self.apply_theme()
        self.retranslate()

    def install_commands(self, *menus) -> None:
        self.commands = WorkspaceCommands(self, *menus)
        # Apply saved top bar fold state after commands/bars exist
        clean = workspace_layout.sanitize_layout_prefs(theme_tokens.load_ui_prefs())[0]
        self._restoring_prefs = True
        try:
            if isinstance(clean.get("workspace_menu_bar_visible"), bool):
                self.set_menu_visible(bool(clean["workspace_menu_bar_visible"]))
            if isinstance(clean.get("workspace_view_bar_visible"), bool):
                self.set_tabs_visible(bool(clean["workspace_view_bar_visible"]))
        finally:
            self._restoring_prefs = False
        self.refresh()

    def save_tab_sort_state(self, tab_id: str) -> None:
        if tab_id:
            self._tab_sort_states[str(tab_id)] = (
                self.panel.sort_state(), self.panel.collapsed_groups(), self.panel.filter_text()
            )

    def restore_tab_sort_state(self, tab_id: str) -> None:
        sort, folds, query = self._tab_sort_states.get(str(tab_id), (SortState(), set(), ""))
        self.panel.restore_group_folds(folds)
        self.panel.edit_filter.setText(query)
        self.panel.set_sort_state(sort)

    def prepare_tab(self, settings: dict) -> None:
        """Restore omitted default strokes and filters on the shared canvas."""
        canvas = self.plot.canvas
        self.plot._close_all_lane_popups()
        for key in canvas.outlier_filters().keys() - (settings.get("outlier_filters") or {}).keys():
            canvas.set_signal_outlier_filter(key, None)
        # The preset format omits solid strokes and 1.5 px widths.
        styles = settings.get("styles")
        if isinstance(styles, dict):
            settings["styles"] = {
                key: {"pen": "solid", "line_width": 1.5, **value} if isinstance(value, dict) else value
                for key, value in styles.items()
            }

    def _draw_lane_title(
        self, painter: QPainter, key: str, rect: QRectF, *, selected: bool = False
    ) -> QRectF | None:
        """独立泳道标题：仅保留色块 + 信号名（含同名区分） + 单位，不重复侧栏读数与按钮。"""
        if rect.height() < 20.0 or rect.width() < 60.0:
            return
        pal = theme_tokens.current()
        label = self.panel.signal_label(key)
        if key.startswith("calc/"):
            label = f"ƒ {label}"
        canvas = self.plot.canvas
        font = _scaled_font(canvas.font(), -1.8, weight=QFont.Weight.Medium)
        fm = QFontMetrics(font)
        max_pw = min(260.0, max(60.0, rect.width() - 16.0))
        elided = fm.elidedText(label, Qt.TextElideMode.ElideRight, int(max_pw - 24.0))
        pw = min(max_pw, float(fm.horizontalAdvance(elided) + 22.0))
        pill = QRectF(rect.left() + 6.0, rect.top() + 1.0, pw, 18.0)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        dot_r = QRectF(pill.left() + 5.5, pill.top() + 4.8, 8.4, 8.4)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(canvas.style(key).color))
        painter.drawRoundedRect(dot_r, 2.0, 2.0)

        painter.setFont(font)
        painter.setPen(QColor(pal.accent_soft_text if selected else pal.text_primary))
        painter.drawText(
            QRectF(pill.left() + 17.5, pill.top(), pill.width() - 20.5, pill.height()),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            elided,
        )
        more_rect: QRectF | None = None
        if selected and rect.width() >= 110.0:
            more_rect = QRectF(rect.right() - 22.0, rect.top() + 1.0, 18.0, 18.0)
            if more_rect.left() > pill.right() + 6.0:
                more_font = _scaled_font(canvas.font(), -1.0, weight=QFont.Weight.Bold)
                painter.setFont(more_font)
                painter.setPen(QColor(pal.text_secondary))
                painter.drawText(more_rect, int(Qt.AlignmentFlag.AlignCenter), "⋯")
            else:
                more_rect = None
        painter.restore()
        color_hit = QRectF(pill.left(), pill.top(), 18.0, pill.height())
        if more_rect is not None:
            return (color_hit, more_rect)
        return color_hit

    def lane_axes(self) -> list[dict]:
        """The current lanes and their editable ranges, including hidden members."""
        canvas = self.plot.canvas
        keys = canvas.keys()
        groups = canvas.axis_groups()
        visible = set(canvas.visible_keys())
        by_key = {key: group for group, members in groups.items() for key in members}
        result = []
        seen = set()
        for key in keys:
            group = by_key.get(key)
            if group and group in seen:
                continue
            if group:
                seen.add(group)
            members = groups[group] if group else [key]
            # Match the canvas union of all visible overrides. A hidden first
            # member must not determine the displayed limits of the whole group.
            active = [k for k in members if k in visible] or members
            locked = any(canvas.y_override(k) is not None for k in active)
            lo, hi = canvas.effective_y_range(active[0])
            result.append(dict(id=f"coaxis:{group}" if group else f"key:{key}",
                               label=group or self.panel.signal_label(key),
                               keys=members, lo=lo, hi=hi, locked=locked,
                               color=canvas.style(key).color))
        return result

    def _make_manager(self) -> None:
        w = self.window
        self.manager = QDialog(w)
        self.manager.setObjectName("sourceManager")
        self.manager.setAcceptDrops(True)
        self.manager.resize(960, 620)
        self.manager.setMinimumSize(700, 410)
        layout = QVBoxLayout(self.manager)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.management_split = QSplitter(Qt.Orientation.Horizontal, self.manager)
        self.management_split.setChildrenCollapsible(False)
        # Keep the collapsed library header at the top even when both sides are folded.
        library = QFrame()
        self.library_layout = QVBoxLayout(library)
        self.library_layout.setContentsMargins(0, 0, 0, 0)
        self.library_layout.setSpacing(0)
        self.library_layout.addWidget(w.dbc_side_panel, 1)
        self.library_layout.addStretch(int(w.is_sidebar_section_collapsed("dbc")))
        self.sources_host = workspace_sources.ManagerSourcesHost(w, w.preview_sidebar_splitter, self.management_split)
        self.management_split.addWidget(self.sources_host)
        self.management_split.addWidget(library)
        self.management_split.setStretchFactor(0, 1)
        self.management_split.setStretchFactor(1, 1)
        w.preview_sidebar_splitter.setSizes([250, 220])
        self.management_split.setSizes([360, 600])
        self.management_split.splitterMoved.connect(self._on_manager_split_moved)

        # Unified Signal Library facet filter row (Source/Channel + Unit)
        side_top = w.preview_search_edit.parentWidget()
        self.facet_bar = workspace_library.LibraryFacetBar(w.signal_proxy, side_top)
        if side_top is not None and side_top.layout() is not None:
            side_top.layout().addWidget(self.facet_bar)

        # Quick formula / variable creation button in Signal Library header
        dbc_head = w.btn_dbc_collapse.parentWidget()
        self.btn_add_formula = QToolButton(dbc_head)
        self.btn_add_formula.setObjectName("panelActionBtn")
        self.btn_add_formula.setText("ƒ+")
        self.btn_add_formula.setFixedSize(26, 26)
        self.btn_add_formula.setCursor(Qt.CursorShape.PointingHandCursor)
        if dbc_head is not None and dbc_head.layout() is not None:
            idx_add_dbc = dbc_head.layout().indexOf(w.preview_btn_add_dbc)
            dbc_head.layout().insertWidget(max(0, idx_add_dbc), self.btn_add_formula)

        layout.addWidget(self.management_split, 1)
        footer = QFrame(self.manager)
        row = QHBoxLayout(footer)
        row.setContentsMargins(14, 10, 14, 10)
        self.summary = QLabel(footer)
        self.summary.setMinimumWidth(0)
        self.summary.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.summary, 1)
        self.remove_external = QPushButton(footer)
        self.remove_external.setIcon(icons.icon("trash", size=14))
        self.remove_external.setAutoDefault(False)
        self.remove_external.clicked.connect(self._remove_library_selection)
        row.addWidget(self.remove_external)
        w.signal_view.selectionModel().currentChanged.connect(self._sync_remove_action)
        w.signal_proxy.modelReset.connect(self._sync_remove_action)
        self.parse = QPushButton(footer)
        self.parse.clicked.connect(w.start_parse_signals)
        QShortcut(QKeySequence("F5"), self.manager, activated=self.parse.click)
        self.done = QPushButton(footer)
        self.done.setObjectName("primaryBtn")
        self.done.setDefault(True)
        self.done.clicked.connect(self.manager.accept)
        row.addWidget(self.parse)
        row.addWidget(self.done)
        layout.addWidget(footer)
        # QDialog's automatic translation on Show would otherwise replay the
        # first (often empty) catalog and overwrite live counts / facet labels.
        for widget in (
            self.manager, self.parse, self.done, self.summary, self.btn_add_formula, self.remove_external,
            self.facet_bar.cmb_source, self.facet_bar.cmb_unit, self.facet_bar.btn_reset,
            w.btn_dbc_collapse, w.lbl_dbc_side_badge, w.lbl_blf_side_badge, w.lbl_external_side_badge,
        ):
            widget.setProperty("i18nSkip", True)
        self.sources_host.reflow_sections()

    def _library_selection(self):
        index = self.window.signal_view.currentIndex()
        source = self.window.external_sources.get(index.data(external_signal_tree.SOURCE_ID_ROLE))
        key = index.data(external_signal_tree.KEY_ROLE)
        return source, key

    def _sync_remove_action(self):
        rec, key = self._library_selection()
        # A recipe requires at least one column. Name the larger scope explicitly.
        column = bool(key and rec and not rec.is_merged and len(rec.recipe.get("columns", [])) > 1)
        self._remove_target = (rec.source_id, key if column else "") if rec else None
        self.remove_external.setVisible(rec is not None)
        self.remove_external.setEnabled(not self.window._is_export_or_preview_busy())
        self.remove_external.setText(_text("移除此信号…", "Remove signal…") if column
                                     else _text("移除整个数据源…", "Remove entire source…"))
        self.remove_external.setToolTip(_text("从工程的所有视图移除，保留原文件",
                                              "Remove from all views and keep the original file"))

    def _remove_library_selection(self):
        if self._remove_target:
            self.window._remove_library_external(*self._remove_target)

    def _apply_saved_manager_split(self) -> None:
        total_w = max(700, self.management_split.width() or self.manager.width())
        sw = min(self.sources_host.saved_width(), max(220, total_w - 340))
        self.management_split.setSizes([sw, max(340, total_w - sw)])

    def _on_manager_split_moved(self, *_args) -> None:
        sizes = self.management_split.sizes()
        if len(sizes) == 2 and sizes[0] >= 220:
            self.sources_host.set_saved_width(int(sizes[0]))
        self.save_layout_prefs()

    def refresh_library_facets(self) -> None:
        if hasattr(self, "facet_bar"):
            self.facet_bar.refresh_options(self.window.signal_model)

    def open_manager(self, *, focus_sources: bool = False) -> None:
        w = self.window
        if w.workspace_stack.currentWidget() is not w.preview_page:
            w.switch_workspace("preview", animate=False, persist=False)
        if self.clean:
            self.set_clean(False)
        if w.is_sidebar_section_collapsed("dbc"):
            w.set_sidebar_section_collapsed("dbc", False)
        self.sources_host.reflow_sections()
        self.refresh()
        first_show = not self._manager_shown
        self.manager.show()
        if first_show:
            self._manager_shown = True
            self._apply_saved_manager_split()
            self.sources_host.reflow_sections()
        self.manager.raise_()
        self.manager.activateWindow()
        if not focus_sources:
            w.preview_search_edit.setFocus()
            w.preview_search_edit.selectAll()

    def show_file_drop(self, urls=()) -> None:
        self._drop_hint = workspace_sources.describe_drop_urls(urls)[1]

    def _page_changed(self, _index) -> None:
        preview = self.window.workspace_stack.currentWidget() is self.window.preview_page
        proxy = self.window.signal_proxy
        if preview:
            proxy.set_source_filter(self._library_facets[0])
            proxy.set_unit_filter(self._library_facets[1])
            self.refresh_library_facets()
        else:
            self._library_facets = (proxy.source_filter(), proxy.unit_filter())
            proxy.set_source_filter("")
            proxy.set_unit_filter("")
            self.manager.hide()
            self.set_clean(False)
        if self.commands:
            self.commands.clean.setEnabled(preview)
            self.commands.top_button.setVisible(preview)
        self.refresh()

    def set_menu_visible(self, visible: bool) -> None:
        self.commands.menu_bar.setChecked(visible)
        self.commands.bars.sync()
        if not self._restoring_prefs:
            self.layout.save_prefs()

    def set_tabs_visible(self, visible: bool) -> None:
        self.commands.bars.set_tabs_open(visible)
        if not self._restoring_prefs:
            self.layout.save_prefs()

    def set_clean(self, enabled: bool) -> None:
        if enabled == self.clean:
            return
        self.clean = enabled
        self.commands.clean.setChecked(enabled)
        self.commands.menu_bar.setEnabled(not enabled)
        self.commands.view_bar.setEnabled(not enabled)
        self.commands.bars.sync()
        plot = self.plot
        if enabled:
            self.layout.enter_clean_mode()
        else:
            self.layout.exit_clean_mode()
        plot.set_clean_presentation(enabled)
        self.refresh()

    def reset_default_layout(self) -> None:
        self.layout.reset_default_layout()

    def shutdown(self) -> None:
        if hasattr(self, "layout") and self.layout is not None:
            self.layout.shutdown()
        if self.commands is not None:
            app = QApplication.instance()
            if app is not None:
                try:
                    app.removeEventFilter(self.commands)
                except RuntimeError:
                    pass

    def _manager_table_drop(self, event) -> bool:
        w = self.window
        if event.type() == QEvent.Type.DragLeave:
            if not self._drop_hint:
                return False
            w._clear_drag_feedback()
            self.refresh()
            event.accept()
            return True
        if not event.mimeData().hasUrls():
            return False
        paths, hint = workspace_sources.describe_drop_urls(event.mimeData().urls())
        targets = w._drag_targets_for_event(event)
        if not targets or not targets.external:
            if self._drop_hint:
                w._clear_drag_feedback()
                self.refresh()
            return False
        if event.type() == QEvent.Type.Drop:
            w._clear_drag_feedback()
            self.refresh()
            QTimer.singleShot(0, lambda: w._handle_external_files_drop(paths))
        elif hint != self._drop_hint:
            self._drop_hint = hint
            self.summary.setText(hint)
            w._expand_sidebar_for_drag(targets)
            w._set_group_drop_active("other", True)
        event.acceptProposedAction()
        return True

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove,
                            QEvent.Type.DragLeave, QEvent.Type.Drop) and obj.window() is self.manager:
            if self._manager_table_drop(event):
                return True
        if obj is self.panel and event.type() == QEvent.Type.Resize:
            self._sync_detail_label()
        elif obj is self.manager and event.type() in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Hide, QEvent.Type.Show):
            if event.type() in (QEvent.Type.Show, QEvent.Type.Hide):
                self.refresh()
                if event.type() == QEvent.Type.Show:
                    self.window._update_sidebar_compact_headers()  # noqa: SLF001
            if event.type() == QEvent.Type.Hide and not self._restoring_prefs:
                self.save_layout_prefs()
        elif obj is self.plot.legend_popover and event.type() == QEvent.Type.Show:
            self.window.btn_pin_sidebar.hide()
            self.panel.btn_collapse.hide()
            if self.window._preview_sidebar_open:
                self._restore_signal_bar = True
            self.window._set_preview_sidebar_open(False, animate=False)
        elif obj is self.plot and event.type() in (QEvent.Type.Hide, QEvent.Type.Show):
            self.plot.floating_hud.setVisible(event.type() == QEvent.Type.Show
                                              and self.plot.has_data() and not self.clean and "hide:bar" not in self.plot.hud_visible_tools())
        return super().eventFilter(obj, event)

    def _make_current(self) -> None:
        w = self.window
        panel = self.panel
        panel.set_pin_visible(False)
        panel.btn_style_toggle.hide()
        panel.chk_all_visible.hide()
        panel.use_workspace_columns()

        header = panel.btn_collapse.parentWidget()
        self.add = QToolButton(header)
        self.add.setObjectName("panelActionBtn")
        self.add.setFixedSize(24, 24)
        self.add.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add.clicked.connect(self.open_manager)
        # 左上角紧邻「信号」标题与计数放置 ＋ 入口
        header.layout().insertWidget(2, self.add)

        self.detail = QToolButton(header)
        self.detail.setObjectName("detailToggle")
        self.detail.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.detail.setIconSize(QSize(14, 14))
        self.detail.setFixedHeight(25)
        self.detail.setCursor(Qt.CursorShape.PointingHandCursor)
        self.detail.setCheckable(True)
        self.detail.clicked.connect(self._show_detail)
        header.layout().insertWidget(header.layout().indexOf(panel.btn_clear), self.detail)

        # 复用主窗口侧栏固定按钮与状态机，避免两套固定状态
        w.btn_pin_sidebar.setParent(header)
        w.btn_pin_sidebar.setFixedSize(24, 24)
        header.layout().addWidget(w.btn_pin_sidebar)
        w.btn_pin_sidebar.show()

        self.plot.legend_popover._title_key = "信号"  # noqa: SLF001
        self.plot.live_readouts.expanded_changed.connect(self._sync_detail)
        self.plot.live_readouts.btn_close.show()
        self.plot.live_readouts.close_requested.connect(lambda: self._show_detail(False))
        panel.list.library_signal_info = w.signal_drop_info
        panel.cross_lane_drop_requested.connect(self.apply_lane_drop)

        self.plot.legend_popover.installEventFilter(self)
        self.dock_current()

    def dock_current(self) -> None:
        side = self.window.preview_sidebar
        if self.panel.parentWidget() is not side:
            side.layout().insertWidget(0, self.panel, 1)
            self.panel.show()
        if getattr(self, "_restore_signal_bar", False):
            self._restore_signal_bar = False
            self.window._set_preview_sidebar_open(True, animate=False)
        self.panel.set_pin_visible(False)
        self.panel.set_popout_button_visible(True)
        self.window.btn_pin_sidebar.show()
        self.panel.btn_collapse.show()
        self.reflow()

    def _sync_detail_label(self) -> None:
        pw = self.panel.width()
        is_en = i18n.current_language() == "en"
        if self._narrow_hdr:
            self._narrow_hdr = pw < 304
        else:
            self._narrow_hdr = pw < 292
        icon_hi, icon_lo = (284, 274) if is_en else (252, 242)
        if self._icon_only_hdr:
            self._icon_only_hdr = pw < icon_hi
        else:
            self._icon_only_hdr = pw < icon_lo
        self.panel.lbl_count.setVisible(not self._narrow_hdr)
        self.panel.btn_clear.setVisible(not self._icon_only_hdr)
        self.detail.setText(_text("读数" if self._narrow_hdr else "详细读数", "Details"))
        self.detail.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly
                                       if self._icon_only_hdr else Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

    def reflow(self) -> None:
        self.library_layout.setStretch(1, int(self.window.is_sidebar_section_collapsed("dbc")))
        if hasattr(self, "sources_host"):
            self.sources_host.reflow_sections()
            if not self._restoring_prefs:
                self.save_layout_prefs()
        if self.panel.parentWidget() is self.window.preview_sidebar:
            self.panel.setMinimumHeight(135)
            self.panel.setMaximumHeight(16777215)
            self.window.preview_sidebar.layout().setAlignment(self.panel, Qt.AlignmentFlag(0))

    def lane_incompatibility(self, keys, targets):
        flags = {k: self.window.signal_drop_info(k) for k in (*keys, *targets)}
        return coaxis_incompatibility(
            keys, targets, enum_of_key={k: v[0] for k, v in flags.items()},
            missing_of_key={k: v[1] for k, v in flags.items()},
        )

    def apply_lane_drop(self, decision: DropDecision, payload: DragPayload) -> None:
        if not decision.allowed or decision.action in ("noop", "locked"):
            return
        w = self.window
        canvas = self.plot.canvas
        if payload.kind == "library":
            if any(w.signal_drop_info(k)[1] for k in payload.keys):
                return
            added = [k for k in payload.keys if w.ensure_signal_added_by_key(k)]
            if not added:
                return
            payload = DragPayload(kind="library", keys=added)

        base_order = list(self.panel.keys())
        for k in payload.keys:
            if k not in base_order:
                base_order.append(k)
        new_order, new_groups, new_weights = apply_drop_decision(
            decision,
            payload,
            canonical_order=base_order,
            axis_groups=canvas.axis_groups(),
            lane_weights=canvas.lane_weights(),
        )
        w.apply_lane_order(new_order, new_groups, new_weights)

    def _open_source_menu(self, gpos) -> None:
        if self.commands is not None:
            self.commands.exec_source_summary_menu(gpos)

    def load_layout_prefs(self) -> None:
        prefs = self.layout.load_prefs()
        self._restoring_prefs = True
        try:
            sec_heights = prefs.get("workspace_source_sections_sizes")
            if isinstance(sec_heights, dict):
                self.sources_host.set_saved_section_heights(sec_heights)
            sec_col = prefs.get("workspace_source_sections_collapsed")
            if isinstance(sec_col, dict):
                for name in ("blf", "other"):
                    if isinstance(sec_col.get(name), bool):
                        self.window.set_sidebar_section_collapsed(name, bool(sec_col[name]))
            m_geom = prefs.get("workspace_manager_geom")
            if isinstance(m_geom, dict):
                mw = int(m_geom.get("w") or 960)
                mh = int(m_geom.get("h") or 620)
                if "x" in m_geom and "y" in m_geom:
                    clamped = workspace_sources.clamp_rect_to_screens(
                        int(m_geom["x"]), int(m_geom["y"]), mw, mh
                    )
                    self.manager.setGeometry(clamped)
                else:
                    self.manager.resize(max(700, mw), max(410, mh))
            m_split = prefs.get("workspace_manager_split")
            if isinstance(m_split, list) and len(m_split) == 2:
                if int(m_split[0]) >= 220:
                    self.sources_host.set_saved_width(int(m_split[0]))
                self.management_split.setSizes([int(m_split[0]), int(m_split[1])])
            self.sources_host.reflow_sections()
        finally:
            self._restoring_prefs = False

    def save_layout_prefs(self) -> None:
        if self._restoring_prefs:
            return
        self.layout.save_prefs()
        if not self._manager_shown:
            return
        try:
            g = self.manager.geometry()
            geom_patch: dict = {"w": max(700, int(self.manager.width())), "h": max(410, int(self.manager.height()))}
            geom_patch.update(x=g.x(), y=g.y())
            split_sizes = [int(v) for v in self.management_split.sizes()]
            patch = {
                "workspace_manager_geom": geom_patch,
                "workspace_manager_split": split_sizes,
                "workspace_source_sections_sizes": self.sources_host.saved_section_heights(),
                "workspace_source_sections_collapsed": {
                    "blf": self.window.is_sidebar_section_collapsed("blf"),
                    "other": self.window.is_sidebar_section_collapsed("other"),
                },
            }
            theme_tokens.save_ui_prefs(patch)
        except Exception:  # noqa: BLE001
            pass

    def _show_detail(self, checked: bool) -> None:
        if self.plot.live_readouts.is_floating():
            self.plot.readout_popover.close()
        self.plot.set_live_readouts_expanded(checked)
        if not checked:
            self.plot.live_readouts.hide()
        self._sync_detail()

    def _sync_detail(self, *_args) -> None:
        table = self.plot.live_readouts
        has_plot = self.plot.has_data()
        self.detail.setEnabled(has_plot and not self.clean)
        self.detail.setChecked((not table.isHidden() or table.is_floating()) and has_plot)
        if not table.is_floating() and table.isVisible():
            self.plot.bottom_dock_changed()

    def _make_guide(self) -> None:
        w = self.window
        empty = self.plot.btn_empty_start.parentWidget()
        self.guide = QFrame(empty)
        self.guide.setObjectName("startGuide")
        layout = QVBoxLayout(self.guide)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.title = QLabel(self.guide)
        self.title.setObjectName("guideTitle")
        self.hint = QLabel(self.guide)
        self.hint.setObjectName("guideHint")
        for label in (self.title, self.hint):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(label)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.setContentsMargins(0, 12, 0, 0)
        row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addLayout(row)
        self.actions = []
        for glyph, zh, en, action in (
            ("folder-open", "打开工程", "Open project", w.open_fbc_project_dialog),
            ("folder-plus", "数据源与信号管理", "Data sources and signals", self.open_manager),
            ("table", "导入外部数据", "Import table", w.add_external_data_dialog),
        ):
            button = QPushButton(self.guide)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(action)
            row.addWidget(button)
            self.actions.append((button, glyph, zh, en))
        empty.layout().insertWidget(empty.layout().indexOf(self.plot.btn_empty_start), self.guide)
        self.original_labels = [
            child
            for child in empty.findChildren(QLabel)
            if child.parentWidget() is empty and child.objectName() in ("plotEmptyText", "hintLabel")
        ]

    def _needs_dbc(self, diag) -> bool:
        return bool(diag.unbound_channels) or (
            not self.window.dbc_by_channel
            and any(str(e.path).lower().endswith(".blf") for e in self.window.entries)
        )

    def refresh(self) -> None:
        w = self.window
        diag = workspace_sources.diagnose_sources(w)
        logs, dbcs, external = diag.logs, diag.dbcs, diag.externals
        loaded = bool(
            w.signal_model.rowCount() and any(ch.get("messages") for ch in w.channel_summary.values())
        ) or bool(external) or bool(diag.computed)

        need_dbc = self._needs_dbc(diag)
        summary = _text(
            f"{logs} 份日志  ·  {dbcs} 个 DBC  ·  {external} 个外部数据源",
            f"{logs} log{'s' if logs != 1 else ''}  ·  {dbcs} DBC  ·  {external} external source{'s' if external != 1 else ''}",
        )
        if diag.issues:
            summary += "  ·  " + " · ".join(diag.issues[:2])
        self._sync_remove_action()
        self.summary.setText(self._drop_hint or summary)
        self.summary.setToolTip(diag.tooltip())
        pal = theme_tokens.current()
        self.summary.setStyleSheet(
            f"color:{pal.error};" if diag.has_error else (f"color:{pal.warning};" if diag.has_issues else "")
        )
        busy = bool(w.scan_worker or w.dbc_worker or w.plot_worker)
        self.parse.setEnabled(bool(logs or dbcs) and not busy)
        self._sync_detail()
        active = self.plot.has_data()
        preview = w.workspace_stack.currentWidget() is w.preview_page
        self.plot.floating_hud.setVisible(active and preview and not self.clean and "hide:bar" not in self.plot.hud_visible_tools())
        if self.commands:
            self.commands.batch.setEnabled(active and preview and not busy and bool(self.plot.canvas.keys()))
        if active:
            return

        loading = not self.plot.btn_cancel_preview.isHidden()
        self.guide.setVisible(not loading)
        for label in self.original_labels:
            label.setVisible(loading)
        ready = self.plot.btn_empty_start.isEnabled()
        self.plot.btn_empty_start.setVisible(ready)
        if ready:
            title = _text(f"已选 {self.panel.count()} 个信号", f"{self.panel.count()} signals selected")
            hint = _text("点击开始预览，或在左侧添加信号。", "Start the preview or add signals on the left.")
        elif loaded:
            title = _text("选择要查看的信号", "Select signals")
            hint = _text("点击左侧加号打开信号库，勾选后开始预览。", "Use + to choose signals before previewing.")
        elif logs:
            title = _text("请绑定 DBC 数据库", "Bind a DBC database") if need_dbc else _text("解析日志", "Parse logs")
            hint = _text("在数据源管理窗口检查通道和信号定义，按 F5 解析。", "Check channels and press F5 to parse.")
        else:
            title = _text("打开工程或添加数据", "Open a project or add data")
            hint = _text("将文件拖入窗口，或从「文件」菜单添加日志与 DBC。", "Drop files here or use File to add logs and DBCs.")
        self.title.setText(title)
        self.hint.setText(hint)
        for button, glyph, _, _ in self.actions:
            button.setVisible(not ready and (glyph == "folder-plus" or not (logs or loaded)))
            button.setEnabled(not busy)

    def retranslate(self) -> None:
        w = self.window
        self.plot._empty_tab_picker.lbl_title.setText(_text("添加信号到当前视图", "Add signals to this view"))
        self.manager.setWindowTitle(_text("数据源与信号管理", "Data sources and signals"))
        self.parse.setText(_text("解析信号  F5", "Parse signals  F5"))
        self.done.setText(_text("完成", "Done"))
        self.add.setToolTip(_text("添加信号… (Ctrl+K)", "Add signals… (Ctrl+K)"))
        w.btn_source_pill.setText(_text("信号", "Signals"))
        w.btn_source_pill.setToolTip(_text("显示或隐藏信号栏 (Ctrl+B)", "Toggle signals sidebar (Ctrl+B)"))
        w.btn_pin_sidebar.setToolTip(
            _text(
                "已固定信号栏（点击取消固定，点击画布将自动收起）" if w._sidebar_pinned
                else "未固定信号栏（点击固定；当前点击画布自动收起）",
                "Signals sidebar pinned (click to unpin)" if w._sidebar_pinned
                else "Signals sidebar unpinned (click canvas to auto-hide)",
            )
        )
        w.btn_dbc_collapse.setText(_text("信号库", "Signal library"))
        self.btn_add_formula.setToolTip(_text("新建计算变量 / 公式信号 (ƒ)", "New computed variable / formula (ƒ)"))
        self.refresh_library_facets()
        self.panel.btn_sort.setToolTip(
            _text("排序当前信号（名称 / 单位 / Y / A / B / ΔY 快照）", "Sort current signals (name / unit / Y / A / B / ΔY snapshot)")
        )
        self.panel._sync_sort_header_labels()  # noqa: SLF001
        self.panel._sync_drag_lock_state()  # noqa: SLF001
        self.panel.sort_banner.sync_state(self.panel.sort_state())
        self.panel.btn_collapse.setText(_text("信号", "Signals"))
        self.panel.btn_collapse.setToolTip("")
        self.panel.edit_filter.setPlaceholderText(
            _text("筛选当前信号（名称 / 报文 / 通道）…", "Filter signals (name / message / channel)…")
        )
        self.panel._lbl_filter_empty.setText(_text("无匹配的当前信号", "No matching signals"))  # noqa: SLF001
        self.panel.btn_clear_filter.setText(_text("清除筛选", "Clear filter"))
        self.panel.btn_popout.setToolTip(_text("浮出信号栏，关闭后停靠回左侧", "Float signals. Close to dock on the left."))
        self.panel.refresh_tooltips()
        self.plot.legend_popover.apply_theme()
        self._sync_detail_label()
        self.detail.setToolTip(_text("查看 Y、C、A、B 和 ΔY 的完整读数", "Show Y, C, A, B and ΔY readings"))
        self.plot.canvas.set_empty_message(_text("在信号栏中勾选要显示的曲线", "Check curves in Signals"))
        hint = self.panel.findChild(QLabel, "selectedEmptyHint")
        if hint is not None:
            hint.setText(_text("点击上方 ＋ 选择信号", "Click + to select signals"))
        for button, _, zh, en in self.actions:
            button.setText(_text(zh, en))
        if self.commands:
            self.commands.retranslate()
        self.refresh()

    def apply_theme(self) -> None:
        pal = theme_tokens.current()
        for badge in (self.panel.lbl_count, self.window.lbl_blf_side_badge, self.window.lbl_external_side_badge):
            badge.setStyleSheet(
                f"background:transparent; border:0; padding:0; color:{pal.text_secondary}; font-size:11px;"
            )
        self.add.setIcon(icons.icon("plus", size=15, color=pal.accent))
        if hasattr(self, "facet_bar"):
            self.facet_bar.apply_theme()
        if self.commands:
            self.commands.apply_theme()
        self.detail.setStyleSheet(f"""
            QToolButton#detailToggle {{ padding:0 5px; border:0; border-radius:3px; color:{pal.accent_soft_text}; }}
            QToolButton#detailToggle:checked, QToolButton#detailToggle:hover, QToolButton#detailToggle:focus {{
                background:{pal.accent_soft_bg};
            }}
            QToolButton#detailToggle:disabled {{ color:{pal.text_muted}; }}
        """)
        self.guide.setStyleSheet(f"""
            QFrame#startGuide, QFrame#startGuide QLabel {{ background:transparent; border:0; }}
            QLabel#guideTitle {{ font-size:19px; font-weight:600; color:{pal.text_primary}; }}
            QLabel#guideHint {{ font-size:13px; color:{pal.text_secondary}; }}
            QPushButton {{
                background:{pal.surface}; color:{pal.text_primary}; padding:0 12px; min-height:32px;
                border:1px solid {pal.border}; border-radius:4px;
            }}
            QPushButton:hover, QPushButton:focus {{
                color:{pal.accent_soft_text}; border-color:{pal.accent}; background:{pal.accent_soft_bg};
            }}
        """)
        for button, glyph, _, _ in self.actions:
            button.setIcon(icons.icon(glyph, size=15, color=pal.accent))
        self.detail.setIcon(icons.icon("table", size=13, color=pal.accent))
        self.reflow()
