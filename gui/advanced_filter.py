"""Two-level filter editor shared by the plot and annotation dialogs."""
from __future__ import annotations

import math
from typing import Literal, TypedDict
from uuid import uuid4

from PySide6.QtCore import Qt, QTimer, QRunnable, Signal
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMenu, QPushButton, QSizePolicy, QVBoxLayout, QWidget, QWidgetAction,
)

try:
    import i18n
    import theme_tokens
except ImportError:
    from gui import i18n, theme_tokens


MAX_CONDITIONS = 32
MAX_GROUP_DEPTH = 2
MULTIPLE = ("in", "notin")
NO_VALUE = ("empty", "notempty")


class FilterRule(TypedDict):
    id: str
    type: Literal["rule"]
    field: str
    operator: str
    value: str | list[str] | float | None


class FilterGroup(TypedDict):
    id: str
    type: Literal["group"]
    logic: Literal["AND", "OR"]
    children: list[FilterRule | FilterGroup]


def text(zh, en):
    return en if i18n.is_english() else zh


def editor_style():
    dark = theme_tokens.get_mode() == theme_tokens.DARK_MODE
    base, card, border, ink, muted, tint, hover = (
        ("#202227", "#282B31", "#41454D", "#E6E9EE", "#A3AAB6", "#343D4D", "#373C44")
        if dark else
        ("#FFFFFF", "#F7F8FA", "#E5E7EB", "#26303F", "#788292", "#EDF2F8", "#EBEEF2"))
    return f"""
    QWidget#advancedFilter, QWidget#filterRoot, QWidget#filterViewport {{background: {base};}}
    QWidget#filterLine, QWidget#filterRow, QWidget#filterSlot {{background: transparent;}}
    QFrame#subgroup {{background: {card}; border: 1px solid {border}; border-radius: 8px;}}
    QLabel {{background: transparent; color: {ink};}}
    QLabel#muted {{color: {muted};}}
    QLabel#filterTitle {{font-size: 17px; font-weight: 600;}}
    QLabel#summary {{background: {tint}; border-radius: 14px; padding: 6px 12px;}}
    QFrame#divider {{background: {border}; border: none;}}
    QScrollArea, QListWidget#intervals {{border: none; background: {base};}}
    QComboBox, QLineEdit, QDoubleSpinBox, QFrame#tagField {{
        min-width: 0; padding: 5px 8px; min-height: 22px; color: {ink};
        border: 1px solid {border}; background: {base}; border-radius: 6px;
    }}
    QComboBox {{padding-right: 24px;}}
    QComboBox QLineEdit {{background: transparent; padding: 0; border: none;}}
    QComboBox#kind {{min-width: {82 if i18n.is_english() else 52}px; max-width: {82 if i18n.is_english() else 52}px;}}
    QComboBox#operator {{min-width: {116 if i18n.is_english() else 86}px; max-width: {116 if i18n.is_english() else 86}px;}}
    QComboBox#logic {{background: {card}; padding-left: 7px; padding-right: 4px;}}
    QComboBox:hover, QLineEdit:hover, QFrame#tagField:hover {{border-color: {muted};}}
    QComboBox:focus, QLineEdit:focus, QDoubleSpinBox:focus {{border-color: #768CA8;}}
    QFrame#tagField {{padding: 0;}}
    QPushButton#quiet, QPushButton#remove, QPushButton#tag, QPushButton#choose {{
        min-width: 0; min-height: 20px; background: transparent; color: {muted};
        border: none; padding: 4px 7px; border-radius: 5px;
    }}
    QPushButton#quiet, QPushButton#choose {{color: {ink};}}
    QPushButton#remove {{font-size: 17px; color: {muted if dark else '#B1B8C3'};}}
    QPushButton#remove[active="true"] {{color: {ink};}}
    QPushButton#tag {{background: {tint}; color: {ink}; padding: 1px 7px; border-radius: 10px;}}
    QPushButton#quiet:hover, QPushButton#quiet:focus, QPushButton#remove:hover, QPushButton#remove:focus,
    QPushButton#tag:hover, QPushButton#choose:hover {{background: {hover}; color: {ink};}}
    QPlainTextEdit {{border: 1px solid {border}; border-radius: 6px; padding: 5px; background: {card}; color: {ink};}}
    """


def button(caption, name="quiet"):
    btn = QPushButton(caption)
    btn.setObjectName(name)
    btn.setAutoDefault(False)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    return btn


class ValueJob(QRunnable):
    def __init__(self, session, key, reply):
        super().__init__()
        self.session, self.key, self.reply = session, key, reply

    def run(self):
        try:
            values, error = self.session.state_values(*self.key), ""
        except Exception as exc:
            values, error = [], str(exc)
        try:
            self.reply.emit(self.key, values, error)
        except RuntimeError:
            pass  # The dialog closed while reading the table.


class TagPicker(QFrame):
    """Check several suggestions without closing the popup, or enter an exact label."""
    changed = Signal()

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.setObjectName("tagField")
        self.setFixedHeight(34)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.values = []
        self.choice = None
        self.key = None
        self.line = QHBoxLayout(self)
        self.line.setContentsMargins(4, 2, 4, 2)
        self.line.setSpacing(3)
        self.choose = button("", "choose")
        self.choose.clicked.connect(self.open_picker)
        self.line.addWidget(self.choose, 1)
        self.popup = QMenu(self)
        content = QWidget()
        box = QVBoxLayout(content)
        self.search = QLineEdit()
        self.search.setPlaceholderText(text("搜索或输入后回车添加", "Search or press Enter to add"))
        self.options = QListWidget()
        self.options.setFixedHeight(180)
        self.options.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.hint = QLabel()
        self.hint.setObjectName("muted")
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        self.hint.setWordWrap(True)
        for widget in (self.search, self.options, self.hint):
            box.addWidget(widget)
        action = QWidgetAction(self.popup)
        action.setDefaultWidget(content)
        self.popup.addAction(action)
        self.search.textChanged.connect(self.refresh)
        self.search.returnPressed.connect(self.add_text)
        self.options.itemClicked.connect(self.toggle)
        editor.values_ready.connect(self._loaded)
        self.set_values([])

    def set_values(self, values):
        self.values = list(dict.fromkeys(values))
        self.setToolTip(text("、", ", ").join(self.values))
        self._chips()
        self.changed.emit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._chips()

    def _chips(self):
        while self.line.count() > 1:
            old = self.line.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        space = self.width() - 68
        shown = 0
        for value in self.values:
            if shown and self.fontMetrics().horizontalAdvance(value) + 40 > space:
                break
            label = self.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, max(28, space - 34))
            chip = button(label.replace("&", "&&") + "  ×", "tag")
            chip.setToolTip(value)
            chip.clicked.connect(lambda _, v=value: self.set_values([x for x in self.values if x != v]))
            self.line.insertWidget(shown, chip)
            chip.show()
            shown += 1
            space -= chip.sizeHint().width() + 3
        more = len(self.values) - shown
        self.choose.setText((f"+{more}  ▾" if more else "＋") if shown else text("选择标签…  ▾", "Select values…  ▾"))

    def open_picker(self):
        self.search.clear()
        self.popup.setMinimumWidth(max(300, self.width()))
        src = self.choice[1]
        self.key = (src["source_id"], src["index"]) if "source_id" in src else None
        if self.key is not None:
            self.editor.request_values(self.key)
        self.refresh()
        self.popup.popup(self.mapToGlobal(self.rect().bottomLeft()))
        self.search.setFocus()

    def _loaded(self, key, values, error):
        if self.popup.isVisible() and self.key == key:
            self.refresh()

    def refresh(self):
        if self.key is None:
            values, hint = self.choice[4] if self.choice and len(self.choice) > 4 else [], ""
        else:
            values, hint = self.editor.suggestions.get(self.key, ([], text("读取中…", "Loading…")))
        self.options.clear()
        query = self.search.text().strip().casefold()
        for value in dict.fromkeys([*values, *self.values]):
            if query in value.casefold():
                item = QListWidgetItem(value, self.options)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if value in self.values else Qt.CheckState.Unchecked)
        self.hint.setText(hint or text("可多选，点击外部收起", "Select multiple values. Click outside to close."))

    def toggle(self, item):
        v = item.text()
        self.set_values([x for x in self.values if x != v] if v in self.values else [*self.values, v])
        item.setCheckState(Qt.CheckState.Checked if v in self.values else Qt.CheckState.Unchecked)

    def add_text(self):
        v = self.search.text().strip()
        if v:
            self.set_values([*self.values, v])
            self.search.clear()


class ConditionRow(QWidget):
    def __init__(self, group, selected_key=None):
        super().__init__()
        self.id = uuid4().hex[:12]
        self.setObjectName("filterRow")
        self.editor = group.editor
        self.choices = self.editor.choices
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(7)
        self.source = QComboBox()
        self.source.setEditable(True)
        self.source.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.source.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.source.setMinimumContentsLength(10)
        self.source.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        self.source.completer().setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.source.lineEdit().setPlaceholderText(text("选择信号或列", "Select a signal or column"))
        self.source.addItems([item[0] for item in self.choices])
        self.source.setCurrentIndex(next((i for i, c in enumerate(self.choices) if selected_key and c[2] == selected_key), -1))
        self.kind = QComboBox()
        for zh, en, k in [("文本", "Text", "text"), ("数值", "Number", "number"), ("布尔", "Boolean", "bool")]:
            self.kind.addItem(text(zh, en), k)
        self.op = QComboBox()
        self.kind.setObjectName("kind")
        self.op.setObjectName("operator")
        self.value = QLineEdit()
        self.boolean = QComboBox()
        self.boolean.addItems(["True", "False"])
        self.boolean.setPlaceholderText(text("请选择", "Choose"))
        self.tags = TagPicker(self.editor)
        self.slot = QWidget()
        self.slot.setObjectName("filterSlot")
        slot = QHBoxLayout(self.slot)
        slot.setContentsMargins(0, 0, 0, 0)
        for widget in (self.value, self.boolean, self.tags):
            slot.addWidget(widget)
        self.slot.setMinimumWidth(145)
        for w in (self.slot, self.source):
            w.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.source.setMinimumWidth(132)
        self.slot.setFixedHeight(34)
        self.remove = button("×", "remove")
        self.remove.setFixedWidth(28)
        self.remove.setToolTip(text("删除条件", "Remove condition"))
        self.remove.setAccessibleName(self.remove.toolTip())
        self.remove.clicked.connect(lambda: group.remove_item(self))
        for widget, stretch in ((self.source, 5), (self.kind, 0), (self.op, 0), (self.slot, 4), (self.remove, 0)):
            line.addWidget(widget, stretch)
        self._source_changed()
        self.source.currentIndexChanged.connect(self._source_changed)
        self.kind.currentIndexChanged.connect(self._type_changed)
        self.op.currentIndexChanged.connect(self._operator_changed)
        for signal in (self.source.currentTextChanged, self.boolean.currentIndexChanged, self.value.textChanged,
                       self.tags.changed, self.op.currentIndexChanged, self.kind.currentIndexChanged,
                       self.source.currentIndexChanged):
            signal.connect(self.editor.invalidate)

    def enterEvent(self, event):
        self._hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover(False)
        super().leaveEvent(event)

    def _hover(self, active):
        self.remove.setProperty("active", active)
        self.remove.style().unpolish(self.remove)
        self.remove.style().polish(self.remove)

    def _source_changed(self):
        idx = self.source.currentIndex()
        self.tags.choice = self.choices[idx] if idx >= 0 else None
        self.source.setToolTip(self.source.itemText(idx))
        self.source.lineEdit().setCursorPosition(0)
        for w in (self.kind, self.op, self.slot):
            w.setEnabled(idx >= 0)
        self.kind.blockSignals(True)
        self.kind.setCurrentIndex(self.kind.findData(self.choices[idx][3]) if idx >= 0 else 0)
        self.kind.blockSignals(False)
        self._type_changed()

    def _type_changed(self):
        kind = self.kind.currentData()
        self.op.blockSignals(True)
        self.op.clear()
        self.op.addItem(text("等于", "Equals"), "eq")
        self.op.addItem(text("不等于", "Not equal"), "ne")
        if kind == "number":
            for symbol, op in [(">", "gt"), ("≥", "ge"), ("<", "lt"), ("≤", "le")]:
                self.op.addItem(symbol, op)
        elif kind == "text":
            self.op.addItem(text("包含任意", "Is any of"), "in")
            self.op.addItem(text("不包含", "Is none of"), "notin")
        self.op.addItem(text("为空", "Is empty"), "empty")
        self.op.addItem(text("不为空", "Is not empty"), "notempty")
        self.op.blockSignals(False)
        self.boolean.setCurrentIndex(-1)
        self.value.clear()
        self.tags.set_values([])
        self._operator_changed()

    def _operator_changed(self):
        op = self.op.currentData()
        kind = self.kind.currentData()
        self.value.setVisible(op not in NO_VALUE + MULTIPLE and kind != "bool")
        self.boolean.setVisible(op not in NO_VALUE and kind == "bool")
        self.tags.setVisible(op in MULTIPLE)
        self.value.setPlaceholderText(text("输入数值", "Enter a number") if kind == "number" else text("输入状态", "Enter a state"))

    def tree(self) -> FilterRule:
        idx = self.source.currentIndex()
        field = self.source.currentText() if idx >= 0 and self.source.currentText() == self.source.itemText(idx) else ""
        op = self.op.currentData()
        value = self.value.text().strip() or None
        if op in NO_VALUE:
            value = None
        elif op in MULTIPLE:
            value = list(self.tags.values)
        elif self.kind.currentData() == "bool":
            value = self.boolean.currentText() or None
        elif self.kind.currentData() == "number" and value:
            try:
                number = float(value)
                if math.isfinite(number):
                    value = number
            except ValueError:
                pass
        return FilterRule(id=self.id, type="rule", field=field, operator=op, value=value)

    def condition(self):
        rule = self.tree()
        if not rule["field"]:
            raise ValueError(text("请选择信号或列。", "Choose a signal or column."))
        op, value = rule["operator"], rule["value"]
        if op not in NO_VALUE:
            if value is None or value == []:
                raise ValueError(text("请填写或选择条件值。", "Enter or select a value."))
            if self.kind.currentData() == "number" and not isinstance(value, float):
                raise ValueError(text("请输入有限数值。", "Enter a finite number."))
            if self.kind.currentData() == "bool":
                value = value == "True"
        return dict(self.choices[self.source.currentIndex()][1], op=op, value=value)

    def restore(self, spec):
        idx = next((i for i, choice in enumerate(self.choices)
                    if all(spec.get(k) == v for k, v in choice[1].items())), -1)
        self.source.setCurrentIndex(idx)
        value = spec["value"]
        if value is not None:
            kind = "bool" if isinstance(value, bool) else "text" if isinstance(value, (str, list)) else "number"
            self.kind.setCurrentIndex(self.kind.findData(kind))
        self.op.setCurrentIndex(self.op.findData(spec["op"]))
        if isinstance(value, bool):
            self.boolean.setCurrentIndex(int(not value))
        elif isinstance(value, list):
            self.tags.set_values(value)
        elif value is not None:
            self.value.setText(str(value))

    def description(self, *, full=False):
        rule = self.tree()
        field = rule["field"] or text("选择信号", "Choose field")
        if not full and field not in self.editor.ambiguous:
            field = field.split("  ·  ")[0]
        op, value = rule["operator"], rule["value"]
        if op in NO_VALUE:
            return f"{field} {self.op.currentText()}"
        if isinstance(value, list):
            value = text("、", ", ").join(value)
        if value is None or value == "":
            value = "…"
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        symbol = {"eq": "=", "ne": "≠"}.get(op, self.op.currentText())
        return f"{field} {symbol} {value}"


class ConditionGroup(QFrame):
    """The only editable connector belongs to the group and follows the second item."""

    def __init__(self, editor, parent_group=None):
        super().__init__()
        self.id = uuid4().hex[:12]
        self.editor = editor
        self.parent_group = parent_group
        self.depth = parent_group.depth + 1 if parent_group else 1
        self.items = []
        self.setObjectName("subgroup" if parent_group else "filterRoot")
        self.form = QVBoxLayout(self)
        self.form.setContentsMargins(*(12, 11, 10, 8) if parent_group else (0, 4, 3, 4))
        self.form.setSpacing(9)
        self.form.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.join = QComboBox(self)
        self.join.setObjectName("logic")
        self.join.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.join.addItems([text("且 (AND)", "And"), text("或 (OR)", "Or")])
        self.join.setToolTip(text("切换本组所有条件的连接方式", "Change the logic for this whole group"))
        self.join.hide()
        self.join.setCurrentIndex(1 - parent_group.join.currentIndex() if parent_group else 0)
        self.join.currentIndexChanged.connect(self.sync_logic)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(5)
        self.add = button(text("＋ 添加条件", "+ Add condition"))
        self.add.clicked.connect(lambda: self.add_row())
        self.actions.addWidget(self.add)
        if parent_group:
            self.actions.addStretch()
            self.remove = button(text("删除组", "Remove group"))
            self.remove.clicked.connect(lambda: parent_group.remove_item(self))
            self.actions.addWidget(self.remove)
        else:
            self.add_group_button = button(text("＋ 添加条件组", "+ Add group"))
            self.add_group_button.clicked.connect(lambda: self.add_group())
            self.actions.addWidget(self.add_group_button)
            self.actions.addStretch()
        self.form.addLayout(self.actions)

    def sync_logic(self):
        for i, item in enumerate(self.items):
            item.word.setVisible(i != 1)
            if i == 1:
                if self.join.parentWidget() is not item.connector:
                    item.connector.layout().addWidget(self.join)
                self.join.show()
            else:
                word = text("且", "And") if not self.join.currentIndex() else text("或", "Or")
                item.word.setText(text("当", "Where") if i == 0 else word)
        if len(self.items) < 2:
            self.join.hide()
            self.join.setParent(self)
        self.editor.invalidate()

    def _append(self, item):
        item.line = QWidget(self)
        item.line.setObjectName("filterLine")
        layout = QHBoxLayout(item.line)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        item.word = QLabel()
        item.word.setObjectName("muted")
        item.word.setContentsMargins(8, 0, 0, 0)
        item.connector = QWidget()
        item.connector.setObjectName("filterLine")
        item.connector.setFixedSize(102, 34)
        connector = QHBoxLayout(item.connector)
        connector.setContentsMargins(0, 0, 0, 0)
        connector.addWidget(item.word)
        layout.addWidget(item.connector, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(item, 1)
        self.form.insertWidget(len(self.items), item.line)
        self.items.append(item)
        self.sync_logic()
        if self.isVisible():
            item.line.show()
            QTimer.singleShot(0, item, lambda: self.editor.scroll.ensureWidgetVisible(item))

    def add_row(self, selected_key=None, spec=None):
        row = ConditionRow(self, selected_key)
        if spec is not None:
            row.restore(spec)
        self._append(row)
        return row

    def add_group(self, spec=None):
        if self.depth >= MAX_GROUP_DEPTH:
            raise ValueError(text("条件组仅支持两层。", "Only two group levels are supported."))
        group = ConditionGroup(self.editor, self)
        if spec is None:
            group.add_row()
        else:
            group.restore(spec)
        self._append(group)
        return group

    def remove_item(self, item):
        self.items.remove(item)
        self.form.removeWidget(item.line)
        item.line.hide()
        self.sync_logic()
        item.line.deleteLater()
        if not self.items:
            if self.parent_group:
                self.parent_group.remove_item(self)
            else:
                self.join.setCurrentIndex(0)
                self.add_row()

    def restore(self, spec):
        self.join.setCurrentIndex(int(spec.get("any", False)))
        for child in spec["conditions"]:
            if "conditions" in child:
                self.add_group(child)
            else:
                self.add_row(spec=child)

    def leaves(self):
        for item in self.items:
            if isinstance(item, ConditionGroup):
                yield from item.leaves()
            else:
                yield item

    def update_controls(self, can_add):
        self.add.setEnabled(can_add)
        if not self.parent_group:
            self.add_group_button.setEnabled(can_add)
        for item in self.items:
            if isinstance(item, ConditionGroup):
                item.update_controls(can_add)

    def tree(self) -> FilterGroup:
        return FilterGroup(id=self.id, type="group", logic="OR" if self.join.currentIndex() else "AND",
                           children=[item.tree() for item in self.items])

    def condition(self):
        return dict(conditions=[item.condition() for item in self.items], any=bool(self.join.currentIndex()))

    def description(self, *, full=False):
        parts = []
        for item in self.items:
            part = item.description(full=full)
            parts.append(f"({part})" if isinstance(item, ConditionGroup) else part)
        logic = text(" 或 ", " OR ") if self.join.currentIndex() else text(" 且 ", " AND ")
        return logic.join(parts)
