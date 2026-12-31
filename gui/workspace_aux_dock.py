"""Unified non-modal auxiliary tool docks & shared event context menu (Phase 3)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

try:
    import event_annotations as ea
    import i18n
    import icons as ui_icons
    import theme_tokens
    import workspace_layout
    from plot_view_panel_window import ViewRefFloatingWindow
except ImportError:
    from gui import event_annotations as ea, i18n, icons as ui_icons, theme_tokens, workspace_layout
    from gui.plot_view_panel_window import ViewRefFloatingWindow


PREF_KEY_ANNOTATIONS = "annotations_dock"
MODE_HIDDEN, MODE_DOCK, MODE_FLOAT = "hidden", "dock", "float"
DEFAULT_ANN_DOCK_HEIGHT = 148
MIN_ANN_DOCK_HEIGHT = 108
GRIP_H = 5
COMPACT_H = 32


def _tr(zh: str, en: str) -> str:
    return en if i18n.current_language() == "en" else zh


def populate_event_context_menu(
    menu: QMenu,
    *,
    start: float,
    end: float,
    on_locate: Callable[[], None] | None = None,
    on_set_ab: Callable[[float, float], None] | None = None,
    on_add_annotation: Callable[[], None] | None = None,
    on_edit_annotation: Callable[[], None] | None = None,
    on_delete_annotation: Callable[[], None] | None = None,
    on_export_csv: Callable[[float, float], None] | None = None,
    on_export_batch: Callable[[float, float], None] | None = None,
    on_export_all_events: Callable[[], None] | None = None,
    has_data: bool = True,
) -> dict[Any, Callable[[], None]]:
    """Populate consistent Event actions (locate / annotate / edit / delete / A-B / export range)."""
    dispatch: dict[Any, Callable[[], None]] = {}

    def _add(target_menu: QMenu, label: str, fn: Callable[[], None], *, icon_name: str = "", enabled: bool = True):
        act = (
            target_menu.addAction(ui_icons.icon(icon_name, size=14), label)
            if icon_name
            else target_menu.addAction(label)
        )
        act.setProperty("i18nSkip", True)
        act.setEnabled(bool(enabled))
        dispatch[act] = fn
        return act

    if callable(on_locate):
        _add(menu, _tr("定位到此事件", "Locate event"), on_locate, icon_name="search", enabled=has_data)
    if callable(on_set_ab):
        _add(
            menu,
            _tr("设为 A/B 游标范围", "Set as A/B cursor range"),
            lambda a=start, b=end: on_set_ab(a, b),
            icon_name="ruler",
            enabled=has_data,
        )

    if any(callable(cb) for cb in (on_add_annotation, on_edit_annotation, on_delete_annotation)):
        if dispatch:
            menu.addSeparator()
        if callable(on_add_annotation):
            _add(menu, _tr("添加到事件标注…", "Add to annotations…"), on_add_annotation, icon_name="bookmark")
        if callable(on_edit_annotation):
            _add(menu, _tr("编辑此标注…", "Edit annotation…"), on_edit_annotation, icon_name="edit")
        if callable(on_delete_annotation):
            _add(menu, _tr("删除此标注", "Delete annotation"), on_delete_annotation, icon_name="trash")

    if any(callable(cb) for cb in (on_export_csv, on_export_batch, on_export_all_events)):
        if dispatch:
            menu.addSeparator()
        exp_sub = menu.addMenu(ui_icons.icon("table", size=14), _tr("导出时间段", "Export time range"))
        exp_sub.menuAction().setProperty("i18nSkip", True)
        if callable(on_export_csv):
            _add(
                exp_sub,
                _tr("导出此时间段 (CSV)…", "Export event range (CSV)…"),
                lambda a=start, b=end: on_export_csv(a, b),
                icon_name="table",
                enabled=has_data,
            )
        if callable(on_export_batch):
            _add(
                exp_sub,
                _tr("按此时间段批量导出…", "Batch export event range…"),
                lambda a=start, b=end: on_export_batch(a, b),
                icon_name="export-up",
                enabled=has_data,
            )
        if callable(on_export_all_events):
            exp_sub.addSeparator()
            _add(exp_sub, _tr("导出全部事件 (CSV)…", "Export all events (CSV)…"), on_export_all_events)

    return dispatch


@dataclass
class AnnotationDockHost:
    """Callbacks connecting the non-modal Event Annotations panel to MainWindow / PlotWorkspace."""

    store: Callable[[], ea.AnnotationStore]
    has_data: Callable[[], bool]
    default_range: Callable[[], tuple[float, float]]
    locate: Callable[[float, float], bool]
    highlight: Callable[[float | None, float | None], None]
    set_ab_range: Callable[[float, float], None] | None = None
    export_range_csv: Callable[[float, float], None] | None = None
    export_range_batch: Callable[[float, float], None] | None = None
    quiet_dialogs: Callable[[], bool] = lambda: False
    time_canvas: Callable[[], Any] = lambda: None
    by_condition: Callable[[], None] | None = None


class AnnotationDockWindow(ViewRefFloatingWindow):
    """Resizable, multi-screen-safe floating host for the non-modal Event Annotations panel."""

    MIN_WIDTH = 440
    MAX_WIDTH = 8192
    MIN_HEIGHT = 200
    MAX_HEIGHT = 8192

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, title_key="事件标注", default_width=760, default_height=340)
        self.setObjectName("viewStylePopover")
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)

    def present(self) -> None:
        if not self._user_moved:
            self.sync_hosted_size()
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()


class _AuxDockGrip(QFrame):
    """Top vertical drag grip for docked auxiliary tool panels."""

    dragged = Signal(int)

    def __init__(self, owner: "_AnnotationDockContainer") -> None:
        super().__init__(owner)
        self._owner = owner
        self._press_y = 0
        self._press_h = 0
        self.setObjectName("eventSearchGrip")
        self.setFixedHeight(GRIP_H)
        self.setCursor(Qt.CursorShape.SizeVerCursor)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self._press_y = int(event.globalPosition().y())
        self._press_h = self._owner.height()
        event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.dragged.emit(self._press_h + self._press_y - int(event.globalPosition().y()))
            event.accept()


class _AnnotationDockContainer(QWidget):
    height_changed = Signal()

    def __init__(self, panel: "AnnotationDockPanel", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("annotationDockContainer")
        self.panel = panel
        self._height = DEFAULT_ANN_DOCK_HEIGHT
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.grip = _AuxDockGrip(self)
        self.grip.dragged.connect(self.set_dock_height)
        lay.addWidget(self.grip)
        lay.addWidget(panel, 1)
        self.apply_height()

    def dock_height(self) -> int:
        return self._height

    def set_dock_height(self, value: int) -> None:
        parent_h = self.parentWidget().height() if self.parentWidget() else 900
        limit = max(MIN_ANN_DOCK_HEIGHT, int(parent_h * 0.6))
        self._height = max(MIN_ANN_DOCK_HEIGHT, min(limit, int(value)))
        self.apply_height()
        self.height_changed.emit()

    def apply_height(self) -> None:
        compact = self.panel.is_collapsed()
        self.grip.setVisible(not compact)
        if compact:
            self.setFixedHeight(COMPACT_H)
        else:
            self.setFixedHeight(max(MIN_ANN_DOCK_HEIGHT, self._height))


class AnnotationDockPanel(QFrame):
    """Non-modal Event Annotations auxiliary panel sharing Event Search's interaction grammar."""

    dock_toggle_requested = Signal()
    close_requested = Signal()
    collapse_toggled = Signal(bool)
    state_changed = Signal()

    def __init__(self, host: AnnotationDockHost, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("annotationDockPanel")
        self._host = host
        self._collapsed = False
        self._floating = False
        self._rows: list[ea.Annotation] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Header bar matching Event Search & Live Readouts chrome
        self.header = QFrame(self)
        self.header.setObjectName("annotationDockBar")
        self.header.setFixedHeight(32)
        h_lay = QHBoxLayout(self.header)
        h_lay.setContentsMargins(8, 0, 6, 0)
        h_lay.setSpacing(4)

        self.btn_collapse = QToolButton(self.header)
        self.btn_collapse.setObjectName("annotationDockToggle")
        self.btn_collapse.setCheckable(True)
        self.btn_collapse.setChecked(True)
        self.btn_collapse.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_collapse.setArrowType(Qt.ArrowType.DownArrow)
        self.btn_collapse.toggled.connect(lambda on: self.set_collapsed(not on))
        h_lay.addWidget(self.btn_collapse)

        self.summary = QLabel("", self.header)
        self.summary.setObjectName("annotationDockSummary")
        self.summary.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        h_lay.addWidget(self.summary, 1)

        self.btn_prev = QToolButton(self.header)
        self.btn_prev.setObjectName("annotationDockNav")
        self.btn_prev.setText("◀")
        self.btn_prev.clicked.connect(lambda: self.navigate(-1))
        self.nav_label = QLabel("–", self.header)
        self.nav_label.setMinimumWidth(46)
        self.nav_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.btn_next = QToolButton(self.header)
        self.btn_next.setObjectName("annotationDockNav")
        self.btn_next.setText("▶")
        self.btn_next.clicked.connect(lambda: self.navigate(+1))
        for w in (self.btn_prev, self.nav_label, self.btn_next):
            h_lay.addWidget(w)

        self.btn_add = QToolButton(self.header)
        self.btn_add.setObjectName("annotationDockAction")
        self.btn_add.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_add.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_add.clicked.connect(self.add_annotation)
        h_lay.addWidget(self.btn_add)

        self.btn_more = QToolButton(self.header)
        self.btn_more.setObjectName("annotationDockAction")
        self.btn_more.setFixedSize(24, 24)
        self.btn_more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_more.clicked.connect(self._show_more_menu)
        h_lay.addWidget(self.btn_more)

        self.btn_dock = QToolButton(self.header)
        self.btn_dock.setObjectName("annotationDockAction")
        self.btn_dock.setFixedSize(24, 24)
        self.btn_dock.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_dock.clicked.connect(self.dock_toggle_requested.emit)
        h_lay.addWidget(self.btn_dock)

        self.btn_close = QToolButton(self.header)
        self.btn_close.setObjectName("annotationDockAction")
        self.btn_close.setFixedSize(24, 24)
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.clicked.connect(self.close_requested.emit)
        h_lay.addWidget(self.btn_close)
        outer.addWidget(self.header, 0)

        # Body: table + subtle empty hint
        self.body = QWidget(self)
        body_lay = QVBoxLayout(self.body)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(0)

        self.table = QTableWidget(0, 6, self.body)
        self.table.setObjectName("annotationDockTable")
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(23)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        hdr.setStretchLastSection(True)
        self.table.setColumnWidth(0, 38)
        self.table.setColumnWidth(1, 180)
        self.table.setColumnWidth(2, 92)
        self.table.setColumnWidth(3, 92)
        self.table.setColumnWidth(4, 82)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_table_context_menu)
        self.table.currentCellChanged.connect(self._on_current_cell_changed)
        self.table.cellDoubleClicked.connect(self._on_cell_double_clicked)
        body_lay.addWidget(self.table, 1)

        self.empty_label = QLabel("", self.body)
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setContentsMargins(12, 16, 12, 16)
        body_lay.addWidget(self.empty_label, 1)
        outer.addWidget(self.body, 1)

        self._host.store().subscribe(self.rebuild)
        self.retranslate()
        self.apply_theme()
        self.rebuild()

    def is_collapsed(self) -> bool:
        return self._collapsed

    def set_collapsed(self, collapsed: bool) -> None:
        flag = bool(collapsed)
        if flag == self._collapsed:
            return
        self._collapsed = flag
        if self.btn_collapse.isChecked() == flag:
            self.btn_collapse.blockSignals(True)
            self.btn_collapse.setChecked(not flag)
            self.btn_collapse.blockSignals(False)
        self.btn_collapse.setArrowType(Qt.ArrowType.RightArrow if flag else Qt.ArrowType.DownArrow)
        self.body.setVisible(not flag)
        self.collapse_toggled.emit(flag)
        self.state_changed.emit()

    def set_floating(self, floating: bool) -> None:
        self._floating = bool(floating)
        self.btn_close.setVisible(not self._floating)
        self.retranslate()

    def selected_annotation(self) -> ea.Annotation | None:
        row = self.table.currentRow()
        if 0 <= row < len(self._rows):
            return self._rows[row]
        return None

    def rebuild(self) -> None:
        prev = self.selected_annotation()
        prev_id = prev.id if prev is not None else None
        self._rows = self._host.store().sorted_annotations()
        self.table.blockSignals(True)
        try:
            self.table.setRowCount(len(self._rows))
            selected_row = -1
            for r, ann in enumerate(self._rows):
                if prev_id is not None and ann.id == prev_id:
                    selected_row = r
                vals = (
                    str(r + 1),
                    ann.display_label,
                    f"{ann.start:.3f}",
                    f"{ann.end:.3f}",
                    f"{ann.duration:.3f}",
                    ann.note.replace("\n", " "),
                )
                for c, val in enumerate(vals):
                    item = QTableWidgetItem(val)
                    if c in (0, 2, 3, 4):
                        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    if c == 1:
                        item.setToolTip(ann.note or ann.display_label)
                    self.table.setItem(r, c, item)
            if selected_row >= 0:
                self.table.selectRow(selected_row)
        finally:
            self.table.blockSignals(False)
        has_rows = bool(self._rows)
        self.table.setVisible(has_rows)
        self.empty_label.setVisible(not has_rows)
        self._update_nav()

    def _update_nav(self) -> None:
        total = len(self._rows)
        row = self.table.currentRow()
        self.nav_label.setText(f"{row + 1} / {total}" if total and 0 <= row < total else (f"– / {total}" if total else "–"))
        self.btn_prev.setEnabled(total > 0 and row != 0)
        self.btn_next.setEnabled(total > 0 and row != total - 1)
        self.btn_more.setEnabled(total > 0)
        if total == 0:
            self.summary.setText(_tr("暂无事件标注", "No annotations"))
        elif total == 1:
            self.summary.setText(_tr("共 1 条标注", "1 annotation"))
        else:
            self.summary.setText(_tr(f"共 {total} 条标注", f"{total} annotations"))

    def _on_current_cell_changed(self, row: int, _col: int, _pr: int, _pc: int) -> None:
        self._update_nav()
        if 0 <= row < len(self._rows):
            ann = self._rows[row]
            self._host.highlight(ann.start, ann.end)

    def _on_cell_double_clicked(self, row: int, _col: int) -> None:
        if 0 <= row < len(self._rows):
            ann = self._rows[row]
            self._host.locate(ann.start, ann.end)

    def navigate(self, step: int) -> bool:
        if not self._rows:
            return False
        cur = self.table.currentRow()
        if cur < 0:
            nxt = 0 if step > 0 else len(self._rows) - 1
        else:
            nxt = cur + (1 if step > 0 else -1)
            if not (0 <= nxt < len(self._rows)):
                return False
        self.table.selectRow(nxt)
        ann = self._rows[nxt]
        self._host.locate(ann.start, ann.end)
        return True

    def add_annotation(self) -> None:
        if self._host.quiet_dialogs():
            return
        start, end = self._host.default_range()
        dlg = ea.AnnotationEditDialog(self, start=start, end=end, canvas=self._host.time_canvas())
        try:
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            ann = dlg.annotation()
            if ann is not None:
                self._host.store().add(ann)
        finally:
            dlg.deleteLater()

    def edit_annotation(self, ann: ea.Annotation) -> None:
        if self._host.quiet_dialogs():
            return
        dlg = ea.AnnotationEditDialog(self, annotation=ann, canvas=self._host.time_canvas())
        try:
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            updated = dlg.annotation()
            if updated is not None:
                self._host.store().replace(updated)
        finally:
            dlg.deleteLater()

    def delete_annotation(self, ann: ea.Annotation) -> None:
        if not self._host.quiet_dialogs():
            ans = QMessageBox.question(
                self,
                _tr("删除事件标注", "Delete annotation"),
                _tr("确定删除这条事件标注吗？", "Delete this event annotation?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        self._host.store().remove(ann.id)

    def _show_more_menu(self) -> None:
        ann = self.selected_annotation() or (self._rows[0] if self._rows else None)
        gpos = self.btn_more.mapToGlobal(QPoint(0, self.btn_more.height()))
        self._exec_menu_for_annotation(ann, gpos)

    def _on_table_context_menu(self, pos: QPoint) -> None:
        idx = self.table.indexAt(pos)
        if idx.isValid():
            self.table.selectRow(idx.row())
        ann = self.selected_annotation()
        self._exec_menu_for_annotation(ann, self.table.viewport().mapToGlobal(pos))

    def _exec_menu_for_annotation(self, ann: ea.Annotation | None, gpos: QPoint) -> None:
        menu = QMenu(self)
        dispatch: dict[Any, Callable[[], None]] = {}
        if ann is not None:
            dispatch = populate_event_context_menu(
                menu,
                start=ann.start,
                end=ann.end,
                on_locate=lambda a=ann: self._host.locate(a.start, a.end),
                on_set_ab=self._host.set_ab_range,
                on_edit_annotation=lambda a=ann: self.edit_annotation(a),
                on_delete_annotation=lambda a=ann: self.delete_annotation(a),
                on_export_csv=self._host.export_range_csv,
                on_export_batch=self._host.export_range_batch,
                has_data=self._host.has_data(),
            )
            menu.addSeparator()
        act_add = menu.addAction(ui_icons.icon("plus", size=14), _tr("添加事件标注…", "Add annotation…"))
        act_add.setProperty("i18nSkip", True)
        dispatch[act_add] = self.add_annotation
        if self._host.by_condition:
            action = menu.addAction(_tr("按信号条件标注…", "Annotate by signal conditions…"))
            dispatch[action] = self._host.by_condition
        if self._rows:
            act_clear = menu.addAction(ui_icons.icon("trash", size=14), _tr("清空全部标注", "Clear all annotations"))
            act_clear.setProperty("i18nSkip", True)
            dispatch[act_clear] = self._clear_all
        try:
            chosen = menu.exec(gpos)
        finally:
            menu.deleteLater()
        if chosen in dispatch:
            dispatch[chosen]()

    def _clear_all(self) -> None:
        if not self._rows:
            return
        if not self._host.quiet_dialogs():
            ans = QMessageBox.question(
                self,
                _tr("清空全部标注", "Clear all annotations"),
                _tr("确定清空全部事件标注吗？", "Clear all event annotations?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        self._host.store().clear()

    def retranslate(self) -> None:
        self.btn_collapse.setText(_tr("事件标注", "Annotations"))
        self.btn_collapse.setToolTip(_tr("折叠 / 展开事件标注面板", "Collapse / expand annotations"))
        self.btn_prev.setToolTip(_tr("上一条标注", "Previous annotation"))
        self.btn_next.setToolTip(_tr("下一条标注", "Next annotation"))
        self.btn_add.setText(_tr("添加", "Add"))
        self.btn_add.setToolTip(_tr("添加事件标注…", "Add event annotation…"))
        self.btn_more.setToolTip(_tr("选中标注的更多操作", "More actions for selected annotation"))
        self.btn_dock.setToolTip(_tr("重新停靠到波形底部", "Dock back to bottom") if self._floating else _tr("弹出为独立窗口", "Pop out to window"))
        self.btn_close.setToolTip(_tr("关闭（保留全部标注）", "Close (annotations are kept)"))
        self.table.setHorizontalHeaderLabels([
            "#",
            _tr("标签", "Label"),
            _tr("开始 (s)", "Start (s)"),
            _tr("结束 (s)", "End (s)"),
            _tr("持续 (s)", "Duration (s)"),
            _tr("说明", "Note"),
        ])
        self.empty_label.setText(_tr("还没有事件标注。点击「添加」或在事件检索/画布右键中创建。", "No event annotations yet. Click Add or right-click an event."))
        self._update_nav()

    def apply_theme(self) -> None:
        pal = theme_tokens.current()
        self.btn_add.setIcon(ui_icons.icon("plus", size=13, color=pal.accent))
        self.btn_more.setIcon(ui_icons.icon("more-v", size=14, color=pal.text_secondary))
        self.btn_dock.setIcon(ui_icons.icon("popout", size=14, color=pal.text_secondary))
        self.btn_close.setIcon(ui_icons.icon("x", size=12, color=pal.text_secondary))
        self.setStyleSheet(
            f"QFrame#annotationDockPanel, QFrame#annotationDockBar {{ background:{pal.surface_header}; }}"
            f"QFrame#annotationDockBar {{ border-top:1px solid {pal.border}; border-bottom:1px solid {pal.border}; }}"
            f"QToolButton#annotationDockToggle, QToolButton#annotationDockNav, QToolButton#annotationDockAction "
            f"{{ border:0; border-radius:4px; padding:2px 6px; background:transparent; color:{pal.text_primary}; font-size:11.5px; }}"
            f"QToolButton#annotationDockToggle:hover, QToolButton#annotationDockNav:hover, QToolButton#annotationDockAction:hover "
            f"{{ background:{pal.hover}; }}"
            f"QToolButton:disabled {{ color:{pal.text_muted}; }}"
            f"QLabel#annotationDockSummary {{ color:{pal.text_secondary}; font-size:11.5px; }}"
            f"QTableWidget#annotationDockTable {{ border:0; gridline-color:{pal.border}; background:{pal.surface}; "
            f"alternate-background-color:{pal.surface_header}; color:{pal.text_primary}; }}"
            f"QHeaderView::section {{ padding:3px 6px; border:0; border-right:1px solid {pal.border}; "
            f"border-bottom:1px solid {pal.border}; background:{pal.surface_header}; color:{pal.text_secondary}; }}"
        )


class AnnotationDockController(QObject):
    """Dock / float / hide lifecycle for Event Annotations (matches EventSearchController)."""

    mode_changed = Signal(str)

    def __init__(
        self,
        host: AnnotationDockHost,
        dock_host,
        window_parent: QWidget,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._host = host
        self._dock_host = dock_host
        self._window_parent = window_parent
        self._mode = MODE_HIDDEN
        self._panel: AnnotationDockPanel | None = None
        self._container: _AnnotationDockContainer | None = None
        self._window: AnnotationDockWindow | None = None
        self._pin_allowed: bool = False
        self._prefs: dict[str, Any] = self._load_prefs()
        self._last_mode = MODE_FLOAT if self._prefs.get("mode") == MODE_FLOAT else MODE_DOCK
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(400)
        self._save_timer.timeout.connect(self.save_prefs)

    def mode(self) -> str:
        return self._mode

    def is_visible(self) -> bool:
        return self._mode != MODE_HIDDEN

    def panel(self) -> AnnotationDockPanel | None:
        return self._panel

    def window(self) -> AnnotationDockWindow | None:
        return self._window

    def container(self) -> _AnnotationDockContainer | None:
        return self._container

    @staticmethod
    def _load_prefs() -> dict[str, Any]:
        raw = theme_tokens.load_ui_prefs().get(PREF_KEY_ANNOTATIONS)
        return dict(raw) if isinstance(raw, dict) else {}

    def _ensure_panel(self) -> AnnotationDockPanel:
        if self._panel is not None:
            return self._panel
        panel = AnnotationDockPanel(self._host)
        panel.dock_toggle_requested.connect(self.toggle_dock_float)
        panel.close_requested.connect(self.hide_panel)
        panel.collapse_toggled.connect(lambda _c: self._after_collapse())
        panel.state_changed.connect(self._save_timer.start)
        self._panel = panel
        if isinstance(self._prefs.get("collapsed"), bool):
            panel.set_collapsed(bool(self._prefs["collapsed"]))
        self._container = _AnnotationDockContainer(panel)
        dh = workspace_layout.safe_int(self._prefs.get("dock_height"), low=MIN_ANN_DOCK_HEIGHT, high=1200)
        if dh is not None:
            self._container._height = dh  # noqa: SLF001
            self._container.apply_height()
        self._container.height_changed.connect(self._on_dock_resized)
        self._container.hide()
        self._dock_host.attach_auxiliary_dock(self._container)
        return panel

    def _ensure_window(self) -> AnnotationDockWindow:
        if self._window is None:
            win = AnnotationDockWindow(self._window_parent)
            win.set_pin_visible(self._pin_allowed)
            win.btn_close.clicked.connect(self.hide_panel)
            win.geometry_changed.connect(self._save_timer.start)
            win.installEventFilter(self)
            self._window = win
        return self._window

    def show_panel(self, mode: str | None = None) -> AnnotationDockPanel:
        panel = self._ensure_panel()
        panel.rebuild()
        target = mode or (self._mode if self._mode != MODE_HIDDEN else self._last_mode)
        if target == MODE_FLOAT:
            self._show_float(panel)
        else:
            self._show_dock(panel)
        return panel

    def _show_dock(self, panel: AnnotationDockPanel) -> None:
        container = self._container
        assert container is not None
        if self._mode == MODE_FLOAT:
            self.save_prefs()
        if self._window is not None and self._window.isVisible():
            self._window.hide()
        panel.set_floating(False)
        if panel.parentWidget() is not container:
            panel.setParent(container)
            container.layout().addWidget(panel, 1)
        panel.show()
        container.apply_height()
        container.show()
        self._set_mode(MODE_DOCK)
        self._dock_host.bottom_dock_changed()

    def _show_float(self, panel: AnnotationDockPanel) -> None:
        win = self._ensure_window()
        if self._container is not None:
            self._container.hide()
        panel.set_floating(True)
        win.host_widget(panel)
        panel.show()
        rect = self._saved_float_rect()
        if rect is not None:
            win.apply_saved_geometry(rect)
        else:
            anchor = self._window_parent.mapToGlobal(
                QPoint(self._window_parent.width() // 2, self._window_parent.height() - 40)
            )
            win.show_above(anchor)
        win.present()
        self._set_mode(MODE_FLOAT)
        self._dock_host.bottom_dock_changed()

    def hide_panel(self) -> None:
        if self._mode == MODE_HIDDEN:
            return
        self.save_prefs()
        if self._window is not None and self._window.isVisible():
            self._window.hide()
        if self._container is not None:
            self._container.hide()
        self._set_mode(MODE_HIDDEN)
        self._dock_host.bottom_dock_changed()

    def open_from_menu(self) -> None:
        if self._mode == MODE_FLOAT and self._window is not None and self._window.isVisible():
            if not self._window.isActiveWindow():
                self._window.present()
                return
        if self._mode == MODE_HIDDEN:
            self.show_panel()
        else:
            self.hide_panel()

    def toggle_dock_float(self) -> None:
        if self._mode == MODE_FLOAT:
            self.show_panel(MODE_DOCK)
        else:
            self.show_panel(MODE_FLOAT)

    def _set_mode(self, mode: str) -> None:
        self._mode = mode
        if mode != MODE_HIDDEN:
            self._last_mode = mode
        self._save_timer.start()
        self.mode_changed.emit(mode)

    def _after_collapse(self) -> None:
        if self._container is not None and self._mode == MODE_DOCK:
            self._container.apply_height()
            self._dock_host.bottom_dock_changed()

    def _on_dock_resized(self) -> None:
        self._dock_host.bottom_dock_changed()
        self._save_timer.start()

    def reset_layout_keeping_annotations(self) -> None:
        self._save_timer.stop()
        self._last_mode = MODE_DOCK
        if self._window is not None:
            self._window.reset_floating_geometry()
            self._window.hide()
        if self._panel is not None:
            self._panel.set_collapsed(False)
            self._panel.set_floating(False)
            if self._container is not None and self._panel.parentWidget() is not self._container:
                self._panel.setParent(self._container)
                self._container.layout().addWidget(self._panel, 1)
        if self._container is not None:
            self._container._height = DEFAULT_ANN_DOCK_HEIGHT  # noqa: SLF001
            self._container.apply_height()
            self._container.hide()
        self._prefs = {"mode": MODE_DOCK}
        if self._mode != MODE_HIDDEN:
            self._mode = MODE_HIDDEN
            self.mode_changed.emit(MODE_HIDDEN)
            self._dock_host.bottom_dock_changed()

    def apply_theme(self) -> None:
        if self._panel is not None:
            self._panel.apply_theme()
        if self._window is not None:
            self._window.apply_theme()

    def apply_language(self) -> None:
        if self._panel is not None:
            self._panel.retranslate()
        if self._window is not None:
            self._window.apply_theme()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self._window and event.type() in (QEvent.Type.Move, QEvent.Type.Resize):
            if self._mode == MODE_FLOAT:
                self._save_timer.start()
        return False

    def _saved_float_rect(self) -> QRect | None:
        raw = workspace_layout.safe_rect_dict(
            self._prefs.get("float"), min_w=AnnotationDockWindow.MIN_WIDTH,
            min_h=AnnotationDockWindow.MIN_HEIGHT, require_xy=True,
        )
        if raw is None:
            return None
        return workspace_layout.clamp_rect_to_screens(
            QRect(raw["x"], raw["y"], raw["w"], raw["h"]),
            min_w=AnnotationDockWindow.MIN_WIDTH,
            min_h=AnnotationDockWindow.MIN_HEIGHT,
            screen_name=str(raw.get("screen") or ""),
        )

    def save_prefs(self) -> None:
        data: dict[str, Any] = dict(self._prefs)
        data["mode"] = self._last_mode
        if self._container is not None:
            data["dock_height"] = self._container.dock_height()
        if self._window is not None and (self._mode == MODE_FLOAT or "float" not in data):
            geo = self._window.geometry()
            scr = self._window.screen()
            data["float"] = {
                "x": geo.x(), "y": geo.y(), "w": geo.width(), "h": geo.height(),
                "screen": scr.name() if scr is not None else "",
            }
        if self._panel is not None:
            data["collapsed"] = self._panel.is_collapsed()
        self._prefs = data
        theme_tokens.save_ui_prefs({PREF_KEY_ANNOTATIONS: data})

    def shutdown(self) -> None:
        self._save_timer.stop()
        if self._panel is not None:
            self.save_prefs()
        if self._window is not None:
            self._window.hide()


__all__ = [
    "AnnotationDockController",
    "AnnotationDockHost",
    "AnnotationDockPanel",
    "AnnotationDockWindow",
    "DEFAULT_ANN_DOCK_HEIGHT",
    "MIN_ANN_DOCK_HEIGHT",
    "MODE_DOCK",
    "MODE_FLOAT",
    "MODE_HIDDEN",
    "PREF_KEY_ANNOTATIONS",
    "populate_event_context_menu",
]
