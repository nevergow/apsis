"""Editors and frozen identity column for the workspace property tables."""
from __future__ import annotations

import math
from typing import Any
from PySide6.QtCore import QModelIndex, Qt, Signal
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

try:
    import i18n, signal_search, theme_tokens
    from plot_format import COMMON_UNIT_SUGGESTIONS, _fmt_num
except ImportError:
    from gui import i18n, signal_search, theme_tokens
    from gui.plot_format import COMMON_UNIT_SUGGESTIONS, _fmt_num


def _t(zh: str, en: str) -> str:
    return en if i18n.current_language() == "en" else zh


RAW_ROLE = Qt.ItemDataRole.UserRole + 1  # DisplayRole and EditRole are aliases on QTableWidgetItem.
MIXED_TOKEN = "__MIXED__"
WIDTH_CHOICES: tuple[float, ...] = (0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0)
PEN_CHOICES: tuple[tuple[str, str, str], ...] = (
    ("solid", "实线", "Solid"),
    ("dash", "虚线", "Dash"),
    ("dot", "点线", "Dot"),
    ("dashdot", "点划线", "Dash-dot"),
)
INTERP_CHOICES: tuple[tuple[str, str, str], ...] = (
    ("line", "折线", "Linear"),
    ("step", "阶梯", "Step (ZOH)"),
    ("scatter", "散点", "Scatter"),
)


def _pen_label(val: str) -> str:
    for code, zh, en in PEN_CHOICES:
        if code == val:
            return _t(zh, en)
    return val


def _interp_label(val: str) -> str:
    for code, zh, en in INTERP_CHOICES:
        if code == val:
            return _t(zh, en)
    return val


def _outlier_summary(spec: dict | None) -> str:
    if not isinstance(spec, dict):
        return _t("关闭", "Off")
    mode = str(spec.get("mode") or "off")
    if mode == "range":
        lo = spec.get("min")
        hi = spec.get("max")
        lo_s = _fmt_num(float(lo), 4) if isinstance(lo, (int, float)) and math.isfinite(lo) else "-∞"
        hi_s = _fmt_num(float(hi), 4) if isinstance(hi, (int, float)) and math.isfinite(hi) else "+∞"
        return _t(f"区间 [{lo_s}, {hi_s}]", f"Range [{lo_s}, {hi_s}]")
    if mode == "spike":
        dy = spec.get("threshold")
        dy_s = _fmt_num(float(dy), 4) if isinstance(dy, (int, float)) and math.isfinite(dy) else "?"
        return _t(f"尖峰 Δy>{dy_s}", f"Spike Δy>{dy_s}")
    if mode == "mad":
        k = spec.get("threshold", 3.5)
        k_s = _fmt_num(float(k), 3) if isinstance(k, (int, float)) and math.isfinite(k) else "3.5"
        return _t(f"离群 {k_s}×MAD", f"MAD {k_s}×")
    return _t("关闭", "Off")


class OutlierDetailDialog(QDialog):
    """行详情异常值剔除配置框（复用现有 range / spike / mad 规则语义）。"""

    def __init__(self, signal_label: str, current_spec: dict | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(_t(f"异常值过滤 · {signal_label}", f"Outlier filter · {signal_label}"))
        self.setMinimumWidth(340)
        spec = dict(current_spec) if isinstance(current_spec, dict) else {"mode": "off"}
        self._result_spec: dict | None = current_spec

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        form = QFormLayout()
        form.setSpacing(8)
        self.combo_mode = QComboBox(self)
        for code, zh, en in (
            ("off", "关闭（保留全部原始点）", "Off (keep all raw samples)"),
            ("range", "有效数值区间 [下限, 上限]", "Valid value range [min, max]"),
            ("spike", "局部突变尖峰阈值 Δy", "Local spike threshold Δy"),
            ("mad", "鲁棒统计离群 k × MAD", "Robust MAD multiplier k"),
        ):
            self.combo_mode.addItem(_t(zh, en), code)
        cur_mode = str(spec.get("mode") or "off")
        idx = max(0, self.combo_mode.findData(cur_mode))
        self.combo_mode.setCurrentIndex(idx)
        form.addRow(_t("过滤方式", "Mode"), self.combo_mode)

        self.edit_min = QLineEdit(self)
        self.edit_min.setPlaceholderText(_t("不限", "None"))
        self.edit_max = QLineEdit(self)
        self.edit_max.setPlaceholderText(_t("不限", "None"))
        self.edit_delta = QLineEdit(self)
        self.edit_delta.setPlaceholderText("20")
        self.edit_k = QLineEdit(self)
        self.edit_k.setText("3.5")
        for ed in (self.edit_min, self.edit_max, self.edit_delta, self.edit_k):
            v = QDoubleValidator(ed)
            v.setNotation(QDoubleValidator.Notation.StandardNotation)
            ed.setValidator(v)
        if spec.get("min") is not None:
            self.edit_min.setText(str(spec["min"]))
        if spec.get("max") is not None:
            self.edit_max.setText(str(spec["max"]))
        if spec.get("threshold") is not None:
            field = self.edit_delta if cur_mode == "spike" else self.edit_k
            field.setText(str(spec["threshold"]))

        form.addRow(_t("区间下限 (≥)", "Min (≥)"), self.edit_min)
        form.addRow(_t("区间上限 (≤)", "Max (≤)"), self.edit_max)
        form.addRow(_t("跳变阈值 Δy", "Spike Δy"), self.edit_delta)
        form.addRow(_t("MAD 倍数 k", "MAD k"), self.edit_k)
        lay.addLayout(form)

        self.lbl_err = QLabel("", self)
        self.lbl_err.setStyleSheet(f"color:{theme_tokens.current().error};")
        self.lbl_err.setWordWrap(True)
        self.lbl_err.hide()
        lay.addWidget(self.lbl_err)

        btns = QHBoxLayout()
        btns.addStretch(1)
        btn_cancel = QPushButton(_t("取消", "Cancel"), self)
        btn_ok = QPushButton(_t("确定", "OK"), self)
        btn_ok.setObjectName("primaryBtn")
        btn_ok.setDefault(True)
        btn_cancel.clicked.connect(self.reject)
        btn_ok.clicked.connect(self._on_accept)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        lay.addLayout(btns)

        self.combo_mode.currentIndexChanged.connect(self._sync_fields)
        self._sync_fields()

    def _sync_fields(self) -> None:
        m = str(self.combo_mode.currentData() or "off")
        self.edit_min.setEnabled(m == "range")
        self.edit_max.setEnabled(m == "range")
        self.edit_delta.setEnabled(m == "spike")
        self.edit_k.setEnabled(m == "mad")
        self.lbl_err.hide()

    def _show_err(self, msg: str) -> None:
        self.lbl_err.setText(msg)
        self.lbl_err.show()

    def _on_accept(self) -> None:
        m = str(self.combo_mode.currentData() or "off")
        if m == "off":
            self._result_spec = None
            self.accept()
            return
        if m == "range":
            t_lo, t_hi = self.edit_min.text().strip(), self.edit_max.text().strip()
            if not t_lo and not t_hi:
                return self._show_err(_t("请至少填写下限或上限。", "Specify at least min or max."))
            try:
                lo = float(t_lo) if t_lo else None
                hi = float(t_hi) if t_hi else None
            except ValueError:
                return self._show_err(_t("请输入有效数值。", "Enter valid numbers."))
            if any(v is not None and not math.isfinite(v) for v in (lo, hi)):
                return self._show_err(_t("请输入有限数值。", "Enter finite values."))
            if lo is not None and hi is not None and lo >= hi:
                return self._show_err(_t("有效下限必须小于上限。", "Min must be strictly less than max."))
            self._result_spec = {"mode": "range", "min": lo, "max": hi}
            self.accept()
            return
        if m == "spike":
            try:
                dy = float(self.edit_delta.text().strip())
            except ValueError:
                return self._show_err(_t("请输入大于 0 的尖峰阈值 Δy。", "Enter a positive spike threshold Δy."))
            if not math.isfinite(dy) or dy <= 0:
                return self._show_err(_t("尖峰阈值 Δy 必须大于 0。", "Spike threshold Δy must be > 0."))
            self._result_spec = {"mode": "spike", "threshold": dy}
            self.accept()
            return
        if m == "mad":
            try:
                k = float(self.edit_k.text().strip())
            except ValueError:
                return self._show_err(_t("请输入大于 0 的倍数 k。", "Enter a positive multiplier k."))
            if not math.isfinite(k) or k <= 0:
                return self._show_err(_t("倍数 k 必须大于 0。", "Multiplier k must be > 0."))
            self._result_spec = {"mode": "mad", "threshold": k}
            self.accept()

    def result_spec(self) -> dict | None:
        return self._result_spec


class _FrozenFirstColumnTable(QTableWidget):
    """固定首列身份的属性表：水平滚动右侧属性列时，首列身份始终锁定在左缘。"""

    def __init__(self, rows: int, cols: int, parent: QWidget | None = None) -> None:
        super().__init__(rows, cols, parent)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._filter = signal_search.SignalQuery("")
        self._frozen = QTableView(self)
        self._frozen.setObjectName("frozenIdentityColumn")
        self._frozen.setModel(self.model())
        self._frozen.setSelectionModel(self.selectionModel())
        self._frozen.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._frozen.verticalHeader().hide()
        self._frozen.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self._frozen.horizontalHeader().setSectionsClickable(True)
        self._frozen.horizontalHeader().setHighlightSections(False)
        self._frozen.horizontalHeader().setSortIndicatorShown(True)
        self._frozen.horizontalHeader().sectionClicked.connect(self._on_frozen_header_clicked)
        self._frozen.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._frozen.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._frozen.setEditTriggers(QAbstractItemView.EditTrigger.EditKeyPressed)
        self.clicked.connect(self._open_field)
        self._frozen.clicked.connect(self._open_field)
        self._frozen.setAlternatingRowColors(True)
        self._frozen.setShowGrid(False)
        self._frozen.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._frozen.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._frozen.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.viewport().stackUnder(self._frozen)

        for col in range(1, cols):
            self._frozen.setColumnHidden(col, True)
        self.horizontalHeader().sectionResized.connect(self._on_section_resized)
        self.horizontalHeader().sortIndicatorChanged.connect(self._sync_sort_indicator)
        self.verticalScrollBar().valueChanged.connect(self._frozen.verticalScrollBar().setValue)
        self._frozen.verticalScrollBar().valueChanged.connect(self.verticalScrollBar().setValue)
        self._update_frozen_geometry()

    def _open_field(self, index):
        if (not index.flags() & Qt.ItemFlag.ItemIsEditable
                or QApplication.keyboardModifiers() != Qt.KeyboardModifier.NoModifier):
            return
        view = self._frozen if index.column() == 0 else self
        if view.state() != QAbstractItemView.State.EditingState:
            view.edit(index)
        combo = view.indexWidget(index)
        if isinstance(combo, QComboBox):
            combo.showPopup()

    def setItemDelegate(self, delegate) -> None:  # noqa: N802
        super().setItemDelegate(delegate)
        # Use a separate delegate for the second view. Sharing closeEditor
        # signals between two views can commit an editor twice.
        frozen = _PropertyTableDelegate(delegate._owner, delegate._kind, self._frozen)
        frozen.committed.connect(delegate.committed)
        self._frozen.setItemDelegate(frozen)

    def setRowHidden(self, row: int, hide: bool) -> None:  # noqa: N802
        super().setRowHidden(row, hide)
        self._frozen.setRowHidden(row, hide)

    def setRowCount(self, rows: int) -> None:  # noqa: N802
        super().setRowCount(rows)
        default_h = self.verticalHeader().defaultSectionSize()
        for r in range(rows):
            self._frozen.setRowHeight(r, default_h)
        for c in range(1, self.columnCount()):
            self._frozen.setColumnHidden(c, True)
        self._update_frozen_geometry()

    def filter_rows(self, query: str) -> None:
        self._filter = signal_search.SignalQuery(query)
        self.refresh_filter()

    def refresh_filter(self) -> None:
        # Qt stores visibility by row number. Recompute after a sort moves identities.
        for row in range(self.rowCount()):
            hide = False
            if self._filter:
                cells = [self.item(row, c) for c in range(self.columnCount())]
                parts = [it.text() for it in cells if it is not None]
                if cells[0] is not None:
                    parts.append(str(cells[0].data(Qt.ItemDataRole.UserRole) or ""))
                hide = not self._filter.matches(" ".join(parts))
            self.setRowHidden(row, hide)

    def _on_frozen_header_clicked(self, logical_index: int) -> None:
        if not self.isSortingEnabled() or logical_index != 0:
            return
        hdr = self.horizontalHeader()
        cur_col = hdr.sortIndicatorSection()
        cur_ord = hdr.sortIndicatorOrder()
        new_ord = (
            Qt.SortOrder.DescendingOrder
            if (cur_col == 0 and cur_ord == Qt.SortOrder.AscendingOrder)
            else Qt.SortOrder.AscendingOrder
        )
        self.sortItems(0, new_ord)
        hdr.setSortIndicator(0, new_ord)

    def _sync_sort_indicator(self, logical_index: int, order: Qt.SortOrder) -> None:
        fh = self._frozen.horizontalHeader()
        fh.setSortIndicatorShown(logical_index == 0)
        if logical_index == 0:
            fh.setSortIndicator(0, order)

    def _on_section_resized(self, logical_index: int, _old_size: int, new_size: int) -> None:
        if logical_index == 0:
            self._frozen.setColumnWidth(0, new_size)
            self._update_frozen_geometry()

    def _update_frozen_geometry(self) -> None:
        if not hasattr(self, "_frozen"):
            return
        col_w = self.columnWidth(0)
        fw = self.frameWidth()
        self._frozen.horizontalHeader().setFixedHeight(self.horizontalHeader().height())
        self._frozen.setColumnWidth(0, col_w)
        self._frozen.setGeometry(
            self.verticalHeader().width() + fw,
            fw,
            col_w,
            self.viewport().height() + self.horizontalHeader().height(),
        )

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._update_frozen_geometry()

    def updateGeometries(self) -> None:  # noqa: N802
        super().updateGeometries()
        self._update_frozen_geometry()


class _PropertyItem(QTableWidgetItem):
    """支持按真实数值或自定义键排序，同时保留 UserRole 稳定标识。"""

    def __init__(self, text: str = "", sort_key: Any = None) -> None:
        super().__init__(text)
        self._sort_key = sort_key

    def __lt__(self, other: QTableWidgetItem) -> bool:
        if isinstance(other, _PropertyItem) and self._sort_key is not None and other._sort_key is not None:
            try:
                return self._sort_key < other._sort_key
            except TypeError:
                return str(self._sort_key) < str(other._sort_key)
        return super().__lt__(other)


class _PropertyTableDelegate(QStyledItemDelegate):
    """为曲线/坐标轴/参考线属性表提供双击就地下拉或输入框编辑。"""

    committed = Signal(int, int, object)  # (row, col, value)

    def __init__(self, owner: "PlotSettingsDialog", kind: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._owner = owner
        self._kind = kind
        self.closeEditor.connect(owner._refresh_footer_status)

    def paint(self, painter, option, index):
        if not index.flags() & Qt.ItemFlag.ItemIsEditable:
            return super().paint(painter, option, index)
        # Paint affordances only for visible cells. A live widget for every
        # property would instantiate thousands of combo boxes on large views.
        box = QStyleOptionViewItem(option)
        rect = option.rect.adjusted(2, 2, -2, -2)
        combo = index.column() in {"curves": (3, 4, 5, 6, 7, 8, 9), "axes": (3,),
                                   "refs": (0, 4, 5)}[self._kind]
        if combo:
            box.rect.adjust(0, 0, -14, 0)
        super().paint(painter, box, index)
        painter.save()
        painter.setPen(option.palette.mid().color())
        painter.drawRoundedRect(rect, 3, 3)
        if combo:
            painter.setPen(option.palette.text().color())
            painter.drawText(rect.adjusted(0, 0, -4, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "▾")
        painter.restore()

    def createEditor(self, parent: QWidget, _option, index: QModelIndex) -> QWidget | None:  # noqa: N802
        col = index.column()
        if self._kind == "curves":
            if col in (0, 1, 2, 12):
                return None
            if col == 3:  # width
                cb = QComboBox(parent)
                cb.setEditable(True)
                cb.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
                for w in WIDTH_CHOICES:
                    cb.addItem(f"{w:g} px", float(w))
                return cb
            if col == 4:  # pen_style
                cb = QComboBox(parent)
                for code, zh, en in PEN_CHOICES:
                    cb.addItem(_t(zh, en), code)
                return cb
            if col == 5:  # line_style (interpolation)
                cb = QComboBox(parent)
                for code, zh, en in INTERP_CHOICES:
                    cb.addItem(_t(zh, en), code)
                return cb
            if col == 6:  # unit
                cb = QComboBox(parent)
                cb.setEditable(True)
                cb.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
                for u in COMMON_UNIT_SUGGESTIONS:
                    if u:
                        cb.addItem(u, u)
                return cb
            if col == 7:  # decimals
                cb = QComboBox(parent)
                cb.addItem(_t("自动", "Auto"), None)
                for d in range(7):
                    cb.addItem(str(d), d)
                return cb
            if col == 8:  # axis group
                cb = QComboBox(parent)
                cb.setEditable(True)
                cb.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
                cb.addItem(_t("独立", "Independent"), "")
                for g in self._owner.known_group_names():
                    cb.addItem(g, g)
                return cb
            if col == 9:  # y_mode
                cb = QComboBox(parent)
                cb.addItem(_t("自动", "Auto"), "auto")
                cb.addItem(_t("手动", "Manual"), "manual")
                return cb
            if col in (10, 11):  # y_min, y_max
                ed = QLineEdit(parent)
                return ed
        elif self._kind == "axes":
            if col in (1, 2, 6):
                return None
            if col == 0:
                row_id = self._owner.axis_id_at_row(index.row())
                if not row_id.startswith("coaxis:"):
                    return None
                return QLineEdit(parent)
            if col == 3:
                cb = QComboBox(parent)
                cb.addItem(_t("自动", "Auto"), "auto")
                cb.addItem(_t("手动", "Manual"), "manual")
                return cb
            if col in (4, 5):
                return QLineEdit(parent)
        elif self._kind == "refs":
            if col in (3, 6):
                return None
            if col == 0:
                cb = QComboBox(parent)
                for k, lbl in self._owner.ref_target_choices():
                    cb.addItem(lbl, k)
                return cb
            if col in (1, 2):
                return QLineEdit(parent)
            if col == 4:
                cb = QComboBox(parent)
                for code, zh, en in PEN_CHOICES:
                    cb.addItem(_t(zh, en), code)
                return cb
            if col == 5:
                cb = QComboBox(parent)
                cb.setEditable(True)
                cb.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
                for w in (0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0):
                    cb.addItem(f"{w:g} px", float(w))
                return cb
        return None

    def setEditorData(self, editor: QWidget, index: QModelIndex) -> None:  # noqa: N802
        # Cell changes are staged on focus-out. Let the first click on Apply
        # commit that editor even when the draft was previously clean.
        self._owner.btn_apply.setEnabled(True)
        raw = index.data(RAW_ROLE)
        txt = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        if isinstance(editor, QComboBox):
            pos = editor.findData(raw)
            if pos >= 0:
                editor.setCurrentIndex(pos)
            elif editor.isEditable():
                editor.setCurrentText("" if raw is None else str(raw))
            else:
                pos_t = editor.findText(txt)
                if pos_t >= 0:
                    editor.setCurrentIndex(pos_t)
        elif isinstance(editor, QLineEdit):
            editor.setText("" if raw is None else str(raw))
            editor.selectAll()

    def setModelData(self, editor: QWidget, _model, index: QModelIndex) -> None:  # noqa: N802
        val: Any = None
        if isinstance(editor, QComboBox):
            if editor.isEditable():
                cur_txt = editor.currentText().strip()
                pos = editor.findText(cur_txt)
                val = editor.itemData(pos) if pos >= 0 else cur_txt
            else:
                val = editor.currentData()
        elif isinstance(editor, QLineEdit):
            val = editor.text().strip()
        # Opening an editor and leaving it must not change other selected rows.
        raw = index.data(RAW_ROLE)
        if val == raw or (isinstance(raw, float) and str(val) == str(raw)):
            return
        self.committed.emit(index.row(), index.column(), val)
