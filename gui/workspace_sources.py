"""Data-source summary, upward collapse, ratio memory, and unified signal library facets (Phase 2)."""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

try:
    import external_data_panel
    import external_signal_tree
    import i18n
    import icons
    import theme_tokens
    from blf_widgets import MDF_VIRTUAL_CHANNEL, STATUS_FAILED, STATUS_PENDING, _is_log_file
except ImportError:
    from gui import external_data_panel, external_signal_tree, i18n, icons, theme_tokens
    from gui.blf_widgets import MDF_VIRTUAL_CHANNEL, STATUS_FAILED, STATUS_PENDING, _is_log_file


def _text(zh: str, en: str) -> str:
    return en if i18n.current_language() == "en" else zh


@dataclass
class SourceDiagnostics:
    """Aggregated data-source counts and concrete anomaly descriptions."""

    logs: int = 0
    dbcs: int = 0
    externals: int = 0
    computed: int = 0
    issues: list[str] = field(default_factory=list)
    unbound_channels: list[int] = field(default_factory=list)
    has_error: bool = False

    @property
    def has_issues(self) -> bool:
        return bool(self.issues)

    def compact_counts(self) -> str:
        if not (self.logs or self.dbcs or self.externals or self.computed):
            return _text("未添加数据源", "No data sources")
        parts = [
            _text(f"{self.logs} 日志", f"{self.logs} log{'s' if self.logs != 1 else ''}"),
            _text(f"{self.dbcs} DBC", f"{self.dbcs} DBC"),
        ]
        if self.externals:
            parts.append(_text(f"{self.externals} 外部", f"{self.externals} ext"))
        if self.computed:
            parts.append(_text(f"{self.computed} 公式", f"{self.computed} calc"))
        return " · ".join(parts)

    def summary_line(self, *, max_issues: int = 1) -> str:
        base = self.compact_counts()
        if not self.issues:
            return base
        head = " · ".join(self.issues[:max_issues])
        rest = len(self.issues) - max_issues
        if rest > 0:
            head += _text(f" 等 {len(self.issues)} 项", f" (+{rest})")
        return f"{base}  ·  {head}" if (self.logs or self.dbcs or self.externals) else head

    def tooltip(self) -> str:
        lines = [
            _text(
                f"数据源：{self.logs} 份日志 · {self.dbcs} 个 DBC · {self.externals} 个外部数据 · {self.computed} 个计算变量",
                f"Data sources: {self.logs} logs · {self.dbcs} DBC · {self.externals} external · {self.computed} computed",
            )
        ]
        if self.issues:
            lines.append(_text("待处理状态：", "Attention needed:"))
            for issue in self.issues:
                lines.append(f"  • {issue}")
        lines.append(_text("点击打开「数据源与信号管理」 (Ctrl+Shift+D)", "Click to open Data Sources & Signals (Ctrl+Shift+D)"))
        return "\n".join(lines)


def diagnose_sources(window) -> SourceDiagnostics:
    """Inspect all log, DBC, external, and computed signal sources without touching files."""
    entries = list(getattr(window, "entries", None) or [])
    dbc_map = dict(getattr(window, "dbc_by_channel", None) or {})
    ext_mgr = getattr(window, "external_sources", None)
    ext_records = ext_mgr.list_sources() if ext_mgr is not None else []
    ws = getattr(window, "preview_workspace", None)
    comp_specs = list(ws.computed_specs()) if (ws is not None and hasattr(ws, "computed_specs")) else []

    diag = SourceDiagnostics(
        logs=len(entries),
        dbcs=len(dbc_map),
        externals=len(ext_records),
        computed=len(comp_specs),
    )

    loaded = {str(e.path) for e in entries}
    missing_logs = set(getattr(window, "missing_log_paths", ())) - loaded
    if missing_logs:
        diag.has_error = True
        diag.issues.append(_text(f"{len(missing_logs)} 份日志缺失", f"{len(missing_logs)} missing log(s)"))
    failure = getattr(window, "dbc_parse_failure", "")
    if failure and dbc_map:
        diag.has_error = True
        diag.issues.append(_text(f"DBC 解析失败 · {failure}", f"DBC error · {failure}"))

    # 1) Log scan errors & pending parse state
    failed_logs = [e for e in entries if getattr(e, "status", "") == STATUS_FAILED]
    if failed_logs:
        diag.has_error = True
        diag.issues.append(
            _text(f"{len(failed_logs)} 份日志解析失败", f"{len(failed_logs)} log parse error(s)")
        )
    has_blf = any(
        getattr(e, "input_format", "") == "blf" if getattr(e, "input_format", "")
        else str(getattr(e, "path", "")).lower().endswith(".blf") for e in entries
    )
    pending_logs = [e for e in entries if getattr(e, "status", "") == STATUS_PENDING]

    # 2) Multi-channel unbound / missing / failed DBC detection
    missing_chs = sorted(int(c) for c in (getattr(window, "missing_dbc_channels", None) or set()))
    for ch in missing_chs:
        diag.has_error = True
        diag.issues.append(_text(f"Ch{ch} DBC 文件缺失", f"Ch{ch} DBC missing"))

    channels = dict(getattr(window, "channel_summary", None) or {})
    observed_can_chs: set[int] = set()
    for raw_k, info in channels.items():
        try:
            ch_i = int(raw_k)
        except (TypeError, ValueError):
            continue
        if ch_i <= 0 or ch_i == MDF_VIRTUAL_CHANNEL:
            continue
        if isinstance(info, dict):
            if info.get("dbc_error"):
                diag.has_error = True
                err_tag = _text(f"Ch{ch_i} DBC 解析失败", f"Ch{ch_i} DBC error")
                if err_tag not in diag.issues:
                    diag.issues.append(err_tag)
            msgs = info.get("messages") or []
            has_frames = any(int(m.get("frame_count", 0) or 0) > 0 for m in msgs if isinstance(m, dict))
            if has_frames:
                observed_can_chs.add(ch_i)

    unbound = sorted(ch for ch in observed_can_chs if ch not in dbc_map)
    diag.unbound_channels = unbound
    if unbound:
        if len(unbound) <= 3:
            chs_txt = "、".join(f"Ch{c}" for c in unbound) if i18n.current_language() != "en" else ", ".join(f"Ch{c}" for c in unbound)
            diag.issues.append(_text(f"{chs_txt} 未绑定 DBC", f"{chs_txt} unbound DBC"))
        else:
            diag.issues.append(_text(f"{len(unbound)} 个通道未绑 DBC", f"{len(unbound)} channels need DBC"))
    elif has_blf and not dbc_map:
        diag.issues.append(_text("待绑定 DBC", "Bind DBC"))

    if pending_logs and (not has_blf or dbc_map) and not failed_logs:
        diag.issues.append(_text("待按 F5 解析", "Press F5 to parse"))

    # 3) External bench sources
    for rec in ext_records:
        st = str(getattr(rec, "status", "ready") or "ready")
        title = rec.title() if hasattr(rec, "title") else Path(str(getattr(rec, "path", ""))).name
        if st == "missing":
            diag.has_error = True
            diag.issues.append(_text(f"外部文件缺失：{title}", f"Missing table: {title}"))
        elif st == "error":
            diag.has_error = True
            diag.issues.append(_text(f"外部源错误：{title}", f"Table error: {title}"))
        elif st == "pending" or external_signal_tree.zero_columns_hint(rec):
            diag.issues.append(_text(f"外部源待配置：{title}", f"Configure table: {title}"))

    # 4) Computed signal errors
    if ws is not None and hasattr(ws, "computed_error"):
        bad_calc = [s.key for s in comp_specs if ws.computed_error(s.key)]
        if bad_calc:
            diag.has_error = True
            diag.issues.append(_text(f"{len(bad_calc)} 个公式计算失败", f"{len(bad_calc)} formula error(s)"))

    return diag


def describe_drop_urls(urls) -> tuple[list[str], str]:
    """Inspect dragged URLs and return ``(local_paths, human_target_hint)``."""
    paths: list[str] = []
    kinds: list[str] = []
    for url in urls or ():
        local = url.toLocalFile()
        if not local:
            continue
        low = local.lower()
        if low.endswith(".fbc"):
            paths.append(local)
            if "fbc" not in kinds:
                kinds.append("fbc")
        elif low.endswith(".dbc"):
            paths.append(local)
            if "dbc" not in kinds:
                kinds.append("dbc")
        elif external_data_panel.is_external_data_path(local):
            paths.append(local)
            if "ext" not in kinds:
                kinds.append("ext")
        elif _is_log_file(local) or os.path.isdir(local):
            paths.append(local)
            if "log" not in kinds:
                kinds.append("log")
        elif low.endswith(".json"):
            paths.append(local)
            if "json" not in kinds:
                kinds.append("json")
    if not paths:
        return [], ""
    label_map = {
        "fbc": _text("打开 .fbc 工程会话", "Open .fbc project"),
        "log": _text("添加日志到数据源", "Add log files"),
        "dbc": _text("绑定 DBC 数据库", "Bind DBC database"),
        "ext": _text("导入外部数据表（预览与列映射）", "Import external table"),
        "json": _text("加载配置预设", "Load preset JSON"),
    }
    desc = " / ".join(label_map[k] for k in kinds if k in label_map)
    return paths, _text(f"释放以{desc}", f"Drop to {desc}")


class LeftSourceSummaryBar(QFrame):
    """Compact clickable data-source summary & anomaly strip on the left signal workbench."""

    clicked = Signal()
    menu_requested = Signal(QPoint)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("leftSourceSummaryBar")
        self.setFixedHeight(26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda p: self.menu_requested.emit(self.mapToGlobal(p)))
        self._has_issues = False
        self._has_error = False
        self._drop_hint = ""
        self._normal_text = ""

        row = QHBoxLayout(self)
        row.setContentsMargins(8, 0, 4, 0)
        row.setSpacing(4)

        self.lbl_tag = QLabel(self)
        self.lbl_tag.setObjectName("leftSourceTag")
        row.addWidget(self.lbl_tag, 0)

        self.lbl_status = QLabel(self)
        self.lbl_status.setObjectName("leftSourceStatus")
        self.lbl_status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.lbl_status, 1)

        self.btn_more = QToolButton(self)
        self.btn_more.setObjectName("leftSourceMoreBtn")
        self.btn_more.setFixedSize(20, 20)
        self.btn_more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_more.clicked.connect(
            lambda: self.menu_requested.emit(self.btn_more.mapToGlobal(QPoint(0, self.btn_more.height())))
        )
        row.addWidget(self.btn_more, 0)

        self.lbl_chev = QLabel("▾", self)
        self.lbl_chev.setObjectName("leftSourceChev")
        row.addWidget(self.lbl_chev, 0)

        self.retranslate()
        self.apply_theme()

    def retranslate(self) -> None:
        self.lbl_tag.setText(_text("数据源", "Sources"))
        self.btn_more.setToolTip(_text("数据源快捷操作", "Data source actions"))

    def set_diagnostics(self, diag: SourceDiagnostics, *, manager_open: bool = False) -> None:
        self._has_issues = diag.has_issues
        self._has_error = diag.has_error
        prefix = "⚠ " if diag.has_issues else ""
        self._normal_text = prefix + (diag.issues[0] if diag.has_issues else diag.compact_counts())
        self.lbl_chev.setText("▴" if manager_open else "▾")
        if not self._drop_hint:
            self.lbl_status.setText(self._normal_text)
        self.setToolTip(diag.tooltip())
        self.apply_theme()

    def set_drop_hint(self, hint: str) -> None:
        if self._drop_hint == hint:
            return
        self._drop_hint = str(hint or "")
        self.lbl_status.setText(self._drop_hint if self._drop_hint else self._normal_text)
        self.apply_theme()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def apply_theme(self) -> None:
        pal = theme_tokens.current()
        if self._drop_hint:
            bg = pal.accent_soft_bg
            fg = pal.accent_soft_text
            border = pal.accent
        elif self._has_error:
            bg = pal.surface_header
            fg = pal.error
            border = pal.border
        elif self._has_issues:
            bg = pal.surface_header
            fg = pal.warning
            border = pal.border
        else:
            bg = pal.surface_header
            fg = pal.text_secondary
            border = pal.border
        self.btn_more.setIcon(icons.icon("more-v", size=12, color=pal.text_muted))
        self.setStyleSheet(
            f"QFrame#leftSourceSummaryBar {{ background:{bg}; border-bottom:1px solid {border}; }}"
            f"QLabel#leftSourceTag {{ color:{pal.text_primary}; font-size:11.5px; font-weight:600; background:transparent; border:0; }}"
            f"QLabel#leftSourceStatus {{ color:{fg}; font-size:11.5px; background:transparent; border:0; }}"
            f"QToolButton#leftSourceMoreBtn {{ background:transparent; border:0; border-radius:3px; padding:0; }}"
            f"QToolButton#leftSourceMoreBtn:hover {{ background:{pal.hover}; }}"
            f"QLabel#leftSourceChev {{ color:{pal.text_muted}; font-size:11px; background:transparent; border:0; }}"
        )


class ManagerSourcesHost(QFrame):
    """Left column inside ``sourceManager``: headerless upward-collapsing host for BLF & Other Data."""

    def __init__(self, window, splitter: QSplitter, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.window = window
        self.section_splitter = splitter
        self.setObjectName("managerSourcesHost")
        self.setMinimumWidth(220)
        self._saved_width = 360
        self._saved_heights: dict[str, int] = {"blf": 240, "other": 210}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.section_splitter, 1)

        self.bottom_fill = QWidget(self)
        self.bottom_fill.setObjectName("managerSourcesBottomFill")
        self.bottom_fill.setVisible(False)
        lay.addWidget(self.bottom_fill, 0)
        self._body_lay = lay

        self.section_splitter.splitterMoved.connect(self._record_live_heights)

    def saved_width(self) -> int:
        return max(220, int(self._saved_width))

    def set_saved_width(self, width: int) -> None:
        if width >= 220:
            self._saved_width = int(width)

    def saved_section_heights(self) -> dict[str, int]:
        return dict(self._saved_heights)

    def set_saved_section_heights(self, heights: dict[str, Any] | None) -> None:
        if not isinstance(heights, dict):
            return
        for k in ("blf", "other"):
            v = heights.get(k)
            if type(v) is int and 80 <= v < 100000:
                self._saved_heights[k] = int(v)

    def _record_live_heights(self, *_args) -> None:
        w = self.window
        sizes = list(self.section_splitter.sizes())
        order = ("blf", "other")
        if len(sizes) >= 2 and not any(w.is_sidebar_section_collapsed(k) for k in order):
            for idx, name in enumerate(order):
                if not w.is_sidebar_section_collapsed(name) and sizes[idx] >= 80:
                    self._saved_heights[name] = int(sizes[idx])

    def reflow_sections(self) -> None:
        """Enforce strict upward collapse for ``blf`` and ``other`` source groups with bottom blank fill."""
        w = self.window
        header_h = 34
        order = ("blf", "other")
        panels = (w.blf_panel, w.external_side_panel)
        collapsed_flags = [w.is_sidebar_section_collapsed(name) for name in order]

        expanded = [i for i, is_col in enumerate(collapsed_flags) if not is_col]
        if not expanded:
            packed_h = header_h * len(order) + self.section_splitter.handleWidth() * (len(order) - 1)
            self.section_splitter.setMinimumHeight(packed_h)
            self.section_splitter.setMaximumHeight(packed_h)
            self.section_splitter.setSizes([header_h, header_h])
            self.bottom_fill.setVisible(True)
            self._body_lay.setStretchFactor(self.section_splitter, 0)
            self._body_lay.setStretchFactor(self.bottom_fill, 1)
            return

        self.bottom_fill.setVisible(False)
        self._body_lay.setStretchFactor(self.section_splitter, 1)
        self._body_lay.setStretchFactor(self.bottom_fill, 0)
        self.section_splitter.setMinimumHeight(header_h * len(order))
        self.section_splitter.setMaximumHeight(16777215)

        total_h = max(1, self.height() - self.section_splitter.handleWidth())
        new_sizes = [header_h if is_col else 0 for is_col in collapsed_flags]
        avail = max(len(expanded) * 92, total_h - sum(new_sizes))
        saved = [
            max(panels[i].minimumHeight(), self._saved_heights[order[i]])
            for i in expanded
        ]
        saved_sum = max(1, sum(saved))
        for i, sh in zip(expanded, saved):
            min_h = panels[i].minimumHeight()
            new_sizes[i] = max(min_h, int(round(avail * sh / saved_sum)))
        self.section_splitter.setSizes(new_sizes)


def clamp_rect_to_screens(x: int, y: int, w: int, h: int) -> QRect:
    """Ensure restored floating/manager window geometry is reachable on an active screen."""
    app = QApplication.instance()
    screens = QGuiApplication.screens() if app is not None else []
    w = max(700, int(w))
    h = max(410, int(h))
    if not screens:
        return QRect(int(x), int(y), w, h)
    probe = QPoint(int(x) + min(80, w // 2), int(y) + 18)
    target = None
    for scr in screens:
        if scr.availableGeometry().contains(probe):
            target = scr.availableGeometry()
            break
    if target is None:
        primary = QGuiApplication.primaryScreen()
        target = (primary or screens[0]).availableGeometry()
    w = min(w, max(700, target.width()))
    h = min(h, max(410, target.height()))
    cx = max(target.left(), min(int(x), target.right() - w + 1))
    cy = max(target.top(), min(int(y), target.bottom() - h + 1))
    return QRect(cx, cy, w, h)
