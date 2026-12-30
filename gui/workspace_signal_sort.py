"""Stable display order and numeric snapshots for the current signal table."""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QWidget,
)

try:
    import i18n
    import theme_tokens
except ImportError:
    from gui import i18n, theme_tokens


def _text(zh: str, en: str) -> str:
    return en if i18n.current_language() == "en" else zh

NUMERIC_SORT_COLUMNS = ("y", "a", "b", "dy")


def status_placeholder(
    *,
    visible: bool,
    pending: bool,
    loading: bool,
    missing_reason: str = "",
    calc_error: str = "",
    has_sample: bool = True,
    narrow: bool = False,
) -> tuple[str, str] | None:
    """Return ``(display_token, reason_description)`` for non-value signal states, or ``None`` for real values.

    Zero values (``0`` / ``0.00``) pass ``has_sample=True`` and return ``None`` so they always render as numbers.
    """
    if pending or loading:
        return None
    if calc_error:
        tok = _text("失败" if narrow else "计算失败", "Err" if narrow else "Eval err")
        return tok, _text(f"公式计算失败：{calc_error}", f"Formula error: {calc_error}")
    if missing_reason:
        tok = _text("缺失" if narrow else "不可用", "N/A")
        return tok, _text(f"来源不可用：{missing_reason}", f"Source unavailable: {missing_reason}")
    if not visible:
        tok = _text("隐藏" if narrow else "已隐藏", "Hide" if narrow else "Hidden")
        return tok, _text("曲线已隐藏（不卸载数据，勾选可恢复显示）", "Curve hidden (data cached; check to show)")
    if not has_sample:
        tok = "—" if narrow else _text("无样本", "No data")
        return tok, _text("当前时刻或视窗内无采样点", "No sample at current cursor/window")
    return None


@dataclass
class SortState:
    """Per-view current-signal table sort mode and frozen numeric snapshot."""

    column: str = "default"
    ascending: bool = True
    snapshot: dict[str, float | None] = field(default_factory=dict)

    @property
    def is_default(self) -> bool:
        return self.column == "default"

    @property
    def is_numeric(self) -> bool:
        return self.column in NUMERIC_SORT_COLUMNS

    def clone(self) -> "SortState":
        return SortState(
            column=self.column,
            ascending=self.ascending,
            snapshot=dict(self.snapshot),
        )

    def label(self) -> str:
        if self.is_default:
            return _text("默认泳道顺序", "Default lane order")
        arrow = "↑" if self.ascending else "↓"
        dir_zh = "升序" if self.ascending else "降序"
        dir_en = "asc" if self.ascending else "desc"
        names = {
            "name": (_text("名称", "Name"), False),
            "unit": (_text("单位", "Unit"), False),
            "y": ("Y", True),
            "a": ("A", True),
            "b": ("B", True),
            "dy": ("ΔY", True),
        }
        col_txt, is_snap = names.get(self.column, (self.column.upper(), False))
        if is_snap:
            return _text(
                f"按 {col_txt} 快照{dir_zh} {arrow}（拖拽已锁定）",
                f"Sorted by {col_txt} snapshot {dir_en} {arrow} (drag locked)",
            )
        return _text(
            f"按{col_txt}{dir_zh} {arrow}（仅表格展示，拖拽已锁定）",
            f"Sorted by {col_txt} {dir_en} {arrow} (view only, drag locked)",
        )


def extract_snapshot_value(
    raw_nums: tuple[float | None, ...] | list[float | None] | None,
    *,
    column: str,
    visible: bool,
    unavailable: bool,
    compare_active: bool,
) -> float | None:
    """Extract finite numeric value for ``y`` / ``a`` / ``b`` / ``dy`` snapshot at sort click time."""
    if not visible or unavailable or not raw_nums:
        return None
    idx_map = {"y": 0, "a": 1, "b": 2, "dy": 3}
    idx = idx_map.get(column, -1)
    if idx < 0:
        return None
    if idx > 0 and not compare_active:
        return None
    if idx >= len(raw_nums):
        return None
    val = raw_nums[idx]
    if isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val)):
        return float(val)
    return None


def compute_display_hierarchy(
    order: list[str],
    group_of_key: dict[str, str],
    name_of_key: dict[str, str],
    unit_of_key: dict[str, str],
    sort_state: SortState,
) -> list[tuple[str, list[str]]]:
    """Compute ``[(group_name_or_empty, [member_keys...]), ...]`` preserving co-axis parent-child structure.

    Only groups with >= 2 members in ``order`` form co-axis group units; singletons flatten to standalone rows.
    ``order`` itself is never mutated.
    """
    grouped: dict[str, list[str]] = {}
    units: list[tuple[str, list[str]]] = []
    for key in order:
        group = group_of_key.get(key, "")
        if not group:
            units.append(("", [key]))
        else:
            if group not in grouped:
                grouped[group] = []
                units.append((group, grouped[group]))
            grouped[group].append(key)
    units = [(g if len(members) > 1 else "", members) for g, members in units]
    if sort_state.is_default:
        return units

    def value(key: str):
        if sort_state.is_numeric:
            number = sort_state.snapshot.get(key)
            return number if number is not None and math.isfinite(number) else None
        if sort_state.column == "unit":
            return unit_of_key.get(key, "").strip().casefold() or None
        return (name_of_key.get(key) or key).casefold()

    def ranked(items, rank):
        # Python sorting is stable in both directions. Missing values always go last.
        valid, missing = [], []
        for item in items:
            score = rank(item)
            if score is None:
                missing.append(item)
            else:
                valid.append((score, item))
        valid.sort(key=lambda pair: pair[0], reverse=not sort_state.ascending)
        return [item for _, item in valid] + missing

    def lane_rank(unit):
        group, members = unit
        if group and sort_state.column == "name":
            return group.casefold()
        # The first valid child represents the lane (min ascending, max descending).
        return value(members[0])

    return ranked([(g, ranked(ms, value) if g else ms) for g, ms in units], lane_rank)


class SortStatusBanner(QFrame):
    """Inline bar shown when non-default sort is active: indicates drag lock + 1-click restore / re-snapshot."""

    restore_requested = Signal()
    resnapshot_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("signalSortStatusBanner")
        self.setFixedHeight(24)
        self.setVisible(False)

        row = QHBoxLayout(self)
        row.setContentsMargins(8, 0, 6, 0)
        row.setSpacing(4)

        self.lbl_state = QLabel(self)
        self.lbl_state.setObjectName("signalSortStatusText")
        self.lbl_state.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.lbl_state, 1)

        self.btn_refresh = QToolButton(self)
        self.btn_refresh.setObjectName("signalSortActionBtn")
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.setFixedHeight(20)
        self.btn_refresh.clicked.connect(self.resnapshot_requested.emit)
        row.addWidget(self.btn_refresh, 0)

        self.btn_restore = QPushButton(self)
        self.btn_restore.setObjectName("signalSortActionBtn")
        self.btn_restore.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_restore.setFixedHeight(20)
        self.btn_restore.clicked.connect(self.restore_requested.emit)
        row.addWidget(self.btn_restore, 0)

        self.apply_theme()

    def sync_state(self, state: SortState) -> None:
        if state.is_default:
            self.setVisible(False)
            return
        tag = {"dy": "ΔY", "name": _text("名称", "Name"), "unit": _text("单位", "Unit")}.get(
            state.column, state.column.upper())
        suffix = _text(" 快照", " snapshot") if state.is_numeric else ""
        self.lbl_state.setText(f"{tag}{suffix} {'↑' if state.ascending else '↓'}")
        self.lbl_state.setToolTip(state.label())
        self.btn_refresh.setVisible(state.is_numeric)
        self.btn_refresh.setText(_text("刷新", "Refresh"))
        self.btn_refresh.setToolTip(_text("按当前游标读数重新拍取快照排序", "Take a fresh numeric snapshot and re-sort"))
        self.btn_restore.setText(_text("恢复默认", "Reset"))
        self.btn_restore.setToolTip(_text("恢复按实际泳道与组内顺序显示，并解除拖拽锁定", "Restore actual lane & intra-group order and unlock drag"))
        self.setVisible(True)

    def apply_theme(self) -> None:
        pal = theme_tokens.current()
        self.setStyleSheet(
            f"QFrame#signalSortStatusBanner {{ background:{pal.accent_soft_bg}; border-bottom:1px solid {pal.accent_soft_border}; }}"
            f"QLabel#signalSortStatusText {{ color:{pal.accent_soft_text}; font-size:11px; background:transparent; border:0; }}"
            f"QPushButton#signalSortActionBtn, QToolButton#signalSortActionBtn {{"
            f"  background:{pal.surface}; color:{pal.accent_soft_text}; border:1px solid {pal.accent_soft_border};"
            f"  border-radius:3px; min-width:0; min-height:0; padding:0 5px; font-size:11px; font-weight:600;"
            f"}}"
            f"QPushButton#signalSortActionBtn:hover, QToolButton#signalSortActionBtn:hover {{"
            f"  border-color:{pal.accent}; background:{pal.row_hover};"
            f"}}"
        )


def build_sort_menu(
    parent: QWidget,
    current: SortState,
    *,
    compare_active: bool,
    on_select: Callable[[str, bool | None], None],
) -> QMenu:
    """Build quick sort context/dropdown menu covering Name, Unit, Y, A, B, ΔY, and Restore Default."""
    menu = QMenu(parent)
    act_def = menu.addAction(_text("默认泳道顺序（允许拖拽重排）", "Default lane order (drag enabled)"))
    act_def.setCheckable(True)
    act_def.setChecked(current.is_default)
    act_def.triggered.connect(lambda _c=False: on_select("default", True))
    menu.addSeparator()

    entries = [
        ("name", _text("按信号名称排序", "Sort by signal name"), True),
        ("unit", _text("按单位排序", "Sort by unit"), True),
        ("y", _text("按当前 Y 快照排序", "Sort by Y snapshot"), False),
    ]
    if compare_active:
        entries.extend([
            ("a", _text("按游标 A 快照排序", "Sort by A snapshot"), False),
            ("b", _text("按游标 B 快照排序", "Sort by B snapshot"), False),
            ("dy", _text("按 ΔY 差值快照排序", "Sort by ΔY snapshot"), False),
        ])
    for col, title, default_asc in entries:
        act = menu.addAction(title)
        act.setCheckable(True)
        act.setChecked(current.column == col)
        next_asc = (not current.ascending) if current.column == col else default_asc
        act.triggered.connect(lambda _c=False, c=col, a=next_asc: on_select(c, a))
    return menu
