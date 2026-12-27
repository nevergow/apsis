"""Phase 1 review layout. Reuse the live signal tree, selection and plot session."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSplitter, QToolButton, QVBoxLayout,
)

try:
    import event_search_dock
    import i18n
    import icons
    import theme_tokens
    from plot_format import _scaled_font
    from workspace_controls import WorkspaceCommands, text as _text
except ImportError:
    from gui import event_search_dock, i18n, icons, theme_tokens
    from gui.plot_format import _scaled_font
    from gui.workspace_controls import WorkspaceCommands, text as _text


class WorkspacePrototype(QObject):
    """Review-only composition. The main window retains all business actions."""

    def __init__(self, window) -> None:
        super().__init__(window)
        self.window = window
        self.plot = window.preview_workspace
        self.panel = window.selected_panel
        self.clean = False
        self.commands = None
        self._narrow_hdr = False
        self._icon_only_hdr = False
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
        window.external_data_panel.count_changed.connect(self.refresh)
        self.plot.session_changed.connect(self.refresh)
        window.workspace_stack.currentChanged.connect(self._page_changed)
        self.plot.installEventFilter(self)
        self.panel.installEventFilter(self)
        self.apply_theme()
        self.retranslate()

    def install_commands(self, *menus) -> None:
        self.commands = WorkspaceCommands(self, *menus)
        self.refresh()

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
        painter.restore()
        return QRectF(pill.left(), pill.top(), 18.0, pill.height())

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
        self.manager.resize(940, 600)
        self.manager.setMinimumSize(700, 410)
        layout = QVBoxLayout(self.manager)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.management_split = QSplitter(Qt.Orientation.Horizontal, self.manager)
        self.management_split.setChildrenCollapsible(False)
        self.management_split.addWidget(w.preview_sidebar_splitter)
        self.management_split.addWidget(w.dbc_side_panel)
        w.preview_sidebar_splitter.setSizes([270, 220])
        self.management_split.setSizes([360, 580])
        layout.addWidget(self.management_split, 1)
        footer = QFrame(self.manager)
        row = QHBoxLayout(footer)
        row.setContentsMargins(14, 10, 14, 10)
        self.summary = QLabel(footer)
        row.addWidget(self.summary, 1)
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

    def open_manager(self) -> None:
        w = self.window
        if w.workspace_stack.currentWidget() is not w.preview_page:
            w.switch_workspace("preview", animate=False, persist=False)
        if self.clean:
            self.set_clean(False)
        if w.is_sidebar_section_collapsed("dbc"):
            w.set_sidebar_section_collapsed("dbc", False)
        self.refresh()
        self.manager.show()
        self.manager.raise_()
        self.manager.activateWindow()
        w.preview_search_edit.setFocus()
        w.preview_search_edit.selectAll()

    def _page_changed(self, _index) -> None:
        preview = self.window.workspace_stack.currentWidget() is self.window.preview_page
        if not preview:
            self.manager.hide()
            self.set_clean(False)
        if self.commands:
            self.commands.clean.setEnabled(preview)
            self.commands.top_button.setVisible(preview)
        self.refresh()

    def set_menu_visible(self, visible: bool) -> None:
        self.commands.menu_bar.setChecked(visible)
        self.commands.bars.sync()

    def set_tabs_visible(self, visible: bool) -> None:
        self.commands.bars.set_tabs_open(visible)

    def set_clean(self, enabled: bool) -> None:
        if enabled == self.clean:
            return
        self.clean = enabled
        self.commands.clean.setChecked(enabled)
        self.commands.menu_bar.setEnabled(not enabled)
        self.commands.view_bar.setEnabled(not enabled)
        self.commands.bars.sync()
        events = self.window.event_search
        plot = self.plot
        if enabled:
            self.manager.hide()
            self._had_events = events.mode() == event_search_dock.MODE_DOCK
            self._had_detail = plot.live_readouts.is_expanded() and not plot.live_readouts.is_floating()
            if self._had_events:
                events.hide_panel()
            if self._had_detail:
                plot.set_live_readouts_expanded(False)
        else:
            if self._had_detail and plot.has_data():
                plot.set_live_readouts_expanded(True)
            if self._had_events and plot.has_data():
                events.show_panel(event_search_dock.MODE_DOCK)
        plot.set_clean_presentation(enabled)
        self.refresh()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self.panel and event.type() == QEvent.Type.Resize:
            self._sync_detail_label()
        elif obj is self.plot.legend_popover and event.type() == QEvent.Type.Show:
            self.window.btn_pin_sidebar.hide()
            self.panel.btn_collapse.hide()
            self.return_panel.show()
        elif obj is self.plot and event.type() in (QEvent.Type.Hide, QEvent.Type.Show):
            self.plot.floating_hud.setVisible(event.type() == QEvent.Type.Show
                                              and self.plot.has_data() and not self.clean)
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
        self.return_panel = QPushButton(self.window.preview_sidebar)
        self.return_panel.clicked.connect(self.plot.legend_popover.close)
        self.return_panel.hide()
        self.window.preview_sidebar.layout().insertWidget(0, self.return_panel)
        self.plot.legend_popover.installEventFilter(self)
        self.dock_current()

    def dock_current(self) -> None:
        side = self.window.preview_sidebar
        if self.panel.parentWidget() is not side:
            side.layout().insertWidget(0, self.panel, 1)
            self.panel.show()
        self.return_panel.hide()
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
        icon_hi, icon_lo = (276, 266) if is_en else (252, 242)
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
        if self.panel.parentWidget() is self.window.preview_sidebar:
            self.panel.setMinimumHeight(135)
            self.panel.setMaximumHeight(16777215)
            self.window.preview_sidebar.layout().setAlignment(self.panel, Qt.AlignmentFlag(0))

    def _show_detail(self, checked: bool) -> None:
        if self.plot.live_readouts.is_floating():
            self.plot.readout_popover.close()
        self.plot.set_live_readouts_expanded(checked)
        self._sync_detail()

    def _sync_detail(self, *_args) -> None:
        table = self.plot.live_readouts
        has_plot = self.plot.has_data()
        self.detail.setEnabled(has_plot and not self.clean)
        self.detail.setChecked((table.is_expanded() or table.is_floating()) and has_plot)
        if not table.is_floating() and not table.is_expanded():
            if table.isVisible():
                table.hide()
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

    def _needs_dbc(self) -> bool:
        w = self.window
        return not w.dbc_by_channel and any(str(e.path).lower().endswith(".blf") for e in w.entries)

    def refresh(self) -> None:
        w = self.window
        logs, dbcs = len(w.entries), len(w.dbc_by_channel)
        ext_records = w.external_sources.list_sources()
        external = len(ext_records)
        loaded = bool(
            w.signal_model.rowCount() and any(ch.get("messages") for ch in w.channel_summary.values())
        ) or bool(external)

        ext_bad = sum(1 for r in ext_records if getattr(r, "status", "ready") in ("pending", "missing", "error"))
        need_dbc = self._needs_dbc()
        summary = _text(f"{logs} 份日志  ·  {dbcs} 个 DBC  ·  {external} 个外部数据源",
                        f"{logs} logs  ·  {dbcs} DBC  ·  {external} external sources")
        if need_dbc:
            summary += _text("  ·  待绑定 DBC", "  ·  Bind DBC")
        if ext_bad:
            summary += _text(f"  ·  {ext_bad} 项待处理", f"  ·  {ext_bad} issues")
        self.summary.setText(summary)
        self.summary.setStyleSheet(f"color:{theme_tokens.current().warning};" if need_dbc or ext_bad else "")
        busy = bool(w.scan_worker or w.dbc_worker or w.plot_worker)
        self.parse.setEnabled(bool(logs or dbcs) and not busy)
        self._sync_detail()
        active = self.plot.has_data()
        preview = w.workspace_stack.currentWidget() is w.preview_page
        self.plot.floating_hud.setVisible(active and preview and not self.clean)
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
        self.return_panel.setText(_text("停靠信号栏", "Dock signals"))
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
        self.panel.btn_collapse.setText(_text("信号", "Signals"))
        self.panel.btn_collapse.setToolTip("")
        self.panel._lbl_name_col.setText(_text("信号", "Signal"))  # noqa: SLF001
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
