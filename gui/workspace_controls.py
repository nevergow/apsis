"""Workspace actions, terminology and floating toolbar grip."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QEvent, QObject, QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QCursor, QKeySequence, QPainterPath, QRegion
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLayout,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QTextEdit,
    QToolButton,
    QWidget,
)

try:
    import i18n, icons, theme_loader, theme_tokens, workspace_layout
    from workspace_plot_settings import PlotSettingsDialog
    from workspace_menus import WorkspaceMenus, text
except ImportError:
    from gui import i18n, icons, theme_loader, theme_tokens, workspace_layout
    from gui.workspace_plot_settings import PlotSettingsDialog
    from gui.workspace_menus import WorkspaceMenus, text


def is_text_input_widget(widget: QWidget | None) -> bool:
    """Return True if *widget* (or its parent) is an editable text or numeric input."""
    cur = widget
    while cur is not None:
        if isinstance(cur, (QLineEdit, QAbstractSpinBox, QTextEdit, QPlainTextEdit)):
            return True
        if isinstance(cur, QComboBox) and cur.isEditable():
            return True
        cur = cur.parentWidget()
    return False


def is_text_input_focused() -> bool:
    return is_text_input_widget(QApplication.focusWidget())


def is_item_view_focused() -> bool:
    cur = QApplication.focusWidget()
    while cur is not None:
        if isinstance(cur, QAbstractItemView):
            return True
        cur = cur.parentWidget()
    return False


_INPUT_PROTECTED_KEYS = {
    Qt.Key.Key_Left,
    Qt.Key.Key_Right,
    Qt.Key.Key_Up,
    Qt.Key.Key_Down,
    Qt.Key.Key_Home,
    Qt.Key.Key_End,
    Qt.Key.Key_Backspace,
    Qt.Key.Key_Delete,
}

_INPUT_EDIT_CTRL_KEYS = {
    Qt.Key.Key_A,
    Qt.Key.Key_C,
    Qt.Key.Key_V,
    Qt.Key.Key_X,
    Qt.Key.Key_Z,
    Qt.Key.Key_Y,
}


def should_route_key_to_input(event) -> bool:
    """True when a ShortcutOverride key event must go to the focused input instead of global shortcuts."""
    key = event.key()
    mods = event.modifiers()
    if key in _INPUT_PROTECTED_KEYS:
        return True
    has_ctrl = bool(mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier))
    has_alt = bool(mods & Qt.KeyboardModifier.AltModifier)
    if has_ctrl and not has_alt and key in _INPUT_EDIT_CTRL_KEYS:
        return True
    if not has_ctrl and not has_alt:
        txt = event.text()
        if txt and txt.isprintable():
            return True
    return False


class WorkspaceBars(QObject):
    """Keep restore controls reachable even when both top rows are hidden."""

    def __init__(self, ui, menu_action, view_action=None):
        super().__init__(ui)
        self.ui = ui
        self.menu_action = menu_action
        self.view_action = view_action
        self.tabs_open = True
        self._pointer_near_top = False
        window = ui.window
        self.menu = window.menuBar()
        self.tabs = window.global_top_bar
        self.central = window.centralWidget()
        self.corner = QWidget(self.menu)
        self.corner.setObjectName("workspaceMenuCorner")
        corner_row = QHBoxLayout(self.corner)
        corner_row.setSpacing(3)
        corner_row.setContentsMargins(2, 0, 6, 0)

        self.strip = QWidget(self.central)
        self.strip.setObjectName("workspaceCollapsedTopStrip")
        self.strip.setFixedHeight(24)
        strip_row = QHBoxLayout(self.strip)
        strip_row.setSpacing(4)
        strip_row.setContentsMargins(8, 0, 8, 0)
        strip_row.addStretch()

        self.menu.setCornerWidget(self.corner)
        self.central.layout().insertWidget(0, self.strip)

        def arrow(host, callback):
            btn = QToolButton(host)
            btn.setObjectName("topIconBtn")
            btn.setProperty("i18nSkip", True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setAutoRaise(True)
            btn.clicked.connect(callback)
            host.layout().addWidget(btn)
            return btn

        self.restore_tabs = arrow(self.corner, self.toggle_tabs)
        self.fold_menu = arrow(self.corner, menu_action.trigger)
        self.restore_menu = arrow(self.tabs, menu_action.trigger)
        self.fold_tabs = arrow(self.tabs, self.toggle_tabs)
        self.strip_menu = arrow(self.strip, menu_action.trigger)
        self.strip_tabs = arrow(self.strip, self.toggle_tabs)

        self.exit = QPushButton(self.central)
        self.exit.setObjectName("workspaceExitCleanBtn")
        self.exit.setProperty("i18nSkip", True)
        self.exit.setCursor(Qt.CursorShape.PointingHandCursor)
        self.exit.clicked.connect(lambda: ui.set_clean(False))
        self.exit.hide()
        self.intro = QTimer(self)
        self.intro.setSingleShot(True)
        self.intro.timeout.connect(self._update_exit)
        self.watch = QTimer(self)
        self.watch.timeout.connect(self._update_exit)
        self.retranslate()
        self.sync()

    def set_tabs_open(self, visible: bool) -> None:
        flag = bool(visible)
        if flag == self.tabs_open and (self.view_action is None or self.view_action.isChecked() == flag):
            return
        self.tabs_open = flag
        if self.view_action is not None and self.view_action.isChecked() != flag:
            self.view_action.blockSignals(True)
            try:
                self.view_action.setChecked(flag)
            finally:
                self.view_action.blockSignals(False)
        self.sync()

    def toggle_tabs(self):
        self.ui.set_tabs_visible(not self.tabs_open)

    def retranslate(self):
        pal = theme_tokens.current()
        for button, caption, label in (
            (self.fold_menu, "", text("折叠菜单栏 (F10)", "Collapse menu bar (F10)")),
            (self.fold_tabs, "", text("折叠视图栏", "Collapse view bar")),
            (self.restore_menu, text("菜单", "Menu"), text("展开菜单栏 (F10)", "Expand menu bar (F10)")),
            (self.restore_tabs, text("视图", "Views"), text("展开视图栏", "Expand view bar")),
            (self.strip_menu, text("菜单", "Menu"), text("展开菜单栏 (F10)", "Expand menu bar (F10)")),
            (self.strip_tabs, text("视图", "Views"), text("展开视图栏", "Expand view bar")),
        ):
            button.setText(caption)
            button.setToolTip(label)
            button.setAccessibleName(label)
            button.setIcon(
                icons.icon("chevron-down" if caption else "chevron-up", size=13, color=pal.text_secondary)
            )
            button.setToolButtonStyle(
                Qt.ToolButtonStyle.ToolButtonTextBesideIcon if caption else Qt.ToolButtonStyle.ToolButtonIconOnly
            )
            btn_h = 22 if button.parentWidget() in (self.strip, self.corner) else 26
            if caption:
                button.setStyleSheet(
                    f"QToolButton#topIconBtn {{ padding: 0 6px; color: {pal.text_secondary}; font-size: 11.5px; }}"
                    f"QToolButton#topIconBtn:hover {{ color: {pal.text_primary}; background: {pal.row_hover}; }}"
                )
                button.setMinimumSize(0, 0)
                button.setMaximumSize(16777215, 16777215)
                button.ensurePolished()
                btn_w = max(64, button.sizeHint().width() + 4, button.fontMetrics().horizontalAdvance(caption) + 34)
            else:
                btn_w = 24 if button.parentWidget() in (self.strip, self.corner) else 26
                button.setStyleSheet("")
            button.setFixedSize(btn_w, btn_h)
        self.strip.setStyleSheet(
            f"QWidget#workspaceCollapsedTopStrip {{ background: {pal.surface_header}; "
            f"border-bottom: 1px solid {pal.border}; }}"
        )
        self.exit.setIcon(icons.icon("minimize", size=13, color=pal.accent_soft_text))
        self.exit.setText(text("退出纯净模式  ·  Esc / F11", "Exit focus mode  ·  Esc / F11"))
        self.exit.setToolTip(text("退出纯净模式并恢复原顶部布局 (Esc / F11)", "Exit focus mode and restore bars (Esc / F11)"))
        self.exit.setStyleSheet(
            f"QPushButton#workspaceExitCleanBtn {{ background: {pal.surface}; color: {pal.text_primary}; "
            f"border: 1px solid {pal.accent}; border-radius: 13px; padding: 0 12px; min-height: 26px; max-height: 26px; "
            f"font-size: 11.5px; font-weight: 600; }}"
            f"QPushButton#workspaceExitCleanBtn:hover, QPushButton#workspaceExitCleanBtn:focus {{ "
            f"background: {pal.accent_soft_bg}; color: {pal.accent_soft_text}; border-color: {pal.accent}; }}"
        )
        self.exit.adjustSize()
        self._sync_corner_geometry()

    def _sync_corner_geometry(self) -> None:
        self.corner.layout().activate()
        target = self.corner.layout().sizeHint()
        if self.corner.size() != target:
            self.corner.setFixedSize(target)
            if self.menu.cornerWidget() is self.corner:
                self.menu.setCornerWidget(None)
                self.menu.setCornerWidget(self.corner)
                if self.menu.isVisible():
                    self.corner.show()
        self.menu.updateGeometry()

    def sync(self):
        menu = self.menu_action.isChecked()
        if self.view_action is not None and self.view_action.isChecked() != self.tabs_open:
            self.view_action.blockSignals(True)
            try:
                self.view_action.setChecked(self.tabs_open)
            finally:
                self.view_action.blockSignals(False)
        clean = self.ui.clean
        self.menu.setVisible(menu and not clean)
        self.tabs.setVisible(self.tabs_open and not clean)
        self.restore_tabs.setVisible(not self.tabs_open)
        self.restore_menu.setVisible(not menu)
        self.strip.setVisible(not (clean or menu or self.tabs_open))
        self._sync_corner_geometry()
        if clean:
            self._pointer_near_top = False
            self.intro.start(3000)
            self.watch.start(100)
            self._update_exit()
        else:
            self._pointer_near_top = False
            self.watch.stop()
            self.intro.stop()
            self.exit.hide()

    def on_pointer_pos(self, central_point: QPoint) -> None:
        if not self.ui.clean:
            return
        band_h = max(36, self.exit.height() + 14)
        self._pointer_near_top = (
            self.central.rect().contains(central_point) and central_point.y() < band_h
        )
        self._update_exit()

    def _update_exit(self):
        if not self.ui.clean:
            self.exit.hide()
            return
        self.exit.move(max(0, self.central.width() - self.exit.width() - 10), 4)
        band_h = max(36, self.exit.height() + 14)
        point = self.central.mapFromGlobal(QCursor.pos())
        cursor_top = self.central.rect().contains(point) and point.y() < band_h
        show = bool(
            self.intro.isActive()
            or self._pointer_near_top
            or cursor_top
            or self.exit.underMouse()
        )
        self.exit.setVisible(show)
        if show:
            self.exit.raise_()


class ToolbarGrip(QToolButton):
    """Move the original controls between their overlay and a floating tool window."""

    def __init__(self, plot) -> None:
        super().__init__(plot.floating_hud)
        self.plot = plot
        self.bar = plot.floating_hud
        self.setObjectName("hudQuickBtn")
        self.setText("⠿")
        self.setStyleSheet("QToolButton#hudQuickBtn {font-size:18px; padding:0; border:none;}")
        self.setFixedSize(22, 26)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        # A top-level layout would clamp a resize to yesterday's visible
        # tools before the Resize handler can remove any of them.
        self.bar.layout().setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.bar.layout().insertWidget(0, self)
        self.anchor: QPoint | None = None
        self.dragging = False
        self.bar.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Resize and self.bar.isWindow():
            self.plot._fit_detached_toolbar(event.size().width())
        if event.type() == QEvent.Type.Close and self.bar.isWindow():
            event.ignore()
            self.dock()
            return True
        return super().eventFilter(watched, event)

    def dock(self) -> None:
        if self.bar.isWindow():
            self.bar.setWindowFlags(Qt.WindowType.Widget)
            self.bar.setVisible("hide:bar" not in self.plot.hud_visible_tools())
            self.bar.raise_()
            self.plot.bottom_dock_changed()
            if hasattr(self.plot, "_sync_prototype_padding"):
                self.plot._sync_prototype_padding()  # noqa: SLF001

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.anchor = event.globalPosition().toPoint() - self.bar.mapToGlobal(QPoint())
            self.dragging = False
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self.anchor is None:
            return super().mouseMoveEvent(event)
        point = event.globalPosition().toPoint()
        target = point - self.anchor
        if not self.dragging:
            if (target - self.bar.mapToGlobal(QPoint())).manhattanLength() < QApplication.startDragDistance():
                return
            self.dragging = True
            if not self.bar.isWindow():
                self.bar.setWindowFlags(
                    Qt.WindowType.Tool
                    | Qt.WindowType.FramelessWindowHint
                    | Qt.WindowType.WindowDoesNotAcceptFocus
                )
                self.plot._fit_detached_toolbar(self.bar.screen().availableGeometry().width() - 24)
                self.bar.resize(self.bar.sizeHint())
                self.bar.show()
                if hasattr(self.plot, "_sync_prototype_padding"):
                    self.plot._sync_prototype_padding()  # noqa: SLF001
                self.grabMouse()
        screen = QApplication.screenAt(point)
        if screen:
            rect = screen.availableGeometry()
            target.setX(max(rect.left(), min(target.x(), rect.right() + 1 - self.bar.width())))
            target.setY(max(rect.top(), min(target.y(), rect.bottom() + 1 - self.bar.height())))
        else:
            clamped = workspace_layout.clamp_rect_to_screens(
                QRect(target, self.bar.size()), min_w=160, min_h=34
            )
            target = clamped.topLeft()
        self.bar.move(target)
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self.anchor is not None and event.button() == Qt.MouseButton.LeftButton:
            if self.mouseGrabber() is self:
                self.releaseMouse()
            self.anchor = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            if not self.dragging:
                self.dock()
            elif self.bar.isWindow():
                clamped = workspace_layout.clamp_rect_to_screens(
                    self.bar.geometry(), min_w=160, min_h=34
                )
                self.bar.move(clamped.topLeft())
            event.accept()
        else:
            super().mouseReleaseEvent(event)


# Limit terminology changes to fixed application commands. Object names, recent
# files, formula names and signal identifiers remain user data.
_LABELS = {
    "全选此报文信号": "选择报文中的全部信号",
    "取消此报文信号": "取消选择报文中的全部信号",
    "仅看此信号（独奏）": "仅显示此信号",
    "全选全部 INCA / MDF 信号": "选择全部 INCA / MDF 信号",
    "更换 DBC…": "重新绑定 DBC 数据库…",
    "打开 DBC 所在目录": "打开数据库所在文件夹",
    "设为 X-Y 横轴 (X)": "设为 X 轴信号",
    "设为 X-Y 纵轴 (Y)": "设为 Y 轴信号",
    "预览曲线": "加载波形",
    "清空全部文件": "移除全部日志",
    "排序方式": "日志排序",
    "撤销缩放 (Ctrl+Z)": "撤销缩放\tCtrl+Z",
    "重做缩放 (Ctrl+Y)": "重做缩放\tCtrl+Y",
    "添加 BLF": "添加日志文件…",
    "添加 DBC…": "绑定 DBC 数据库…",
    "移除选中文件": "移除选中的日志",
    "清空文件列表": "移除全部日志",
    "解析 BLF 文件": "扫描日志通道",
    "解析 DBC 信号": "解析信号定义",
    "查找信号…": "选择信号…",
    "配置": "预设",
    "标签页": "分析视图",
    "从已加载信号添加…": "添加信号…",
    "从已加载信号快速添加…": "添加信号…",
    "添加已加载信号…": "添加信号…",
    "新建计算信号 (ƒ)…": "新建计算信号…",
    "编辑计算公式 (ƒ)…": "编辑计算公式…",
    "编辑已定义公式": "编辑计算公式",
    "时间窗口导出": "按时间范围导出",
    "按当前波形视野批量导出…": "导出当前视窗…",
    "按 A/B 游标区间批量导出…": "导出 A/B 区间…",
    "PNG 截图": "波形图像",
    "复制截图 (Ctrl+Shift+C)": "复制波形图像\tCtrl+Shift+C",
    "保存波形截图 (PNG)…": "保存波形图像 (PNG)…",
    "导出当前时间窗口 (CSV)…": "导出当前视窗 (CSV)…",
    "左侧数据源栏": "信号栏",
    "实时读数栏": "详细读数",
    "面板显示": "工作区面板",
    "弹出独立图例浮窗": "浮动信号栏",
    "弹出坐标轴与视图浮窗": "浮动坐标轴设置",
    "底部概览缩略条": "时间概览",
    "车道": "独立泳道",
    "同单位": "按单位分组",
    "叠加多轴": "多轴叠加",
    "单轴": "单轴叠加",
    "恢复等高泳道": "均分泳道高度",
    "恢复等高": "均分泳道高度",
    "全量复位 (R)": "适配全部\tR",
    "全量复位": "适配全部",
    "适配时间轴 (X)": "适配时间轴\tX",
    "适配当前窗口 Y 轴": "适配 Y 轴",
    "开启单游尺 C": "显示 C 游标",
    "关闭单游尺 C": "隐藏 C 游标",
    "开启 A/B 游标测量": "显示 A/B 游标",
    "关闭 A/B 游标": "隐藏 A/B 游标",
    "展开坐标轴与视图设置": "坐标轴与视图…",
    "添加平行参考线…": "添加水平参考线…",
    "Y 值后显示单位": "显示单位",
    "仅看此曲线（独奏）": "仅显示此曲线",
    "在画布中隐藏": "隐藏曲线",
    "在画布中显示": "显示曲线",
    "曲线样式 / Y 轴 / 异常值剔除…": "绘图设置…",
    "快速修改颜色…": "曲线颜色…",
    "显示设置（自定义单位 / 小数位）…": "单位与显示精度…",
    "在 DBC 树中定位": "在信号库中定位",
    "移出已选信号": "移除信号",
    "清空全部已选": "移除全部信号",
    "快捷键速查…": "键盘快捷键…",
    "缓存目录与上限设置…": "缓存设置…",
}


class WorkspaceCommands(WorkspaceMenus, QObject):
    """Keep existing shortcuts and QAction handlers when changing presentation."""

    def __init__(self, ui, file_menu, view_menu, analysis_menu, formula, events, dbc) -> None:
        super().__init__(ui)
        self.ui = ui
        self.window = ui.window
        self.labels = []
        self.formula = formula
        self.events = events
        self.grip = ToolbarGrip(ui.plot)
        self.manager = self._command(
            "数据源与信号管理…",
            "Data sources and signals…",
            ui.open_manager,
            "Ctrl+Shift+D",
            "folder-open",
        )
        first = file_menu.actions()[0]
        file_menu.insertAction(first, self.manager)
        file_menu.insertSeparator(first)
        if hasattr(self.window, "_top_menu_data") and dbc in self.window._top_menu_data.actions():
            self.window._top_menu_data.removeAction(dbc)
        file_menu.insertAction(file_menu.actions()[file_menu.actions().index(first) + 1], dbc)

        self.batch = self._command(
            "绘图设置…",
            "Plot settings…",
            self.show_batch,
            "",
            "sliders-h",
        )
        analysis_menu.addSeparator()
        analysis_menu.addAction(self.batch)
        self.restore_hud = self._command("显示浮动工具栏", "Show floating toolbar",
                                         lambda: ui.plot.set_hud_tool_visible("hide:bar", False))
        view_menu.addAction(self.restore_hud)
        view_menu.aboutToShow.connect(self._sync_toolbar_action)

        first = view_menu.actions()[0]
        self.menu_bar = self._command("显示菜单栏", "Show menu bar", ui.set_menu_visible, "F10")
        self.menu_bar.setCheckable(True)
        self.menu_bar.setChecked(True)
        self.view_bar = self._command("显示视图栏", "Show view bar", ui.set_tabs_visible)
        self.view_bar.setCheckable(True)
        self.view_bar.setChecked(True)
        self.clean = self._command("纯净模式", "Focus mode", ui.set_clean, "F11")
        self.clean.setCheckable(True)
        self.dock = self._command("工具栏归位", "Dock plot toolbar", self.grip.dock)
        self.reset_layout = self._command(
            "恢复默认布局",
            "Reset default layout",
            ui.reset_default_layout,
            "",
            "undo",
        )
        for action in (self.clean, self.menu_bar, self.view_bar, self.dock, self.reset_layout):
            view_menu.insertAction(first, action)
        self.time_menu = QMenu(view_menu)
        view_menu.insertMenu(first, self.time_menu)
        self.labels.append((self.time_menu.menuAction(), "时间轴格式", "Time axis format"))
        self.time_menu.aboutToShow.connect(lambda: ui.plot.canvas.populate_time_format_menu(self.time_menu))
        view_menu.aboutToShow.connect(
            lambda: self.time_menu.setEnabled(ui.plot.x_mode() == "time" and ui.plot.has_data())
        )
        view_menu.insertSeparator(first)

        # Expose auxiliary panels (Event Search & Event Annotations) consistently under View -> Panels
        panels_menu = getattr(self.window, "_menu_panels", None)
        if panels_menu is not None:
            panels_menu.addSeparator()
            panels_menu.addAction(events)
            ann_act = getattr(self.window, "_menu_annotation_manage", None)
            if ann_act is not None:
                panels_menu.addAction(ann_act)
            panels_menu.addSeparator()
            panels_menu.addAction(self.reset_layout)

        self.top_button = QToolButton(self.window.global_top_bar)
        self.top_button.setObjectName("topIconBtn")
        self.top_button.setDefaultAction(self.clean)
        self.top_button.setFixedSize(26, 26)
        self.window.global_top_bar.layout().addWidget(self.top_button)
        self.bars = WorkspaceBars(ui, self.menu_bar, self.view_bar)
        self.window.global_top_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.window.global_top_bar.customContextMenuRequested.connect(self._bar_menu)

        self.window.selected_panel.batch_action = self.batch
        self.window.selected_panel.context_menu_handler = self.exec_signal_menu
        self.window.menuBar().actions()[1].setText(text("预设", "Presets"))
        self.retranslate()
        QApplication.instance().installEventFilter(self)

    def _sync_toolbar_action(self):
        self.restore_hud.setVisible("hide:bar" in self.ui.plot.hud_visible_tools())

    def populate_hud_more_menu(self, menu: QMenu) -> None:
        """Populate analysis tool entries inside the floating HUD's existing three-dot (⋮) menu."""
        w = self.window
        if hasattr(w, "_sync_command_menu_state"):
            w._sync_command_menu_state()  # noqa: SLF001
        plot = self.ui.plot
        menu.addAction(self.events)
        ann_act = getattr(w, "_menu_annotation_manage", None)
        if ann_act is not None:
            menu.addAction(ann_act)
        act_add_ann = getattr(w, "_menu_annotation_add", None)
        if act_add_ann is not None:
            menu.addAction(act_add_ann)
        menu.addSeparator()
        act_detail = menu.addAction(icons.icon("table", size=14), text("详细读数", "Detailed readouts"))
        act_detail.setProperty("i18nSkip", True)
        act_detail.setCheckable(True)
        act_detail.setChecked(plot.live_readouts.is_expanded() or plot.live_readouts.is_floating())
        act_detail.setEnabled(plot.has_data())
        act_detail.triggered.connect(lambda checked=False: self.ui._show_detail(bool(checked)))  # noqa: SLF001
        menu.addSeparator()
        menu.addAction(self.formula)
        if hasattr(w, "_menu_stats"):
            menu.addAction(w._menu_stats)
        menu.addAction(self.batch)

    def _command(self, zh, en, callback, shortcut="", glyph=""):
        action = QAction(self.window)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        if glyph:
            action.setIcon(icons.icon(glyph, size=14))
        action.triggered.connect(callback)
        self.window.addAction(action)
        self.labels.append((action, zh, en))
        return action

    def _bar_menu(self, point) -> None:
        bar = self.window.global_top_bar
        menu = QMenu(bar)
        menu.addActions([self.menu_bar, self.view_bar, self.clean, self.dock])
        menu.addSeparator()
        menu.addAction(self.reset_layout)
        menu.exec(bar.mapToGlobal(point))
        menu.deleteLater()

    def open_add_signals(self) -> None:
        """优先打开当前会话的快速加信号选择框；若无候选或尚未建会话则进入信号库管理窗，绝不重复解码。"""
        w = self.window
        candidates, other_tabs = w._collect_quick_loaded_candidates()
        if self.ui.plot.has_data() and (candidates or other_tabs):
            w._open_quick_add_loaded_dialog()
        else:
            self.ui.open_manager()

    def current_view_title(self) -> str:
        w = self.window
        return w.active_view_tab().title

    def open_plot_settings(
        self,
        *,
        category: str = "curves",
        selected_keys: list[str] | None = None,
        focus_key: str | None = None,
        focus_axis_id: str | None = None,
    ) -> None:
        if not self.batch.isEnabled():
            return
        keys = selected_keys if selected_keys is not None else self.ui.panel.highlighted_keys()
        dialog = PlotSettingsDialog(
            self.ui.plot,
            view_title=self.current_view_title(),
            selected_keys=keys,
            focus_key=focus_key,
            focus_axis_id=focus_axis_id,
            initial_category=category,
            on_add_signals=self.ui.open_manager,
            parent=self.window,
        )
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def show_batch(self, *_args) -> None:
        self.open_plot_settings(category="curves")

    # ---------------------------------------- Grouped Context Menus (5, 13) --
    def retranslate(self) -> None:
        for action, zh, en in self.labels:
            action.setText(text(zh, en))
        self.window.menuBar().actions()[1].setText(text("预设", "Presets"))
        self.clean.setIcon(icons.icon("maximize", size=15))
        self.clean.setToolTip(text("纯净模式 · F11 切换，Esc 返回", "Focus mode · F11 to toggle, Esc to exit"))
        self.grip.setToolTip(text("按住拖动工具栏，单击浮动手柄归位", "Drag to float the toolbar. Click to dock."))
        self.ui.plot.btn_hud_customize.setToolTip(
            text("更多分析工具与工具栏选项", "More analysis tools and toolbar options")
        )
        self.apply_theme()

    def apply_theme(self) -> None:
        pal = theme_tokens.current()
        self.bars.retranslate()
        assets = theme_loader._resolve_ui_assets_dir(pal.mode)  # noqa: SLF001
        self.check_style = ""
        if assets:
            path = (assets / "check.png").as_posix()
            self.check_style = (
                "QMenu::indicator:exclusive:checked,QMenu::indicator:non-exclusive:checked {"
                f"image:url({path});background:{pal.accent};border:1px solid {pal.accent};border-radius:3px;}}"
            )

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        et = event.type()
        if et == QEvent.Type.ShortcutOverride and isinstance(obj, QWidget):
            if is_text_input_widget(obj) and should_route_key_to_input(event):
                event.accept()
                return True
        if self.ui.clean and et == QEvent.Type.MouseMove and isinstance(obj, QWidget) and obj.window() is self.window:
            local_pt = obj.mapTo(self.window.centralWidget(), event.position().toPoint())
            self.bars.on_pointer_pos(local_pt)
        if et in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress) and event.key() == Qt.Key.Key_Escape:
            if isinstance(obj, QWidget) and not QApplication.activePopupWidget():
                focus_w = QApplication.focusWidget()
                if is_text_input_widget(focus_w) and focus_w.window() is self.window:
                    event.accept()
                    if et == QEvent.Type.KeyPress:
                        focus_w.clearFocus()
                    return True
                if self.ui.clean and obj.window() is self.window:
                    event.accept()
                    if et == QEvent.Type.KeyPress:
                        self.ui.set_clean(False)
                    return True
        if isinstance(obj, QMenu) and et in (QEvent.Type.MouseButtonRelease, QEvent.Type.KeyPress):
            action = obj.actionAt(event.position().toPoint()) if et == QEvent.Type.MouseButtonRelease else obj.activeAction()
            toggle = (event.button() == Qt.MouseButton.LeftButton if et == QEvent.Type.MouseButtonRelease
                      else event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter))
            if (toggle and action and action.isEnabled() and action.isCheckable()
                    and (action.property("keepOpen") or obj.property("multiSelect"))):
                action.trigger()
                return True
        if et in (QEvent.Type.Show, QEvent.Type.Resize) and isinstance(obj, QMenu):
            owner = obj.parentWidget()
            while owner is not None and owner is not self.window:
                owner = owner.parentWidget()
            if owner is None:
                return False
            # QSS rounds the border but the native popup can still paint
            # opaque corners. Clip the actual popup after its final layout.
            shape = QPainterPath()
            shape.addRoundedRect(QRectF(obj.rect()), 7, 7)
            obj.setMask(QRegion(shape.toFillPolygon().toPolygon()))
            if et == QEvent.Type.Resize:
                return False
            if obj.property("prototypeCheckStyle") != self.check_style:
                obj.setProperty("prototypeCheckStyle", self.check_style)
                obj.setStyleSheet(self.check_style)
            for action in obj.actions():
                if action.isCheckable():
                    action.setIconVisibleInMenu(False)
                if action.isSeparator() or action.property("i18nSkip") or action.data() is not None:
                    continue
                label = action.text()
                if i18n.current_language() != "en" and label in _LABELS:
                    action.setProperty("workspaceSourceText", label)
                    action.setText(_LABELS[label])
                elif i18n.current_language() == "en" and action.property("workspaceSourceText"):
                    src = action.property("workspaceSourceText")
                    en_txt = i18n.tr(_LABELS.get(src, src))
                    if i18n.has_cjk(en_txt):
                        en_txt = i18n.tr(src)
                    action.setText(en_txt)
        return False
