"""Build interval annotations from table columns and full-resolution signal samples."""
from __future__ import annotations

import json
from collections import Counter

from PySide6.QtCore import Qt, QThreadPool, Signal
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QPushButton, QScrollArea, QVBoxLayout, QPlainTextEdit, QWidget,
)

try:
    import advanced_filter as af
    import event_annotations as annotations
    import event_search_model
    import external_signal_tree
    import i18n
except ImportError:
    from gui import advanced_filter as af
    from gui import event_annotations as annotations, event_search_model, external_signal_tree, i18n


def _text(zh, en):
    return en if i18n.is_english() else zh


def available_inputs(session, records):
    """Keep file identity and column index even for unchecked, text-only and duplicate headers."""
    choices = []
    mapped = set()
    for rec, title in zip(records, external_signal_tree.external_source_labels(records)):
        if rec.is_merged or rec.status != "ready":
            continue
        spec = rec.build_load_spec()
        imported = {c["index"]: c for c in spec["columns"]}
        counts = {s["key"]: s.get("count") for s in rec.signals}
        headers = dict(enumerate(rec.recipe.get("header_columns") or []))
        headers.update({idx: c["name"] for idx, c in imported.items()})
        if rec.sheet_name:
            title += f" [{rec.sheet_name}]"
        for idx, name in sorted(headers.items()):
            if idx in (spec["time_col_index"], spec["date_col_index"]):
                continue
            key = imported.get(idx, {}).get("key")
            if key:
                mapped.add(key)
            choices.append((f"{name or 'Col'}  ·  {title}  [{idx}]",
                            dict(source_id=rec.source_id, index=idx), key,
                            "number" if counts.get(key) else "text"))
    for s in session.info().get("signals", []):
        key = s.get("key")
        if not key or key in mapped:
            continue
        choices.append((f"{s.get('signal') or key}  ·  {key}", dict(key=key), key,
                        "text" if s.get("enum_values") else "number", list((s.get("enum_values") or {}).values())))
    return choices


def _tree_json(node, indent=""):
    """Keep one rule per line and show grouping by indentation."""
    if node["type"] == "rule":
        return indent + json.dumps(node, ensure_ascii=False)
    header = json.dumps({k: v for k, v in node.items() if k != "children"})[:-1]
    children = ",\n".join(_tree_json(item, indent + "    ") for item in node["children"])
    return indent + header + ', "children": [\n' + children + "\n" + indent + "]}"


class StateAnnotationDialog(QDialog):
    values_ready = Signal(object, object, str)

    def __init__(self, session, choices, store, parent=None, selected_key=None, *, filter_mode=False, initial=None):
        super().__init__(parent)
        surface = QWidget(self)
        surface.setObjectName("advancedFilter")
        surface.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        surface.setStyleSheet(af.editor_style())
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(surface)
        title = _text("高级筛选", "Advanced filter") if filter_mode else _text("按条件标注", "Label by condition")
        self.setWindowTitle(title)
        self.resize(1000, 670)
        self._screen_handle = None
        self.session, self.choices, self.store = session, choices, store
        counts = Counter(item[0].split("  ·  ")[0] for item in choices)
        self.ambiguous = {item[0] for item in choices if counts[item[0].split("  ·  ")[0]] > 1}
        self.suggestions = {}
        self.values_ready.connect(self._cache_values, Qt.ConnectionType.QueuedConnection)
        self._building = True
        self.runner = event_search_model.EventSearchRunner(self)
        self.runner.finished.connect(self._finished)
        self.runner.failed.connect(self._failed)
        layout = QVBoxLayout(surface)
        layout.setContentsMargins(22, 17, 22, 16)
        layout.setSpacing(12)
        heading = QHBoxLayout()
        heading_label = QLabel(title)
        heading_label.setObjectName("filterTitle")
        heading.addWidget(heading_label)
        heading.addStretch()
        self.duration = QDoubleSpinBox()
        self.duration.setDecimals(4)
        self.duration.setFixedWidth(134)
        self.duration.setRange(0, 1e9)
        self.duration.setSuffix(" s")
        self.duration.setSpecialValueText(_text("不限", "Any"))
        self.duration.setToolTip(_text("按最终匹配的连续区间计算。", "Applies to the final continuous intervals."))
        heading.addWidget(QLabel(i18n.tr("最短持续")))
        heading.addWidget(self.duration)
        layout.addLayout(heading)
        self.scroll = QScrollArea()
        self.scroll.viewport().setObjectName("filterViewport")
        self.scroll.setWidgetResizable(True)
        self.scroll.setMinimumHeight(150)
        layout.addWidget(self.scroll, 1)
        self.expression = QLabel()
        self.expression.setObjectName("summary")
        self.expression.setWordWrap(True)
        self.expression.setTextFormat(Qt.TextFormat.PlainText)
        self.expression.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        summary = QScrollArea()
        summary.setWidgetResizable(True)
        summary.setWidget(self.expression)
        summary.viewport().setObjectName("filterViewport")
        summary.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.summary = summary
        layout.addWidget(summary)
        controls = QHBoxLayout()
        self.json_toggle = af.button(_text("▾ 筛选树 JSON", "▾ Filter JSON"))
        self.json_toggle.setCheckable(True)
        self.json_toggle.setChecked(True)
        controls.addWidget(self.json_toggle)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        controls.addWidget(self.status, 1)
        self.preview = QPushButton(_text("预览区间", "Preview intervals"))
        self.preview.clicked.connect(lambda: self.search())
        controls.addWidget(self.preview)
        layout.addLayout(controls)
        detail = QHBoxLayout()
        self.json_view = QPlainTextEdit()
        self.json_view.setReadOnly(True)
        self.json_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.json_view.setFixedHeight(145)
        self.json_toggle.toggled.connect(self._toggle_json)
        detail.addWidget(self.json_view, 1)
        self.results = QListWidget()
        self.results.setObjectName("intervals")
        self.results.setAlternatingRowColors(True)
        self.results.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.results.setFixedHeight(145)
        self.results.hide()
        detail.addWidget(self.results, 1)
        layout.addLayout(detail)
        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFixedHeight(1)
        layout.addWidget(divider)
        footer = QHBoxLayout()
        self.reset = af.button(_text("重置", "Reset"))
        self.reset.clicked.connect(lambda: self._populate())
        footer.addWidget(self.reset)
        self.label = QLineEdit()
        self.label.setMaxLength(annotations.MAX_ANNOTATION_LABEL)
        self.label.setPlaceholderText(_text("标注名称，例如 放电", "Label, e.g. Discharge"))
        self.color = QComboBox()
        for zh, color in annotations.ANNOTATION_COLORS:
            self.color.addItem(i18n.tr(zh), color)
        cancel = af.button(i18n.tr("取消"))
        cancel.clicked.connect(self.reject)
        self.apply = QPushButton(_text("添加标注", "Add annotations"))
        self.plot = QPushButton(_text("应用筛选", "Apply filter"))
        self.plot.clicked.connect(lambda: self.submit(self.commit_filter))
        self.apply.clicked.connect(lambda: self.submit(self.commit))
        primary = self.plot if filter_mode else self.apply
        primary.setObjectName("primaryButton")
        primary.setDefault(True)
        if filter_mode:
            footer.addStretch()
        for widget in (self.label, self.color, self.apply):
            widget.setVisible(not filter_mode)
        for widget in (self.label, self.color, cancel, self.plot, self.apply):
            footer.addWidget(widget)
        layout.addLayout(footer)
        self.duration.valueChanged.connect(self.invalidate)
        self._populate(initial, selected_key)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        # Only a native window knows its title bar height at the current DPI.
        handle = self.windowHandle()
        if handle is not None and handle is not self._screen_handle:
            handle.screenChanged.connect(self._fit_to_screen, Qt.ConnectionType.QueuedConnection)
            self._screen_handle = handle
        self._fit_to_screen()

    def _fit_to_screen(self) -> None:
        screen = self.screen()
        if screen is None or self.isMaximized() or self.isFullScreen():
            return
        available = screen.availableGeometry()
        frame = self.frameGeometry().size() - self.size()
        size = self.size().boundedTo(available.size() - frame)
        if size != self.size():
            self.resize(size)
            if not available.contains(self.frameGeometry()):
                self.move(self.pos() + available.center() - self.frameGeometry().center())

    def _toggle_json(self, visible):
        self.json_view.setVisible(visible)
        self.json_toggle.setText(("▾ " if visible else "▸ ") + _text("筛选树 JSON", "Filter JSON"))

    def _populate(self, initial=None, selected_key=None):
        self._building = True
        old = self.scroll.takeWidget()
        if old:
            old.deleteLater()
        self.root = af.ConditionGroup(self)
        self.join = self.root.join
        self.add = self.root.add
        self.scroll.setWidget(self.root)
        self.duration.setValue(0)
        if initial and not selected_key:
            self.duration.setValue(initial.get("min_duration", 0))
            self.root.restore(initial)
        else:
            self.add_row(selected_key)
        self._building = False
        self.invalidate()

    @property
    def rows(self):
        return list(self.root.leaves())

    def add_row(self, selected_key=None):
        return self.root.add_row(selected_key)

    def request_values(self, key):
        if key not in self.suggestions:
            self.suggestions[key] = ([], _text("正在读取候选值…", "Loading suggestions…"))
            QThreadPool.globalInstance().start(af.ValueJob(self.session, key, self.values_ready))

    def _cache_values(self, key, values, error):
        if len(values) == 256:
            error = _text("显示前 256 项，可手动输入其他值。", "Showing 256 suggestions. Type to add others.")
        self.suggestions[key] = values, error

    def invalidate(self):
        if self._building:
            return
        self.preview_spec = self.filter_spec = self.pending = None
        self.runner.cancel()
        self.matches = []
        self.results.clear()
        self.results.hide()
        self.status.clear()
        self.preview.setEnabled(True)
        self.root.update_controls(len(self.rows) < af.MAX_CONDITIONS)
        self.tree = self.root.tree()
        bar = self.json_view.verticalScrollBar()
        pos = bar.value()
        self.json_view.setPlainText(_tree_json(self.tree))
        bar.setValue(pos)
        self.expression.setText(self.root.description())
        self._fit_summary()
        try:
            self.root.condition()
            complete = True
        except ValueError:
            complete = False
        self.plot.setEnabled(complete)
        self.apply.setEnabled(complete)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_summary()

    def _fit_summary(self):
        height = self.expression.heightForWidth(max(220, self.width() - 65))
        self.summary.setFixedHeight(min(84, max(34, height + 4)))

    def submit(self, action):
        if self.matches:
            action()
        else:
            self.search(action)

    def search(self, action=None):
        self.invalidate()
        try:
            self.preview_spec = dict(self.root.condition(), min_duration=self.duration.value())
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.pending = action
        for btn in (self.preview, self.apply, self.plot):
            btn.setEnabled(False)
        self.status.setText(_text("正在匹配…", "Matching…"))
        self.runner.start(self.session, self.preview_spec, state_ranges=True)

    def _failed(self, token, message):
        self.preview.setEnabled(True)
        self.pending = None
        self.status.setText(message)

    def _finished(self, token, matches):
        self.matches = matches
        self.preview.setEnabled(True)
        self.apply.setEnabled(bool(matches))
        self.plot.setEnabled(bool(matches))
        n = len(matches)
        self.status.setText(_text(f"匹配 {n} 个区间", f"{n} intervals"))
        for item in matches:
            a, b = item["start"], item["end"]
            self.results.addItem(f"  {a:.6f} s   →   {b:.6f} s      Δt  {b-a:.6f} s")
        self.results.setVisible(bool(matches))
        action, self.pending = self.pending, None
        if matches and action:
            action()

    def done(self, result):
        self.runner.cancel()
        self.pending = None
        super().done(result)

    def condition_description(self):
        return self.root.description(full=True)

    def commit_filter(self):
        if not self.matches:
            return
        self.filter_spec = self.preview_spec
        self.accept()

    def commit(self):
        name = self.label.text().strip()
        if not name:
            self.status.setText(_text("请填写标注名称。", "Enter a label."))
            self.label.setFocus()
            return
        old = self.store.annotations()
        seen = {(a.label, a.start, a.end) for a in old}
        note = self.condition_description()
        new = [annotations.Annotation(e["start"], e["end"], name, note, color=self.color.currentData())
               for e in self.matches if (name, e["start"], e["end"]) not in seen]
        if not new:
            self.status.setText(_text("这些区间已有同名标注。", "These annotations already exist."))
            return
        if len(old) + len(new) > annotations.MAX_ANNOTATIONS:
            self.status.setText(_text("标注总数将超过 2000 条，请缩小范围。", "Over 2,000 annotations. Narrow the search."))
            return
        self.store.load_payload([*old, *new])
        self.accept()
