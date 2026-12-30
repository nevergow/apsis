"""Plot toolbar choices shared by the settings page and the overflow menu."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QPushButton, QToolButton, QGridLayout, QWidget

try:
    import i18n
except ImportError:
    from gui import i18n


# A missing preference restores the existing core buttons. "hide:" entries
# allow older projects with only optional tool names to retain their defaults.
TOOLS = (
    ("lanes", "泳道", "Lanes", True),
    ("unit_lanes", "同单位", "Same unit", True),
    ("multi_axis", "叠加", "Overlay", True),
    ("single_axis", "单轴", "Single axis", True),
    ("xy", "X-Y", "X-Y", True),
    ("fit", "适配全部", "Fit all", True),
    ("single", "单游标", "Single cursor", True),
    ("ab", "双游标", "A/B cursors", True),
    ("maximize", "最大化", "Maximize", True),
    ("undo_redo", "撤销 / 重做缩放", "Undo / redo zoom", False),
    ("ref_lines", "参考线快捷浮窗", "Reference lines", False),
    ("view_popover", "坐标轴与视图浮窗", "Axes and view", False),
    ("equal_lanes", "恢复等高泳道", "Equal lane heights", False),
    ("screenshot", "一键复制截图", "Copy screenshot", False),
    ("legend_popover", "图例独立浮窗", "Legend window", False),
)


def choices(plot):
    for key, zh, en, default in TOOLS:
        if key == "legend_popover" and hasattr(plot, "workspace_prototype"):
            continue
        yield ("hide:" + key if default else key), (en if i18n.is_english() else zh), default


def fit(plot, width):
    """Reserve overflow and grip first. Never shrink the text inside a tool."""
    bar = plot.floating_hud
    layout = bar.layout()
    opts = plot.hud_visible_tools()
    modes = [*plot._mode_buttons.items(), ("xy", plot._btn_xy_mode)]
    core = ((plot.btn_fit_all, "hide:fit"), (plot.btn_single_cursor, "hide:single"),
            (plot.btn_ab, "hide:ab"), (plot.btn_maximize, "hide:maximize"))
    extras = ((plot.btn_undo, "undo_redo"), (plot.btn_redo, "undo_redo"),
              (plot.btn_ref_lines, "ref_lines"), (plot.btn_equal_lanes, "equal_lanes"),
              (plot.btn_hud_legend_popout, "legend_popover"), (plot.btn_hud_copy_img, "screenshot"),
              (plot.btn_style, "view_popover"))
    signature = (width, frozenset(opts), hasattr(plot, "workspace_prototype"),
                 plot.has_data(), plot._x_mode, plot.canvas.has_custom_lane_heights(),
                 layout.count(), i18n.is_english(), plot.font().toString())
    if getattr(plot, "_hud_fit_key", None) == signature:
        return
    plot._hud_fit_key = signature
    gap = layout.spacing()
    used = layout.contentsMargins().left() + layout.contentsMargins().right()
    for i in range(layout.count()):
        widget = layout.itemAt(i).widget()
        if widget is plot.btn_hud_customize or (i == 0 and isinstance(widget, QToolButton)):
            used += widget.minimumWidth() + gap
    # Preserve the grip, menu and each tool's natural width. The mode
    # selector gets the remaining pixels one complete button at a time.
    used += sum(sep.minimumWidth() + gap for sep in
                (plot._hud_sep_nav, plot._hud_sep_meas, plot._hud_sep_ext))
    available = max(0, width - used)
    for widget, token in (*core, *extras):
        wanted = token not in opts if token.startswith("hide:") else token in opts
        if token == "equal_lanes":
            wanted = (wanted or plot.canvas.has_custom_lane_heights()) and plot.has_data() and plot._x_mode == "time"
        if token == "legend_popover" and hasattr(plot, "workspace_prototype"):
            wanted = False
        preferred = max(widget.sizeHint().width(), widget.minimumSizeHint().width(), widget.minimumWidth())
        cost = min(widget.maximumWidth(), preferred) + gap
        visible = wanted and cost <= available
        widget.setVisible(visible)
        if visible:
            available -= cost
    available -= 4 + gap
    for mode, button in modes:
        cost = max(button.sizeHint().width(), button.minimumSizeHint().width(), button.minimumWidth()) + 2
        visible = "hide:mode" not in opts and "hide:" + mode not in opts and cost <= available
        button.setVisible(visible)
        if visible:
            available -= cost
    show_modes = any(not button.isHidden() for _, button in modes)
    plot._mode_seg.setVisible(show_modes)
    plot._mode_seg.layout().invalidate()

    def any_shown(*widgets):
        return any(not w.isHidden() for w in widgets)

    plot._hud_sep_nav.setVisible(show_modes)
    plot._hud_sep_meas.setVisible(any_shown(plot.btn_fit_all, plot.btn_undo, plot.btn_redo))
    plot._hud_sep_ext.setVisible(any_shown(plot.btn_single_cursor, plot.btn_ab, plot.btn_ref_lines,
                                           plot.btn_equal_lanes))
    layout.invalidate()


class ToolbarPage(QWidget):
    def __init__(self, plot, changed, parent):
        super().__init__(parent)
        self.plot = plot
        layout = QGridLayout(self)
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 1)
        self.controls = {}
        for token, label, inverted in [("hide:bar", "Show toolbar" if i18n.is_english() else "显示浮动工具栏", True),
                                       *choices(plot)]:
            box = QCheckBox(label, self)
            box.setChecked((token in plot.hud_visible_tools()) != inverted)
            self.controls[token] = (box, inverted)
            box.toggled.connect(changed)
            n = len(self.controls) - 1
            if n:
                layout.addWidget(box, 1 + (n - 1) % 8, (n - 1) // 8)
            else:
                layout.addWidget(box, 0, 0, 1, 2)
        reset = QPushButton("Restore defaults" if i18n.is_english() else "恢复默认设置", self)
        reset.clicked.connect(self.reset)
        layout.addWidget(reset, 10, 0, Qt.AlignmentFlag.AlignLeft)
        layout.setRowStretch(11, 1)

    def reset(self):
        for box, default in self.controls.values():
            box.setChecked(default)

    def tools(self):
        preserved = self.plot.hud_visible_tools() - self.controls.keys() - {"hide:mode"}
        return preserved | {key for key, (box, default) in self.controls.items() if box.isChecked() != default}
