"""Signal catalog additions. Keys come from the source, never the display label."""
from __future__ import annotations

import logging
from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QStandardItem
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QMenu, QSizePolicy, QToolButton, QWidget

try:
    import external_signal_tree
    import i18n
    import icons
    import presets
    import theme_tokens
    from blf_widgets import MDF_VIRTUAL_CHANNEL
    from computed_expr import ComputedSignalSpec
    from signal_tree import (
        CH_ROLE, KEY_ROLE, MSG_FRAMES_ROLE, MSG_ROLE, SIG_ROLE, NODE_CHANNEL, NODE_MESSAGE, NODE_ROLE,
        NODE_SIGNAL, SOURCE_KIND_ROLE, UNIT_ROLE,
    )
    from workspace_signal_sort_drag import DragPayload, DropDecision
except ImportError:
    from gui import external_signal_tree, i18n, icons, presets, theme_tokens
    from gui.blf_widgets import MDF_VIRTUAL_CHANNEL
    from gui.computed_expr import ComputedSignalSpec
    from gui.signal_tree import (
        CH_ROLE, KEY_ROLE, MSG_FRAMES_ROLE, MSG_ROLE, SIG_ROLE, NODE_CHANNEL, NODE_MESSAGE, NODE_ROLE,
        NODE_SIGNAL, SOURCE_KIND_ROLE, UNIT_ROLE,
    )
    from gui.workspace_signal_sort_drag import DragPayload, DropDecision


def _text(zh: str, en: str) -> str:
    return en if i18n.current_language() == "en" else zh


COMPUTED_GROUP_CHANNEL = -2
VAR_SPEC_ROLE = Qt.ItemDataRole.UserRole + 18
ENUM_ROLE = Qt.ItemDataRole.UserRole + 19


def catalog_signals(model, key_for_item):
    """Collect the same signal metadata as the formula editor, without changing selection."""
    def leaves(item):
        if item.data(NODE_ROLE) == NODE_SIGNAL:
            yield {"key": key_for_item(item), "signal": item.data(SIG_ROLE),
                   "unit": item.data(UNIT_ROLE) or "", "message": item.data(MSG_ROLE)}
        for index in range(item.rowCount()):
            yield from leaves(item.child(index))

    return list(leaves(model.invisibleRootItem()))


def saved_variables(catalog: Callable[[], list[dict]]) -> list[dict]:
    """Use the formula editor's catalog resolution, including its rebinding rules."""
    try:
        from formula_dialog_v2 import _compute_dbc_fingerprint
    except ImportError:
        from gui.formula_dialog_v2 import _compute_dbc_fingerprint
    from cli.schema import CliError
    from cli.v2_variables import VARIABLES_FILENAME, VariableStore

    entries = {}
    signals = fingerprint = None
    for filename in ("computed_variables.json", VARIABLES_FILENAME):
        path = presets.config_dir() / filename
        if not path.is_file():
            continue
        try:
            store = VariableStore(path)
        except (OSError, ValueError, CliError, TypeError) as exc:
            logging.getLogger(__name__).warning("Variable library unavailable: %s", exc)
            continue
        if signals is None:
            signals = catalog()
            fingerprint = _compute_dbc_fingerprint(signals)
        for variable in store.list_all():
            if variable.key in entries:
                continue
            binding = store.resolve_bindings_for_dbc(variable.id, [fingerprint], signals)
            entries[variable.key] = {
                **variable.to_dict(), "vars": binding["resolved"],
                "unbound": list(binding["unbound"]),
            }
    return list(entries.values())


def build_computed_group(make_node, specs, selected_keys, get_error, catalog) -> QStandardItem | None:
    active = {spec.key: spec for spec in specs}
    saved = [v for v in saved_variables(catalog) if v["key"] not in active]
    if not active and not saved:
        return None
    title = _text("计算变量 (ƒ)", "Computed variables (ƒ)")
    message = _text("当前工程与变量库", "Project and saved variables")
    group = make_node(title, NODE_CHANNEL, "计算变量 公式 computed formula variable calc ƒ",
                      title, tristate=True, channel=COMPUTED_GROUP_CHANNEL)
    node = make_node(message, NODE_MESSAGE, message, message, tristate=True,
                     channel=COMPUTED_GROUP_CHANNEL, message=message)
    group.setData("computed", SOURCE_KIND_ROLE)
    node.setData("computed", SOURCE_KIND_ROLE)
    selected = set(selected_keys)
    available = 0
    for raw in [*(spec.to_dict() for spec in specs), *saved]:
        key, name, unit = raw["key"], raw["name"], raw.get("unit", "")
        error = get_error(key)
        unbound = raw.get("unbound")
        detail = f"ƒ {name}" + (f"  [{unit}]" if unit else "")
        tip = f"{detail}\n{raw['expr']}"
        if unbound:
            detail += _text(" · 待绑定", " · Unbound")
            tip += _text("\n请在公式编辑器中绑定 ", "\nBind in the formula editor: ") + ", ".join(unbound)
        elif error:
            detail += _text(" · 计算失败", " · Error")
            tip += f"\n{error}"
        elif key not in active:
            detail += _text(" · 变量库", " · Saved")
        leaf = make_node(detail, NODE_SIGNAL, f"{name} {unit} {raw['expr']} calc computed 公式",
                         tip, channel=COMPUTED_GROUP_CHANNEL, message=message, signal=name,
                         checkable=not unbound)
        leaf.setData(key, KEY_ROLE)
        leaf.setData(unit, UNIT_ROLE)
        leaf.setData("computed", SOURCE_KIND_ROLE)
        ready = int(not error and not unbound)
        available += ready
        leaf.setData(ready, MSG_FRAMES_ROLE)
        if error or unbound:
            leaf.setForeground(QColor(theme_tokens.current().error if error else theme_tokens.current().warning))
        if key not in active:
            leaf.setData(raw, VAR_SPEC_ROLE)
        if not unbound:
            leaf.setCheckState(Qt.CheckState.Checked if key in selected else Qt.CheckState.Unchecked)
        node.appendRow(leaf)
    node.setData(available, MSG_FRAMES_ROLE)
    group.appendRow(node)
    return group


def register_checked_variables(workspace, leaves):
    """Register saved variables only on explicit selection, preserving their stable keys."""
    for leaf in leaves:
        if leaf is None or leaf.data(SOURCE_KIND_ROLE) != "computed":
            continue
        raw = leaf.data(VAR_SPEC_ROLE)
        if not raw or raw.get("unbound") or leaf.checkState() != Qt.CheckState.Checked:
            continue
        if workspace.computed_spec(raw["key"]) is not None:
            continue
        spec = ComputedSignalSpec.from_dict(raw)
        if spec:
            workspace.register_computed_signal(spec)


class LibraryFacetBar(QFrame):
    """Source/channel & unit facet filter row for the Unified Signal Library."""

    changed = Signal()

    def __init__(self, proxy, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.proxy = proxy
        self.setObjectName("libraryFacetBar")
        self._guard = False

        self.setStyleSheet("QComboBox { min-height: 20px; padding: 2px 8px; }")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)

        self.cmb_source = QComboBox(self)
        self.cmb_source.setObjectName("librarySourceFilter")
        self.cmb_source.setFixedHeight(30)
        self.cmb_source.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.cmb_source.currentIndexChanged.connect(self._on_source_changed)
        row.addWidget(self.cmb_source, 1)

        self.cmb_unit = QComboBox(self)
        self.cmb_unit.setObjectName("libraryUnitFilter")
        self.cmb_unit.setFixedHeight(30)
        self.cmb_unit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.cmb_unit.currentIndexChanged.connect(self._on_unit_changed)
        row.addWidget(self.cmb_unit, 1)

        self.btn_reset = QToolButton(self)
        self.btn_reset.setObjectName("panelActionBtn")
        self.btn_reset.setFixedSize(25, 25)
        self.btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset.clicked.connect(self.reset_facets)
        self.btn_reset.setVisible(False)
        row.addWidget(self.btn_reset, 0)

        self.refresh_options(None)
        self.apply_theme()

    def _on_source_changed(self, _idx: int) -> None:
        if self._guard:
            return
        val = str(self.cmb_source.currentData() or "")
        self.proxy.set_source_filter(val)
        self._sync_reset_btn()
        self.changed.emit()

    def _on_unit_changed(self, _idx: int) -> None:
        if self._guard:
            return
        val = str(self.cmb_unit.currentData() or "")
        self.proxy.set_unit_filter(val)
        self._sync_reset_btn()
        self.changed.emit()

    def _sync_reset_btn(self) -> None:
        active = bool(self.proxy.source_filter() or self.proxy.unit_filter())
        self.btn_reset.setVisible(active)

    def reset_facets(self) -> None:
        self._guard = True
        try:
            self.cmb_source.setCurrentIndex(0)
            self.cmb_unit.setCurrentIndex(0)
        finally:
            self._guard = False
        self.proxy.set_source_filter("")
        self.proxy.set_unit_filter("")
        self._sync_reset_btn()
        self.changed.emit()

    def refresh_options(self, signal_model) -> None:
        cur_src = self.proxy.source_filter()
        cur_unit = self.proxy.unit_filter()

        can_channels: list[int] = []
        has_mdf = False
        has_ext = False
        has_comp = False
        units: set[str] = set()
        has_unitless = False

        if signal_model is not None:
            def _walk_units(parent_item: QStandardItem) -> None:
                nonlocal has_unitless
                for r in range(parent_item.rowCount()):
                    ch_it = parent_item.child(r)
                    if ch_it is None:
                        continue
                    if ch_it.data(NODE_ROLE) == NODE_SIGNAL:
                        u = str(ch_it.data(UNIT_ROLE) or "").strip()
                        if u:
                            units.add(u)
                        else:
                            has_unitless = True
                    else:
                        _walk_units(ch_it)

            for row in range(signal_model.rowCount()):
                top = signal_model.item(row)
                if top is None:
                    continue
                ch_raw = top.data(CH_ROLE)
                try:
                    ch_num = int(ch_raw) if ch_raw is not None else 0
                except (TypeError, ValueError):
                    ch_num = 0
                sk = str(top.data(SOURCE_KIND_ROLE) or "")
                if ch_num == MDF_VIRTUAL_CHANNEL or sk == "mdf":
                    has_mdf = True
                elif ch_num == external_signal_tree.EXTERNAL_GROUP_CHANNEL or sk == "external":
                    has_ext = True
                elif ch_num == COMPUTED_GROUP_CHANNEL or sk == "computed":
                    has_comp = True
                elif ch_num > 0:
                    can_channels.append(ch_num)
                _walk_units(top)

        self._guard = True
        try:
            self.cmb_source.clear()
            self.cmb_source.addItem(_text("来源：全部", "Source: All"), "")
            if can_channels:
                self.cmb_source.addItem(_text("CAN 总线", "CAN Bus"), "kind:can")
                for ch in sorted(set(can_channels)):
                    self.cmb_source.addItem(f"  Ch{ch}", f"ch:{ch}")
            if has_mdf:
                self.cmb_source.addItem("INCA / MDF", "kind:mdf")
            if has_ext:
                self.cmb_source.addItem(_text("外部数据", "External Data"), "kind:external")
            if has_comp:
                self.cmb_source.addItem(_text("计算变量 (ƒ)", "Computed (ƒ)"), "kind:computed")
            src_idx = self.cmb_source.findData(cur_src)
            self.cmb_source.setCurrentIndex(src_idx if src_idx >= 0 else 0)
            if src_idx < 0 and cur_src:
                self.proxy.set_source_filter("")

            self.cmb_unit.clear()
            self.cmb_unit.addItem(_text("单位：全部", "Unit: All"), "")
            for u in sorted(units, key=str.lower):
                self.cmb_unit.addItem(u, u)
            if has_unitless:
                self.cmb_unit.addItem(_text("（无单位）", "(Unitless)"), "__none__")
            unit_idx = self.cmb_unit.findData(cur_unit)
            self.cmb_unit.setCurrentIndex(unit_idx if unit_idx >= 0 else 0)
            if unit_idx < 0 and cur_unit:
                self.proxy.set_unit_filter("")
        finally:
            self._guard = False

        self.cmb_source.setToolTip(_text("按数据来源或通道筛选信号库", "Filter signal library by data source or channel"))
        self.cmb_unit.setToolTip(_text("按物理单位筛选信号库", "Filter signal library by unit"))
        self.btn_reset.setToolTip(_text("重置来源与单位筛选", "Reset source & unit filters"))
        self._sync_reset_btn()

    def apply_theme(self) -> None:
        pal = theme_tokens.current()
        self.btn_reset.setIcon(icons.icon("clear", size=13, color=pal.text_secondary))


def populate_add_to_lane_menu(menu: QMenu, window, signal_keys: list[str]) -> None:
    """Use the same compatibility checks and membership updates as a list drop."""
    keys = list(dict.fromkeys(k for k in signal_keys if k))
    if not keys:
        return
    ui = window.workspace_prototype
    sub = menu.addMenu(icons.icon("waveform", size=13), _text("添加到目标泳道", "Add to target lane"))
    sub.setToolTipsVisible(True)
    canvas = window.preview_workspace.canvas
    groups = canvas.axis_groups()
    members = {k for group in groups.values() for k in group}

    def add_action(title, decision, target_keys):
        action = sub.addAction(title)
        reason = ui.lane_incompatibility(keys, target_keys) if target_keys else ""
        if any(window.signal_drop_info(k)[1] for k in keys):
            reason = _text("来源不可用", "Source unavailable")
        if reason:
            action.setEnabled(False)
            action.setToolTip(reason)
        else:
            payload = DragPayload("library", keys)
            action.triggered.connect(lambda _checked=False: ui.apply_lane_drop(decision, payload))

    add_action(_text("新建独立泳道", "New independent lane"),
               DropDecision(True, "insert_lane", place_after=True), [])
    if not canvas.keys():
        return
    sub.addSeparator()
    for group, targets in groups.items():
        if not targets or set(keys) <= set(targets):
            continue
        add_action(_text(f"共轴组：{group} ({len(targets)})", f"Co-axis: {group} ({len(targets)})"),
                   DropDecision(True, "merge_group", target_group=group), targets)
    for key in canvas.keys():
        if key in members or key in keys:
            continue
        label = window.selected_panel.signal_label(key)
        add_action(_text(f"与「{label}」合并共轴", f"Share axis with {label}"),
                   DropDecision(True, "merge_signal", target_signal=key), [key])
