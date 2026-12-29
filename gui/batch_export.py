"""批量导出页的选择快照、来源校验和时间区间。"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

try:
    import i18n
except ImportError:
    from gui import i18n


def text(zh: str, en: str) -> str:
    return en if i18n.is_english() else zh


def source_identity(path: str) -> tuple:
    try:
        info = Path(path).stat()
        return (path, info.st_size, info.st_mtime_ns, info.st_ino)
    except (OSError, ValueError):
        return (path,)


def raw_keys(keys) -> set[str]:
    return {k for k in keys if not k.startswith(("ext/", "calc/"))}


def time_window(bounds, points, *, ready: bool, stale: bool, scale: float) -> tuple:
    """Return an interval representable by the millisecond editors, or a reason."""
    if not ready:
        return None, text("请先加载波形", "Load a waveform first")
    if stale:
        return None, text("来源已变化，请刷新波形", "Refresh the waveform after source changes")
    if None in points:
        return None, text("请放置 A 和 B 两个游标", "Place both cursors")
    if not all(math.isfinite(x) for x in (*bounds, *points)):
        return None, text("时间坐标无效", "Invalid time coordinate")
    start, end = sorted(points)
    if start < bounds[0] or end > bounds[1]:
        return None, text("超出波形范围", "Outside waveform bounds")
    lo, hi = (round((x - bounds[0]) / scale, 3) for x in (start, end))
    if hi <= lo or hi > 9999999:
        return None, text("区间重合或超出毫秒输入范围", "Empty or unrepresentable interval")
    return (lo, hi), ""


@dataclass(frozen=True)
class WaveSelection:
    keys: tuple[str, ...]
    hidden: int
    rejected: tuple[str, ...]
    formulas: tuple[str, ...]

    @property
    def summary(self):
        total = len(self.keys) + len(self.rejected) + len(self.formulas)
        return text(f"波形 {total} 项 · 隐藏 {self.hidden} 项",
                    f"Plot {total} · {self.hidden} hidden")


def wave_selection(order, visible, available, formulas) -> WaveSelection:
    keys, rejected, computed = [], [], []
    for key in dict.fromkeys(order):
        if key.startswith("ext/"):
            rejected.append(text(f"{key} · 外部信号仅支持波形导出", f"{key} · external, plot export only"))
        elif key.startswith("calc/"):
            if key in formulas:
                computed.append(key)
            else:
                rejected.append(text(f"{key} · 公式无效或依赖缺失", f"{key} · invalid formula or missing input"))
        elif key not in available:
            rejected.append(text(f"{key} · 信号来源已失效", f"{key} · source unavailable"))
        else:
            keys.append(key)
    return WaveSelection(tuple(keys), len(set(order) - visible), tuple(rejected), tuple(computed))


class BatchExportBar(QFrame):
    """Keep the source identities of an explicit selection across model rebuilds."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("convertQueueCard")
        self.setMinimumWidth(460)
        self.keys = set()
        self.explicit = False
        self.no_frames = []
        self.sources = {}
        self.logs = None
        self.problems = ()
        self.formula_payloads = {}
        self.wave = WaveSelection((), 0, (), ())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(6)
        row = QHBoxLayout()
        self.sources_btn = QPushButton(self)
        self.wave_label = QLabel(self)
        self.copy_btn = QPushButton(self)
        self.view_btn = QPushButton(self)
        self.ab_btn = QPushButton(self)
        self.all_btn = QPushButton(self)
        self.clear_btn = QPushButton(self)
        for button in (self.sources_btn, self.copy_btn, self.view_btn, self.ab_btn,
                       self.all_btn, self.clear_btn):
            button.setObjectName("paramsPill")
            button.setMinimumHeight(27)
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self.wave_label)
        row.addWidget(self.copy_btn)
        row.addWidget(self.view_btn)
        row.addWidget(self.ab_btn)
        row.addStretch()
        row.addWidget(self.all_btn)
        row.addWidget(self.clear_btn)
        layout.addLayout(row)
        summary = QHBoxLayout()
        summary.addWidget(self.sources_btn)
        self.queue_btn = QPushButton(self)
        self.queue_btn.setObjectName("paramsPill")
        self.queue_btn.setCheckable(True)
        self.queue_btn.setMinimumHeight(27)
        self.queue_btn.setAutoDefault(False)
        summary.addWidget(self.queue_btn)
        self.summary = QLabel(self)
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.summary.setWordWrap(True)
        self.summary.setMinimumWidth(120)
        summary.addWidget(self.summary, 1)
        layout.addLayout(summary)
        self.notice = QLabel(self)
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setWordWrap(True)
        self.notice.setMaximumHeight(60)
        self.notice.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.notice.setMinimumWidth(120)
        self.notice.setVisible(False)
        layout.addWidget(self.notice)
        self.apply_language()

    def apply_language(self):
        self.copy_btn.setText(text("使用当前波形信号", "Use plot signals"))
        self.view_btn.setText(text("使用当前视窗", "Use viewport"))
        self.ab_btn.setText(text("使用 A/B 区间", "Use A/B"))
        self.all_btn.setText(text("全部可导出信号", "Select all"))
        self.all_btn.setToolTip(text("选择所有通道的原始信号，包含搜索隐藏项", "All raw channels, including filtered signals"))
        self.clear_btn.setText(text("清空", "Clear"))
        self.sources_btn.setText(text("管理来源", "Sources"))
        self.queue_btn.setText(text("队列进度", "Queue"))
        self.wave_label.setText(self.wave.summary)

    def show_wave(self, wave):
        self.wave = wave
        self.wave_label.setText(wave.summary)
        self.copy_btn.setEnabled(bool(wave.keys or wave.formulas or wave.rejected))
        self.copy_btn.setToolTip("\n".join(wave.rejected) or wave.summary)

    def capture_logs(self, logs):
        self.logs = {path: source_identity(path) for path in logs} or None

    def capture(self, logs, bindings, keys, formulas=None):
        self.explicit = True
        self.capture_logs(logs if keys or formulas else ())
        self.sources = {ch: source_identity(path) for ch, path in bindings.items()}
        self.formula_payloads = dict(formulas or {})
        self.problems = ()
        self.keys = set(keys)

    def clear_snapshot(self):
        self.capture([], {}, set())
        self.explicit = False

    def include_formula(self, key, payload):
        self.formula_payloads[key] = payload

    def update_checked(self, checked, available, logs, bindings):
        """Retain missing references until an explicit clear or replacement."""
        self.explicit = True
        self.keys = set(checked) | (self.keys - available)
        if not self.keys and not self.formula_payloads:
            self.capture([], {}, set())
            return
        if self.logs is None:
            self.capture_logs(logs)
        for ch, path in bindings.items():
            if ch not in self.sources:
                self.sources[ch] = source_identity(path)
        self.problems = ()

    def validate(self, logs, bindings, available, keys, *, check_files=False):
        errors = []
        if not logs:
            errors.append(text("缺少日志", "No log"))
        elif self.logs is not None and set(logs) != self.logs.keys():
            errors.append(text("日志已变更，请重新选择导出信号", "Logs changed. Reselect signals"))
        if check_files:
            for path in logs:
                if not Path(path).is_file():
                    errors.append(text(f"缺少文件 {path}", f"Missing file {path}"))
                elif self.logs and self.logs.get(path) != source_identity(path):
                    errors.append(text(f"日志已变更 {path}", f"Log changed {path}"))
        if not keys:
            errors.append(text("未选信号", "No signals selected"))
        for key in sorted(keys - available):
            errors.append(text(f"{key} 来源已失效", f"{key} source unavailable"))
        for ch, path in bindings.items():
            identity = source_identity(path)
            if len(identity) == 1:
                errors.append(text(f"Ch{ch} 缺少 DBC · {path}", f"Ch{ch} missing DBC · {path}"))
            elif ch in self.sources and self.sources[ch] != identity:
                errors.append(text(f"Ch{ch} DBC 已变更，请重新选择", f"Ch{ch} DBC changed. Reselect signals"))
        return errors

    def interval_actions(self, intervals):
        for button, (interval, reason) in zip((self.view_btn, self.ab_btn), intervals):
            button.setEnabled(interval is not None)
            button.setToolTip(reason or f"{interval[0]:g} – {interval[1]:g} s")

    def show_summary(self, logs, bindings, keys, available, details, errors):
        self.summary.setToolTip("\n".join([*logs, *(f"Ch{ch} · {path}" for ch, path in bindings.items())]))
        name = Path(logs[0]).name if logs else text("无日志", "No log")
        if len(logs) > 1:
            name += f" +{len(logs) - 1}"
        sources = " · ".join(dict.fromkeys(Path(v).name for v in bindings.values()))
        selected = (text("全部信号", "All signals") if keys and keys == available
                    else text("已选", "Selected") if keys else text("未选信号", "No signals"))
        self.summary.setText("  ·  ".join(filter(None, [name, sources, f"{selected} {len(keys)}", details])))
        messages = [*errors, *self.problems]
        if messages == [text("未选信号", "No signals selected")]:
            messages.clear()
        if self.no_frames:
            count = len(self.no_frames)
            messages.append(text(f"{count} 项未扫描到帧，可能无输出", f"{count} signals without frames may have no output"))
        self.notice.setVisible(bool(messages))
        prefix = f"⚠ ({len(messages)}) " if len(messages) > 2 else "⚠ "
        self.notice.setText(prefix + "  ·  ".join(messages[:2]) if messages else "")
        self.notice.setToolTip("\n".join([*messages, *self.no_frames]))
