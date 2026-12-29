"""Per-view workspace plot settings dialog and category navigation."""
from __future__ import annotations

from typing import Any
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

try:
    import theme_tokens
    import plot_toolbar
    from workspace_property_widgets import (
        _t,
        MIXED_TOKEN,
        OutlierDetailDialog,
        _PropertyTableDelegate,
        _FrozenFirstColumnTable,
    )
    from workspace_property_rows import PropertyRows
    from workspace_property_edits import PropertyEdits
    from workspace_property_changes import PropertyChanges
except ImportError:
    from gui import theme_tokens, plot_toolbar
    from gui.workspace_property_widgets import (
        _t,
        MIXED_TOKEN,
        OutlierDetailDialog,
        _PropertyTableDelegate,
        _FrozenFirstColumnTable,
    )
    from gui.workspace_property_rows import PropertyRows
    from gui.workspace_property_edits import PropertyEdits
    from gui.workspace_property_changes import PropertyChanges


class PlotSettingsDialog(PropertyRows, PropertyEdits, PropertyChanges, QDialog):
    """当前视图统一「绘图设置」属性表窗口（曲线 / 坐标轴 / 参考线）。"""

    CATEGORY_MAP = {"curves": 0, "axes": 1, "refs": 2, "toolbar": 3}

    def __init__(
        self,
        plot,
        *,
        view_title: str = "",
        selected_keys: list[str] | None = None,
        focus_key: str | None = None,
        focus_axis_id: str | None = None,
        initial_category: str = "curves",
        on_add_signals=None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent or plot)
        self.setObjectName("plotSettingsDialog")
        self.plot = plot
        self.canvas = plot.canvas
        self._on_add_signals = on_add_signals
        self._session = self.canvas.session
        self._tab_id = self._current_tab_id()
        self._view_title = str(view_title or "").strip() or self._detect_view_title()
        self.setWindowTitle(
            _t(f"绘图设置 · {self._view_title}", f"Plot settings · {self._view_title}")
        )
        self.resize(1150, 590)
        self.setMinimumSize(930, 460)
        self.setSizeGripEnabled(True)

        self._guard = False
        self._batch_guard = False

        # 暂存态：全部以稳定标识（signal_key / axis_id / line_id）索引，绝不依赖可变行号或显示名
        self._curve_orig: dict[str, dict[str, Any]] = {}
        self._curve_draft: dict[str, dict[str, Any]] = {}
        self._curve_dirty: dict[str, set[str]] = {}

        self._axis_orig: dict[str, dict[str, Any]] = {}
        self._axis_draft: dict[str, dict[str, Any]] = {}
        self._axis_dirty: dict[str, set[str]] = {}

        self._ref_orig: dict[str, dict[str, Any]] = {}
        self._ref_draft: dict[str, dict[str, Any]] = {}
        self._ref_dirty: dict[str, set[str]] = {}
        self._ref_added: list[str] = []
        self._ref_deleted: set[str] = set()

        self._build_ui()
        self._load_snapshots()
        self._populate_all_tables()

        cat_idx = self.CATEGORY_MAP.get(initial_category, 0)
        self.nav_list.setCurrentRow(cat_idx)
        target_keys = [k for k in (selected_keys or []) if k in self._curve_draft]
        if focus_key and focus_key in self._curve_draft and focus_key not in target_keys:
            target_keys = [focus_key]
        if target_keys and cat_idx == 0:
            self._select_curve_keys(target_keys)
            if focus_key and focus_key in target_keys:
                self.tbl_curves.scrollToItem(self.tbl_curves.item(self._row_for_curve_key(focus_key), 0))
        elif focus_axis_id and cat_idx == 1:
            self._select_axis_id(focus_axis_id)
        self._sync_batch_bar()
        self._refresh_footer_status()
        self._apply_theme()

    def _current_tab_id(self):
        ui = getattr(self.plot, "workspace_prototype", None)
        return ui.window.active_view_tab().id if ui else None

    def _detect_view_title(self) -> str:
        ui = getattr(self.plot, "workspace_prototype", None)
        return ui.window.active_view_tab().title if ui else _t("当前视图", "Current view")

    # ------------------------------------------------------------------ UI --
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # 顶栏：当前视图作用域提示 + 搜索框 + 上下文操作
        top = QHBoxLayout()
        top.setSpacing(8)
        self.lbl_view_scope = QLabel(
            _t(
                "单击编辑。选择多条曲线可批量修改或新建共轴组。",
                "Click to edit. Select multiple curves to edit or group them.",
            ),
            self,
        )
        self.lbl_view_scope.setObjectName("hintLabel")
        top.addWidget(self.lbl_view_scope, 1)

        self.edit_search = QLineEdit(self)
        self.edit_search.setObjectName("plotSettingsSearch")
        self.edit_search.setClearButtonEnabled(True)
        self.edit_search.setFixedWidth(250)
        self.edit_search.setFixedHeight(28)
        self.edit_search.setPlaceholderText(_t("搜索名称、通道、报文、单位…", "Search name, channel, message, unit…"))
        self.edit_search.textChanged.connect(self._apply_table_filter)
        top.addWidget(self.edit_search, 0)

        self.btn_add_signals = QPushButton(_t("添加信号…", "Add signals…"), self)
        self.btn_add_signals.setObjectName("ghostButton")
        self.btn_add_signals.setFixedHeight(28)
        self.btn_add_signals.setVisible(callable(self._on_add_signals))
        self.btn_add_signals.clicked.connect(self._handle_add_signals)
        top.addWidget(self.btn_add_signals, 0)
        root.addLayout(top)

        # 主体：左侧 3 分类导航 + 右侧属性表
        body = QHBoxLayout()
        body.setSpacing(10)

        self.nav_list = QListWidget(self)
        self.nav_list.setObjectName("plotSettingsNav")
        self.nav_list.setFixedWidth(134)
        self.nav_list.setSpacing(2)
        for zh, en in (("曲线", "Curves"), ("坐标轴", "Axes"), ("参考线", "Reference lines"), ("工具栏", "Toolbar")):
            it = QListWidgetItem(_t(zh, en))
            it.setSizeHint(QSize(116, 34))
            self.nav_list.addItem(it)
        self.nav_list.currentRowChanged.connect(self._on_category_changed)
        body.addWidget(self.nav_list, 0)

        right_col = QVBoxLayout()
        right_col.setSpacing(8)
        self.stack = QStackedWidget(self)

        # Page 0: Curves
        p_curves = QWidget(self.stack)
        pc_lay = QVBoxLayout(p_curves)
        pc_lay.setContentsMargins(0, 0, 0, 0)
        pc_lay.setSpacing(6)

        # 多选批量编辑条（混合值显示「不同」，未改项不写回）
        self.batch_bar = QFrame(p_curves)
        self.batch_bar.setObjectName("plotSettingsBatchBar")
        bb = QHBoxLayout(self.batch_bar)
        bb.setContentsMargins(8, 5, 8, 5)
        bb.setSpacing(6)
        self.lbl_batch_sel = QLabel(_t("未选行", "0 selected"), self.batch_bar)
        self.lbl_batch_sel.setObjectName("fieldLabel")
        bb.addWidget(self.lbl_batch_sel, 0)

        self.combo_batch_vis = QComboBox(self.batch_bar)
        self.combo_batch_vis.setFixedHeight(25)
        self.combo_batch_vis.activated.connect(self._on_batch_vis_activated)
        bb.addWidget(self.combo_batch_vis, 0)

        self.btn_batch_color = QToolButton(self.batch_bar)
        self.btn_batch_color.setObjectName("ghostButton")
        self.btn_batch_color.setFixedHeight(25)
        self.btn_batch_color.setText(_t("颜色…", "Color…"))
        self.btn_batch_color.clicked.connect(self._on_batch_color_clicked)
        bb.addWidget(self.btn_batch_color, 0)

        self.combo_batch_width = QComboBox(self.batch_bar)
        self.combo_batch_width.setFixedHeight(25)
        self.combo_batch_width.activated.connect(self._on_batch_width_activated)
        bb.addWidget(self.combo_batch_width, 0)

        self.combo_batch_pen = QComboBox(self.batch_bar)
        self.combo_batch_pen.setFixedHeight(25)
        self.combo_batch_pen.activated.connect(self._on_batch_pen_activated)
        bb.addWidget(self.combo_batch_pen, 0)

        self.combo_batch_interp = QComboBox(self.batch_bar)
        self.combo_batch_interp.setFixedHeight(25)
        self.combo_batch_interp.activated.connect(self._on_batch_interp_activated)
        bb.addWidget(self.combo_batch_interp, 0)

        self.combo_batch_group = QComboBox(self.batch_bar)
        self.combo_batch_group.setEditable(True)
        self.combo_batch_group.setFixedHeight(25)
        self.combo_batch_group.setMinimumWidth(110)
        self.btn_batch_group_apply = QToolButton(self.batch_bar)
        self.btn_batch_group_apply.setObjectName("ghostButton")
        self.btn_batch_group_apply.setFixedHeight(25)
        self.btn_batch_group_apply.setText(_t("设轴归属", "Set axis"))
        self.btn_batch_group_apply.clicked.connect(self._on_batch_group_clicked)
        self.btn_group = QToolButton(self.batch_bar)
        self.btn_group.setToolTip(_t("将选中的多条曲线归入新共轴组", "Group selected curves on a shared axis"))
        self.btn_group.setText(_t("新增组…", "New group…"))
        self.btn_group.setFixedHeight(28)
        self.btn_group.clicked.connect(self._new_axis_group)
        bb.addWidget(self.btn_group)
        bb.addWidget(self.combo_batch_group, 0)
        bb.addWidget(self.btn_batch_group_apply, 0)
        for control, width, label in (
            (self.combo_batch_vis, 84, _t("显示", "Visibility")),
            (self.combo_batch_width, 94, _t("线宽", "Line width")),
            (self.combo_batch_pen, 96, _t("线型", "Stroke")),
            (self.combo_batch_interp, 122, _t("连接方式", "Connection")),
            (self.combo_batch_group, 138, _t("轴归属", "Axis group")),
        ):
            control.setToolTip(label)
            control.setAccessibleName(label)
            control.setFixedWidth(width)
            control.setFixedHeight(28)
        self.btn_batch_color.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_batch_color.setFixedHeight(28)
        self.btn_batch_group_apply.setFixedHeight(28)
        bb.addStretch(1)
        pc_lay.addWidget(self.batch_bar, 0)

        curve_headers = [
            _t("信号", "Signal"),
            _t("显示", "Show"),
            _t("颜色", "Color"),
            _t("线宽", "Width"),
            _t("线型", "Stroke"),
            _t("连接方式", "Connect"),
            _t("单位", "Unit"),
            _t("精度", "Decimals"),
            _t("轴归属", "Axis group"),
            _t("Y 模式", "Y mode"),
            _t("Y 下限", "Y min"),
            _t("Y 上限", "Y max"),
            _t("异常值过滤", "Outliers"),
        ]
        self.tbl_curves = self._make_table(curve_headers, p_curves)
        self._curve_delegate = _PropertyTableDelegate(self, "curves", self.tbl_curves)
        self._curve_delegate.committed.connect(self._on_curve_cell_committed)
        self.tbl_curves.setItemDelegate(self._curve_delegate)
        self.tbl_curves.itemSelectionChanged.connect(self._sync_batch_bar)
        self.tbl_curves.cellClicked.connect(self._on_curve_cell_clicked)
        self.tbl_curves.cellClicked.connect(self._edit_curve_detail)
        pc_lay.addWidget(self.tbl_curves, 1)
        self.stack.addWidget(p_curves)

        # Page 1: Axes
        p_axes = QWidget(self.stack)
        pa_lay = QVBoxLayout(p_axes)
        pa_lay.setContentsMargins(0, 0, 0, 0)
        pa_lay.setSpacing(6)
        ax_bar = QHBoxLayout()
        ax_bar.setSpacing(6)
        lbl_ax_hint = QLabel(
            _t("共轴范围会应用到所有关联曲线。下限须小于上限。",
               "Range applies to all members. Min must be less than max."),
            p_axes,
        )
        lbl_ax_hint.setObjectName("hintLabel")
        ax_bar.addWidget(lbl_ax_hint, 1)
        self.btn_axis_auto = QPushButton(_t("恢复自动范围", "Auto range"), p_axes)
        self.btn_axis_auto.setObjectName("ghostButton")
        self.btn_axis_auto.setFixedHeight(26)
        self.btn_axis_auto.clicked.connect(self._on_axes_set_auto)
        self.btn_axis_fit = QPushButton(_t("适配当前视窗", "Fit visible Y"), p_axes)
        self.btn_axis_fit.setObjectName("ghostButton")
        self.btn_axis_fit.setFixedHeight(26)
        self.btn_axis_fit.clicked.connect(self._on_axes_fit_visible)
        self.btn_new_group = QPushButton(_t("新增组…", "New group…"), p_axes)
        self.btn_new_group.clicked.connect(self._new_axis_group)
        ax_bar.addWidget(self.btn_new_group)
        ax_bar.addWidget(self.btn_axis_auto, 0)
        ax_bar.addWidget(self.btn_axis_fit, 0)
        pa_lay.addLayout(ax_bar)

        axis_headers = [
            _t("轴名", "Axis"),
            _t("关联曲线", "Member curves"),
            _t("单位", "Unit"),
            _t("范围模式", "Mode"),
            _t("下限", "Min"),
            _t("上限", "Max"),
            _t("快捷操作", "Action"),
        ]
        self.tbl_axes = self._make_table(axis_headers, p_axes)
        self._axis_delegate = _PropertyTableDelegate(self, "axes", self.tbl_axes)
        self._axis_delegate.committed.connect(self._on_axis_cell_committed)
        self.tbl_axes.setItemDelegate(self._axis_delegate)
        self.tbl_axes.cellClicked.connect(self._on_axis_cell_clicked)
        self.tbl_axes.itemSelectionChanged.connect(self._refresh_footer_status)
        pa_lay.addWidget(self.tbl_axes, 1)
        self.stack.addWidget(p_axes)

        # Page 2: Reference lines
        p_refs = QWidget(self.stack)
        pr_lay = QVBoxLayout(p_refs)
        pr_lay.setContentsMargins(0, 0, 0, 0)
        pr_lay.setSpacing(6)
        rf_bar = QHBoxLayout()
        rf_bar.setSpacing(6)
        lbl_rf_hint = QLabel(
            _t("应用后可从通知栏撤销删除。",
               "Undo a deletion from the notification after applying."),
            p_refs,
        )
        lbl_rf_hint.setObjectName("hintLabel")
        rf_bar.addWidget(lbl_rf_hint, 1)
        self.btn_ref_add = QPushButton(_t("+ 添加参考线", "+ Add line"), p_refs)
        self.btn_ref_add.setObjectName("ghostButton")
        self.btn_ref_add.setFixedHeight(26)
        self.btn_ref_add.clicked.connect(self._on_ref_add_clicked)
        self.btn_ref_edit_dlg = QPushButton(_t("编辑…", "Edit…"), p_refs)
        self.btn_ref_edit_dlg.setObjectName("ghostButton")
        self.btn_ref_edit_dlg.setFixedHeight(26)
        self.btn_ref_edit_dlg.clicked.connect(self._on_ref_dialog_edit_clicked)
        self.btn_ref_remove = QPushButton(_t("移除选中", "Remove selected"), p_refs)
        self.btn_ref_remove.setObjectName("ghostButton")
        self.btn_ref_remove.setFixedHeight(26)
        self.btn_ref_remove.clicked.connect(self._on_ref_remove_clicked)
        rf_bar.addWidget(self.btn_ref_add, 0)
        rf_bar.addWidget(self.btn_ref_edit_dlg, 0)
        rf_bar.addWidget(self.btn_ref_remove, 0)
        pr_lay.addLayout(rf_bar)

        ref_headers = [
            _t("对象 / 泳道", "Target / Lane"),
            _t("位置", "Position"),
            _t("标签", "Label"),
            _t("颜色", "Color"),
            _t("线型", "Stroke"),
            _t("线宽", "Width"),
            _t("可见", "Visible"),
        ]
        self.tbl_refs = self._make_table(ref_headers, p_refs)
        self._ref_delegate = _PropertyTableDelegate(self, "refs", self.tbl_refs)
        self._ref_delegate.committed.connect(self._on_ref_cell_committed)
        self.tbl_refs.setItemDelegate(self._ref_delegate)
        self.tbl_refs.cellClicked.connect(self._on_ref_cell_clicked)
        self.tbl_refs.cellClicked.connect(self._edit_ref_color)
        self.tbl_refs.itemSelectionChanged.connect(self._refresh_footer_status)
        pr_lay.addWidget(self.tbl_refs, 1)
        self.stack.addWidget(p_refs)

        self.toolbar_page = plot_toolbar.ToolbarPage(self.plot, self._refresh_footer_status, self.stack)
        self.stack.addWidget(self.toolbar_page)
        right_col.addWidget(self.stack, 1)
        body.addLayout(right_col, 1)
        root.addLayout(body, 1)

        # 底栏：内联校验错误 + 受影响行数 + 取消 / 应用 / 确定
        self.lbl_error = QLabel("", self)
        self.lbl_error.setObjectName("plotSettingsError")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.hide()
        root.addWidget(self.lbl_error, 0)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.lbl_status = QLabel("", self)
        self.lbl_status.setObjectName("hintLabel")
        footer.addWidget(self.lbl_status, 1)

        self.btn_cancel = QPushButton(_t("取消", "Cancel"), self)
        self.btn_cancel.setObjectName("ghostButton")
        self.btn_cancel.setFixedHeight(30)
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_apply = QPushButton(_t("应用", "Apply"), self)
        self.btn_apply.setObjectName("ghostButton")
        self.btn_apply.setFixedHeight(30)
        self.btn_apply.clicked.connect(self.apply_changes)

        self.btn_ok = QPushButton(_t("确定", "OK"), self)
        self.btn_ok.setObjectName("primaryBtn")
        self.btn_ok.setFixedHeight(30)
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self._on_ok_clicked)

        footer.addWidget(self.btn_cancel, 0)
        footer.addWidget(self.btn_apply, 0)
        footer.addWidget(self.btn_ok, 0)
        root.addLayout(footer)

    @staticmethod
    def _make_table(headers: list[str], parent: QWidget) -> QTableWidget:
        tbl = _FrozenFirstColumnTable(0, len(headers), parent)
        tbl.setHorizontalHeaderLabels(headers)
        tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        tbl.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        tbl.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed)
        tbl.setAlternatingRowColors(True)
        tbl.setShowGrid(False)
        tbl.setSortingEnabled(True)
        tbl.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        tbl.model().layoutChanged.connect(tbl.refresh_filter)
        tbl.verticalHeader().setVisible(False)
        tbl.verticalHeader().setDefaultSectionSize(29)
        hdr = tbl.horizontalHeader()
        hdr.setHighlightSections(False)
        hdr.setSortIndicatorShown(True)
        hdr.setMinimumSectionSize(54)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        for c in range(1, len(headers)):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
        hdr.setStretchLastSection(True)
        return tbl

    # ----------------------------------------------------------- Snapshots --
    def _new_axis_group(self) -> None:
        keys = self.selected_curve_keys()
        if self.stack.currentWidget() is self.tbl_axes.parentWidget() and self.selected_axis_ids():
            keys = list(dict.fromkeys(key for aid in self.selected_axis_ids()
                                      for key in self._axis_draft[aid]["keys"]))
        if len(keys) < 2:
            self.nav_list.setCurrentRow(0)
            self._show_error(_t("请先选择至少两条曲线，再新增组。", "Select at least two curves first."))
            return
        name, ok = QInputDialog.getText(self, _t("新增组", "New group"),
                                        _t("共轴组名称", "Axis group name"))
        name = name.strip()
        if not ok:
            return
        if not name or name in self.known_group_names() or name in (_t("独立", "Independent"), MIXED_TOKEN):
            self._show_error(_t("请填写未使用的组名。", "Enter an unused group name."))
            return
        self.nav_list.setCurrentRow(0)
        self._set_curve_field(keys, "group", name)
        self._select_curve_keys(keys)
        self.tbl_curves.scrollToItem(self.tbl_curves.item(self._row_for_curve_key(keys[0]), 8))

    def _handle_add_signals(self) -> None:
        # Let the non-modal manager own selection once the modal editor has closed.
        if callable(self._on_add_signals) and self.apply_changes():
            self.accept()
            self._on_add_signals()

    # ---------------------------------------- Validation & Commit Engine --
    def _show_error(self, msg: str) -> None:
        self.lbl_error.setText(msg)
        self.lbl_error.show()

    def _clear_error(self) -> None:
        self.lbl_error.clear()
        self.lbl_error.hide()

    def modified_counts(self) -> tuple[int, int, int]:
        n_c = sum(1 for fields in self._curve_dirty.values() if fields)
        n_a = sum(1 for fields in self._axis_dirty.values() if fields)
        n_r = (
            len(self._ref_added)
            + len(self._ref_deleted)
            + sum(
                1
                for lid, fields in self._ref_dirty.items()
                if fields and lid not in self._ref_added and lid not in self._ref_deleted
            )
        )
        return n_c, n_a, n_r

    def _refresh_footer_status(self) -> None:
        n_c, n_a, n_r = self.modified_counts()
        total = n_c + n_a + n_r + int(self.toolbar_page.tools() != self.plot.hud_visible_tools())
        self.btn_apply.setEnabled(total > 0)
        self.btn_add_signals.setText(_t("应用并添加信号…", "Apply and add signals…") if total
                                     else _t("添加信号…", "Add signals…"))
        has_ref = bool(self.selected_ref_ids())
        self.btn_ref_edit_dlg.setEnabled(has_ref)
        self.btn_ref_remove.setEnabled(has_ref)
        axes = self.selected_axis_ids() or self._visible_axes()
        self.btn_axis_auto.setEnabled(bool(axes))
        self.btn_axis_auto.setText(_t(f"自动范围 ({len(axes)})", f"Auto ({len(axes)})"))
        self.btn_axis_fit.setText(_t(f"适配视窗 ({len(axes)})", f"Fit visible ({len(axes)})"))
        self.btn_axis_fit.setEnabled(bool(axes))
        parts: list[str] = []
        if n_c:
            parts.append(_t(f"{n_c} 条曲线", f"{n_c} curves"))
        if n_a:
            parts.append(_t(f"{n_a} 条坐标轴", f"{n_a} axes"))
        if n_r:
            parts.append(_t(f"{n_r} 条参考线", f"{n_r} ref lines"))
        if parts:
            self.lbl_status.setText(
                _t(
                    f"待应用修改：{', '.join(parts)}  ·  仅作用于当前视图「{self._view_title}」",
                    f"Pending: {', '.join(parts)}  ·  View '{self._view_title}' only",
                )
            )
        else:
            self.lbl_status.setText(
                _t(
                    f"未修改属性  ·  仅作用于当前视图「{self._view_title}」",
                    f"No pending edits  ·  View '{self._view_title}' only",
                )
            )

    def _on_ok_clicked(self) -> None:
        if self.apply_changes():
            self.accept()

    def _apply_theme(self) -> None:
        pal = theme_tokens.current()
        self.setStyleSheet(
            f"QDialog#plotSettingsDialog {{ background: {pal.surface}; color: {pal.text_primary}; }}"
            "QFrame#plotSettingsBatchBar QComboBox { min-width: 0; min-height: 0; padding: 0 19px 0 7px; }"
            "QFrame#plotSettingsBatchBar QToolButton { min-width: 0; min-height: 0; padding: 0 7px; }"
            "QLineEdit#plotSettingsSearch { min-height: 0; padding: 0 8px; }"
            "QTableView::item { padding: 0 5px; }"
            f"QTableView#frozenIdentityColumn {{ border: none; border-right: 1px solid {pal.border_hover}; "
            f"background: {pal.surface}; }}"
            f"QListWidget#plotSettingsNav {{ background: {pal.surface_header}; border: 1px solid {pal.border}; "
            f"border-radius: 6px; padding: 4px; outline: 0; }}"
            f"QListWidget#plotSettingsNav::item {{ border-radius: 4px; padding: 0 10px; color: {pal.text_secondary}; font-weight: 500; }}"
            f"QListWidget#plotSettingsNav::item:selected {{ background: {pal.accent_soft_bg}; color: {pal.accent_soft_text}; font-weight: 600; }}"
            f"QFrame#plotSettingsBatchBar {{ background: {pal.surface_header}; border: 1px solid {pal.border}; border-radius: 5px; }}"
            f"QLabel#plotSettingsError {{ color: {pal.error}; font-weight: 600; padding: 2px 4px; }}"
            f"QPushButton#primaryBtn {{ background: {pal.accent}; color: #ffffff; border: 1px solid {pal.accent}; "
            f"border-radius: 5px; padding: 0 14px; font-weight: 600; }}"
            f"QPushButton#primaryBtn:hover {{ background: {pal.accent_hover}; }}"
        )
