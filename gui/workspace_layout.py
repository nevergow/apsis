"""Workspace layout persistence, multi-screen clamping, full-canvas roundtrip, and safe fallback (Phase 3)."""
from __future__ import annotations

from dataclasses import dataclass
import logging
import math
from typing import Any, Iterable, Sequence

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QWidget

try:
    import theme_tokens
except ImportError:
    from gui import theme_tokens


LOG = logging.getLogger(__name__)

LAYOUT_SCHEMA_VERSION = 1
DEFAULT_SIDEBAR_WIDTH = 316
DEFAULT_MAIN_SIZE = (1366, 840)
DEFAULT_MANAGER_SIZE = (960, 620)
DEFAULT_MANAGER_SPLIT = (360, 600)
DEFAULT_SOURCE_SECTIONS = {"blf": 240, "other": 210}
DEFAULT_READOUT_DOCK_H = 126
MIN_READOUT_DOCK_H = 84
MAX_READOUT_DOCK_H = 480
MIN_CANVAS_HEIGHT = 180

# Layout-only keys in ui_prefs.v1. Non-layout keys (theme, language, recent_fbc_paths,
# directories, export_defaults, reduce_motion, etc.) are intentionally excluded so
# resetting or falling back layout never discards user preferences or project data.
LAYOUT_PREF_KEYS: tuple[str, ...] = (
    "workspace_layout_version",
    "main_window",
    "main_splitter",
    "preview_splitter",
    "preview_sidebar_splitter",
    "preview_sidebar_collapsed",
    "workspace_sidebar_open",
    "sidebar_pinned",
    "right_sidebar_pinned",
    "workspace_menu_bar_visible",
    "workspace_view_bar_visible",
    "workspace_manager_geom",
    "workspace_manager_split",
    "workspace_sources_collapsed",
    "workspace_sources_manual",
    "workspace_sources_pinned",
    "workspace_source_sections_sizes",
    "workspace_source_sections_collapsed",
    "workspace_float_geoms",
    "live_readout_dock_height",
    "live_readout_col_widths",
    "legend_val_col_width",
    "workspace_compare_width",
    "hud_optional_tools",
)


def _is_finite_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def safe_int(val: Any, *, low: int | None = None, high: int | None = None) -> int | None:
    """Convert *val* to a bounded int, rejecting bool, NaN, Inf, and non-numeric values."""
    if not _is_finite_number(val):
        return None
    try:
        iv = int(round(float(val)))
    except (OverflowError, TypeError, ValueError):
        return None
    if low is not None and iv < low:
        return None
    if high is not None and iv > high:
        return None
    return iv


def safe_rect_dict(
    raw: Any,
    *,
    min_w: int = 120,
    min_h: int = 80,
    require_xy: bool = False,
) -> dict[str, Any] | None:
    """Validate a serialized window rect dict ``{x, y, w, h, screen?}``."""
    if not isinstance(raw, dict):
        return None
    w = safe_int(raw.get("w"), low=min_w, high=16384)
    h = safe_int(raw.get("h"), low=min_h, high=16384)
    if w is None or h is None:
        return None
    out: dict[str, Any] = {"w": w, "h": h}
    has_x = "x" in raw and raw.get("x") is not None
    has_y = "y" in raw and raw.get("y") is not None
    if has_x or has_y or require_xy:
        x = safe_int(raw.get("x"), low=-1_000_000, high=1_000_000)
        y = safe_int(raw.get("y"), low=-1_000_000, high=1_000_000)
        if x is None or y is None:
            return None
        out["x"] = x
        out["y"] = y
    screen = raw.get("screen")
    if isinstance(screen, str) and screen.strip():
        out["screen"] = screen.strip()[:128]
    return out


def safe_int_list(raw: Any, *, length: int | None = None, low: int = 1, high: int = 32768) -> list[int] | None:
    if not isinstance(raw, list):
        return None
    if length is not None and len(raw) != length:
        return None
    result: list[int] = []
    for item in raw:
        iv = safe_int(item, low=low, high=high)
        if iv is None:
            return None
        result.append(iv)
    return result


def active_screen_geometries() -> list[tuple[str, QRect]]:
    """Return ``[(screen_name, availableGeometry), ...]`` for all currently connected screens."""
    app = QApplication.instance()
    if app is None:
        return []
    screens = QGuiApplication.screens()
    primary = QGuiApplication.primaryScreen()
    out: list[tuple[str, QRect]] = []
    if primary is not None:
        avail = primary.availableGeometry()
        if avail.width() > 0 and avail.height() > 0:
            out.append((primary.name(), QRect(avail)))
    for scr in screens:
        if scr is primary:
            continue
        avail = scr.availableGeometry()
        if avail.width() > 0 and avail.height() > 0:
            out.append((scr.name(), QRect(avail)))
    return out


def clamp_rect_to_screens(
    rect: QRect,
    screens: Sequence[tuple[str, QRect]] | None = None,
    *,
    min_w: int = 200,
    min_h: int = 120,
    screen_name: str = "",
    title_bar_h: int = 32,
) -> QRect:
    """Clamp *rect* onto an active screen so its title bar and redock/close controls stay reachable.

    Works both during startup restoration (dual-monitor saved rect -> single-monitor machine)
    and during live monitor unplug / DPI / resolution changes.
    """
    screen_list = list(screens) if screens is not None else active_screen_geometries()
    if not screen_list:
        return QRect(rect.x(), rect.y(), max(min_w, rect.width()), max(min_h, rect.height()))

    # Check whether the window's top grab bar (left + right action corner) is reachable on any screen.
    grab_h = max(16, min(title_bar_h, max(16, rect.height())))
    title_band = QRect(rect.x(), rect.y(), max(1, rect.width()), grab_h)

    target: QRect | None = None
    best_overlap = 0
    for _name, avail in screen_list:
        inter = title_band.intersected(avail)
        # Require at least 80px horizontal and 16px vertical title-bar visibility on the same screen.
        if inter.width() >= min(80, rect.width()) and inter.height() >= 16:
            area = inter.width() * inter.height()
            if area > best_overlap:
                best_overlap = area
                target = avail

    recenter = target is None
    if target is None and screen_name:
        for name, avail in screen_list:
            if name == screen_name:
                target = avail
                break
    if target is None:
        target = screen_list[0][1]

    eff_min_w = min(min_w, max(80, target.width()))
    eff_min_h = min(min_h, max(60, target.height()))
    w = max(eff_min_w, min(int(rect.width()), target.width()))
    h = max(eff_min_h, min(int(rect.height()), target.height()))

    if recenter:
        x = target.left() + max(0, (target.width() - w) // 2)
        y = target.top() + max(0, (target.height() - h) // 2)
    else:
        x = max(target.left(), min(int(rect.x()), target.right() - w + 1))
        y = max(target.top(), min(int(rect.y()), target.bottom() - h + 1))
    return QRect(x, y, w, h)


def sanitize_layout_prefs(raw: Any) -> tuple[dict[str, Any], bool]:
    """Validate layout preferences in ``ui_prefs.v1`` and strip corrupt / incompatible fields.

    Returns ``(sanitized_dict, fell_back)``. Never raises; non-layout keys are kept intact.
    """
    if not isinstance(raw, dict):
        return {}, raw not in (None, {})

    out = dict(raw)
    fell_back = False

    ver = out.get("workspace_layout_version")
    if ver is not None:
        iv = safe_int(ver, low=1, high=LAYOUT_SCHEMA_VERSION)
        if iv is None:
            fell_back = True
            for key in LAYOUT_PREF_KEYS:
                out.pop(key, None)
            for key in ("event_search", "annotations_dock"):
                if isinstance(out.get(key), dict):
                    cleaned = dict(out[key])
                    for lk in ("mode", "dock_height", "float", "stay_on_top"):
                        cleaned.pop(lk, None)
                    out[key] = cleaned
                elif key in out:
                    out.pop(key, None)
            return out, True

    if "main_window" in out:
        rect = safe_rect_dict(out["main_window"], min_w=640, min_h=480, require_xy=False)
        if rect is None:
            out.pop("main_window", None)
            fell_back = True
        else:
            out["main_window"] = rect

    for split_key, min_v in (("main_splitter", 120), ("preview_splitter", 180), ("workspace_manager_split", 40)):
        if split_key in out:
            sizes = safe_int_list(out[split_key], length=2, low=min_v, high=16384)
            if sizes is None:
                out.pop(split_key, None)
                fell_back = True
            else:
                out[split_key] = sizes

    if "preview_sidebar_splitter" in out:
        raw_ps = out["preview_sidebar_splitter"]
        sizes = safe_int_list(raw_ps, low=34, high=16384)
        if sizes is None or len(sizes) not in (2, 3):
            out.pop("preview_sidebar_splitter", None)
            fell_back = True
        else:
            out["preview_sidebar_splitter"] = sizes

    for bool_key in (
        "workspace_sidebar_open",
        "sidebar_pinned",
        "right_sidebar_pinned",
        "workspace_menu_bar_visible",
        "workspace_view_bar_visible",
        "workspace_sources_collapsed",
        "workspace_sources_manual",
        "workspace_sources_pinned",
    ):
        if bool_key in out and not isinstance(out[bool_key], bool):
            out.pop(bool_key, None)
            fell_back = True

    if "workspace_manager_geom" in out:
        mrect = safe_rect_dict(out["workspace_manager_geom"], min_w=500, min_h=340, require_xy=False)
        if mrect is None:
            out.pop("workspace_manager_geom", None)
            fell_back = True
        else:
            out["workspace_manager_geom"] = mrect

    if "workspace_float_geoms" in out:
        fg = out["workspace_float_geoms"]
        if not isinstance(fg, dict):
            out.pop("workspace_float_geoms", None)
            fell_back = True
        else:
            cleaned_fg: dict[str, dict[str, Any]] = {}
            for name, rraw in fg.items():
                rdict = safe_rect_dict(rraw, min_w=120, min_h=30, require_xy=True)
                if rdict is None:
                    fell_back = True
                else:
                    cleaned_fg[str(name)] = rdict
            out["workspace_float_geoms"] = cleaned_fg

    if "live_readout_dock_height" in out:
        dh = safe_int(out["live_readout_dock_height"], low=MIN_READOUT_DOCK_H, high=MAX_READOUT_DOCK_H)
        if dh is None:
            out.pop("live_readout_dock_height", None)
            fell_back = True
        else:
            out["live_readout_dock_height"] = dh

    if "legend_val_col_width" in out:
        vw = safe_int(out["legend_val_col_width"], low=40, high=1200)
        if vw is None:
            out.pop("legend_val_col_width", None)
            fell_back = True
        else:
            out["legend_val_col_width"] = vw

    if "workspace_compare_width" in out:
        cw = out["workspace_compare_width"]
        if cw is not None:
            cwi = safe_int(cw, low=152, high=640)
            if cwi is None:
                out.pop("workspace_compare_width", None)
                fell_back = True
            else:
                out["workspace_compare_width"] = cwi

    if "live_readout_col_widths" in out:
        cws = safe_int_list(out["live_readout_col_widths"], low=20, high=1200)
        if cws is None:
            out.pop("live_readout_col_widths", None)
            fell_back = True
        else:
            out["live_readout_col_widths"] = cws

    for dock_key in ("event_search", "annotations_dock"):
        if dock_key in out and not isinstance(out[dock_key], dict):
            out.pop(dock_key, None)
            fell_back = True
        elif isinstance(out.get(dock_key), dict):
            dobj = dict(out[dock_key])
            if "dock_height" in dobj and safe_int(dobj["dock_height"], low=80, high=2400) is None:
                dobj.pop("dock_height", None)
                fell_back = True
            if "float" in dobj and safe_rect_dict(dobj["float"], min_w=200, min_h=120, require_xy=True) is None:
                dobj.pop("float", None)
                fell_back = True
            out[dock_key] = dobj

    return out, fell_back


def clamp_bottom_dock_heights(
    host_height: int,
    dock_heights: Sequence[int],
    *,
    min_canvas_h: int = MIN_CANVAS_HEIGHT,
    min_each: int = 84,
) -> list[int]:
    """Scale visible bottom dock heights proportionally if they would crush the waveform canvas."""
    heights = [max(0, int(h)) for h in dock_heights]
    active = [i for i, h in enumerate(heights) if h > 0]
    if not active or host_height <= 0:
        return heights
    budget = max(len(active) * min_each, int(host_height) - int(min_canvas_h))
    total = sum(heights[i] for i in active)
    if total <= budget:
        return heights
    result = list(heights)
    scale = budget / max(1, total)
    for i in active:
        result[i] = max(min_each, int(round(heights[i] * scale)))
    return result


@dataclass
class CleanLayoutSnapshot:
    """Exact UI layout captured right before entering full-canvas (focus) mode."""

    sidebar_open: bool = True
    events_mode: str = "hidden"
    annotations_mode: str = "hidden"
    readout_expanded: bool = False
    readout_compact: bool = False
    readout_floating: bool = False
    hud_floating: bool = False
    hud_float_pos: QPoint | None = None
    manager_open: bool = False


class WorkspaceLayoutController(QObject):
    """Coordinates layout persistence, multi-screen clamping, full-canvas roundtrip, and reset."""

    layout_reset = Signal()

    def __init__(self, ui) -> None:
        super().__init__(ui)
        self.ui = ui
        self.window = ui.window
        self.plot = ui.plot
        self._clean_snapshot: CleanLayoutSnapshot | None = None
        self._watched_screens: set[int] = set()
        self._layout_fell_back: bool = False
        self._float_geoms: dict[str, dict[str, Any]] = {}
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(350)
        self._save_timer.timeout.connect(self.save_prefs)
        self._install_screen_watchers()
        self._bind_float_windows()

    @property
    def fell_back_from_corrupt_prefs(self) -> bool:
        return self._layout_fell_back

    # ------------------------------------------------- Screen Watchers --
    def _on_screens_changed(self, *_args) -> None:
        self.ensure_all_windows_on_screen()

    def _install_screen_watchers(self) -> None:
        app = QApplication.instance()
        if not isinstance(app, QGuiApplication):
            return
        app.screenRemoved.connect(self._on_screens_changed)
        app.primaryScreenChanged.connect(self._on_screens_changed)
        app.screenAdded.connect(self._watch_single_screen)
        for scr in QGuiApplication.screens():
            self._watch_single_screen(scr)

    def _watch_single_screen(self, screen) -> None:
        if screen is None:
            return
        sid = id(screen)
        if sid in self._watched_screens:
            return
        self._watched_screens.add(sid)
        try:
            screen.availableGeometryChanged.connect(self._on_screens_changed)
        except (RuntimeError, TypeError):
            pass

    def shutdown(self) -> None:
        self._save_timer.stop()
        app = QApplication.instance()
        if isinstance(app, QGuiApplication):
            for sig, slot in (
                (app.screenRemoved, self._on_screens_changed),
                (app.primaryScreenChanged, self._on_screens_changed),
                (app.screenAdded, self._watch_single_screen),
            ):
                try:
                    sig.disconnect(slot)
                except (RuntimeError, TypeError):
                    pass
            for scr in QGuiApplication.screens():
                try:
                    scr.availableGeometryChanged.disconnect(self._on_screens_changed)
                except (RuntimeError, TypeError):
                    pass
        self._watched_screens.clear()

    def _bind_float_windows(self) -> None:
        for key, win in self._managed_popovers().items():
            if hasattr(win, "geometry_changed"):
                win.geometry_changed.connect(lambda k=key, w=win: self._on_float_moved(k, w))
            win.installEventFilter(self)
        self.plot.floating_hud.installEventFilter(self)

    def _managed_popovers(self) -> dict[str, Any]:
        return {
            "legend": self.plot.legend_popover,
            "readout": self.plot.readout_popover,
            "view": self.plot.view_popover,
        }

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        et = event.type()
        if et in (QEvent.Type.Move, QEvent.Type.Resize):
            if obj is self.plot.floating_hud and obj.isWindow():
                self._record_float_rect("hud", obj)
                self._save_timer.start()
        return super().eventFilter(obj, event)

    def _on_float_moved(self, key: str, win: QWidget) -> None:
        if win.isVisible():
            self._record_float_rect(key, win)
            self._save_timer.start()

    def _record_float_rect(self, key: str, win: QWidget) -> None:
        geo = win.geometry()
        scr = win.screen()
        self._float_geoms[key] = {
            "x": int(geo.x()),
            "y": int(geo.y()),
            "w": int(geo.width()),
            "h": int(geo.height()),
            "screen": scr.name() if scr is not None else "",
        }

    def apply_saved_float_geometry(
        self,
        key: str,
        win: QWidget,
        *,
        screens: Sequence[tuple[str, QRect]] | None = None,
    ) -> bool:
        """Apply persisted geometry to *win* (clamped onto available screens)."""
        raw = self._float_geoms.get(key)
        if not isinstance(raw, dict):
            return False
        min_w = int(getattr(win, "MIN_WIDTH", win.minimumWidth()) or 220)
        min_h = int(getattr(win, "MIN_HEIGHT", win.minimumHeight()) or 140)
        rect = QRect(int(raw["x"]), int(raw["y"]), int(raw["w"]), int(raw["h"]))
        clamped = clamp_rect_to_screens(
            rect,
            screens,
            min_w=min_w,
            min_h=min_h,
            screen_name=str(raw.get("screen") or ""),
        )
        if hasattr(win, "apply_saved_geometry"):
            win.apply_saved_geometry(clamped)
        else:
            win.setGeometry(clamped)
        return True

    def ensure_all_windows_on_screen(
        self,
        screens: Sequence[tuple[str, QRect]] | None = None,
    ) -> int:
        """Clamp every visible floating / manager / main window onto active screens.

        Returns the number of windows whose geometry was adjusted.
        """
        adjusted = 0
        candidates: list[tuple[QWidget, int, int, str]] = [
            (self.window, 640, 480, ""),
            (self.ui.manager, 700, 410, ""),
        ]
        for key, pop in self._managed_popovers().items():
            raw = self._float_geoms.get(key) or {}
            candidates.append((
                pop,
                int(getattr(pop, "MIN_WIDTH", 260)),
                int(getattr(pop, "MIN_HEIGHT", 160)),
                str(raw.get("screen") or ""),
            ))
        es = getattr(self.window, "event_search", None)
        if es is not None and es.window() is not None:
            es_win = es.window()
            candidates.append((es_win, es_win.MIN_WIDTH, es_win.MIN_HEIGHT, ""))
        ann_dock = getattr(self.window, "annotations_dock", None)
        if ann_dock is not None and ann_dock.window() is not None:
            ann_win = ann_dock.window()
            candidates.append((ann_win, ann_win.MIN_WIDTH, ann_win.MIN_HEIGHT, ""))
        if self.plot.floating_hud.isWindow():
            candidates.append((self.plot.floating_hud, 200, 34, ""))

        for win, min_w, min_h, screen_name in candidates:
            if win is None or not win.isVisible():
                continue
            # Qt and the window manager relocate these windows on screen removal.
            # Even a one-pixel DPI rounding correction via setGeometry unmaximizes them.
            if win.isMaximized() or win.isFullScreen() or win.isMinimized():
                continue
            cur = win.geometry()
            clamped = clamp_rect_to_screens(
                cur, screens, min_w=min_w, min_h=min_h, screen_name=screen_name
            )
            if clamped != cur:
                win.setGeometry(clamped)
                adjusted += 1
        return adjusted

    # ------------------------------------------------- Full-Canvas Mode --
    def enter_clean_mode(self) -> None:
        """Capture current layout and hide chrome, left workbench, and docked bottom tools."""
        w = self.window
        plot = self.plot
        events = getattr(w, "event_search", None)
        ann_dock = getattr(w, "annotations_dock", None)

        hud_floating = bool(plot.floating_hud.isWindow())
        hud_pos = plot.floating_hud.pos() if hud_floating else None
        self._clean_snapshot = CleanLayoutSnapshot(
            sidebar_open=bool(w._preview_sidebar_open),  # noqa: SLF001
            events_mode=events.mode() if events is not None else "hidden",
            annotations_mode=ann_dock.mode() if ann_dock is not None else "hidden",
            readout_expanded=bool(plot.live_readouts.is_expanded()),
            readout_floating=bool(plot.live_readouts.is_floating()),
            readout_compact=plot.live_readouts.isVisible() and plot.live_readouts.is_collapsed(),
            hud_floating=hud_floating,
            hud_float_pos=hud_pos,
            manager_open=bool(self.ui.manager.isVisible()),
        )

        self.ui.manager.hide()
        if w._preview_sidebar_open:  # noqa: SLF001
            w._set_preview_sidebar_open(False, animate=False)  # noqa: SLF001
        if events is not None and events.mode() == "dock":
            events.hide_panel()
        if ann_dock is not None and ann_dock.mode() == "dock":
            ann_dock.hide_panel()
        if not plot.live_readouts.is_floating():
            plot.set_live_readouts_expanded(False)
            plot.live_readouts.hide()
        if hud_floating:
            plot.floating_hud.hide()

    def exit_clean_mode(self) -> None:
        """Restore every panel to its exact pre-clean state."""
        snap = self._clean_snapshot
        self._clean_snapshot = None
        if snap is None:
            return
        w = self.window
        plot = self.plot
        events = getattr(w, "event_search", None)
        ann_dock = getattr(w, "annotations_dock", None)

        if snap.sidebar_open and not w._preview_sidebar_open:  # noqa: SLF001
            w._set_preview_sidebar_open(True, animate=False)  # noqa: SLF001
        elif not snap.sidebar_open and w._preview_sidebar_open:  # noqa: SLF001
            w._set_preview_sidebar_open(False, animate=False)  # noqa: SLF001

        if plot.has_data():
            if snap.readout_compact:
                plot.live_readouts.show()
                plot.live_readouts.refresh_summary()
            if snap.readout_expanded and not snap.readout_floating:
                plot.set_live_readouts_expanded(True)
            if events is not None and snap.events_mode == "dock":
                events.show_panel("dock")
            if ann_dock is not None and snap.annotations_mode == "dock":
                ann_dock.show_panel("dock")
            if snap.hud_floating:
                if snap.hud_float_pos is not None:
                    clamped = clamp_rect_to_screens(
                        QRect(snap.hud_float_pos, plot.floating_hud.size()),
                        min_w=160,
                        min_h=34,
                    )
                    plot.floating_hud.move(clamped.topLeft())
                plot.floating_hud.setVisible("hide:bar" not in plot.hud_visible_tools())

    # ------------------------------------------------- Load / Save / Reset --
    def load_prefs(self, raw_prefs: dict[str, Any] | None = None) -> dict[str, Any]:
        """Load and sanitize layout preferences, restoring top bar, dock, and float geometries."""
        raw = theme_tokens.load_ui_prefs() if raw_prefs is None else raw_prefs
        clean, fell_back = sanitize_layout_prefs(raw)
        self._layout_fell_back = fell_back
        if fell_back:
            LOG.warning("Corrupt or incompatible workspace layout preferences detected; falling back to defaults.")

        fg = clean.get("workspace_float_geoms")
        self._float_geoms = dict(fg) if isinstance(fg, dict) else {}

        # Restore persisted docked readout height
        dock_h = clean.get("live_readout_dock_height")
        if isinstance(dock_h, int):
            self.plot.live_readouts.set_docked_height(dock_h, persist=False)

        # Restore persisted floating window geometries (not shown until user floats them)
        for key, pop in self._managed_popovers().items():
            if key in self._float_geoms:
                self.apply_saved_float_geometry(key, pop)

        # Restore top menu / view bar visibility if commands are installed
        if self.ui.commands is not None:
            menu_vis = clean.get("workspace_menu_bar_visible")
            view_vis = clean.get("workspace_view_bar_visible")
            if isinstance(menu_vis, bool):
                self.ui.set_menu_visible(menu_vis)
            if isinstance(view_vis, bool):
                self.ui.set_tabs_visible(view_vis)

        return clean

    def save_prefs(self) -> None:
        """Persist current top bar visibility, docked heights, and floating window geometries."""
        if getattr(self.ui, "_restoring_prefs", False):
            return
        try:
            for key, pop in self._managed_popovers().items():
                if pop.isVisible():
                    self._record_float_rect(key, pop)
            if self.plot.floating_hud.isWindow() and self.plot.floating_hud.isVisible():
                self._record_float_rect("hud", self.plot.floating_hud)
            patch: dict[str, Any] = {
                "workspace_layout_version": LAYOUT_SCHEMA_VERSION,
                "live_readout_dock_height": int(self.plot.live_readouts.docked_height()),
                "workspace_float_geoms": dict(self._float_geoms),
            }
            if self.ui.commands is not None:
                patch["workspace_menu_bar_visible"] = bool(self.ui.commands.menu_bar.isChecked())
                patch["workspace_view_bar_visible"] = bool(self.ui.commands.bars.tabs_open)
            theme_tokens.save_ui_prefs(patch)
        except Exception:  # noqa: BLE001
            pass

    def reset_default_layout(self) -> None:
        """Reset all workspace chrome, splitters, docks, and floats without clearing project data."""
        w = self.window
        plot = self.plot
        ui = self.ui
        self._save_timer.stop()

        # 1) Exit focus/clean & plot maximize modes
        if ui.clean:
            ui.set_clean(False)
        if getattr(w, "_plot_maximized", False):
            w._toggle_plot_maximize(False)  # noqa: SLF001

        # 2) Restore top bars & dock floating toolbar
        if ui.commands is not None:
            ui.set_menu_visible(True)
            ui.set_tabs_visible(True)
            ui.commands.grip.dock()

        # 3) Close/redock all floating windows (preserving content, results, and annotations!)
        for pop in (plot.legend_popover, plot.view_popover, plot.readout_popover):
            pop.reset_floating_geometry()
            if pop.isVisible():
                pop.hide()
        ui.dock_current()
        plot.set_live_readouts_expanded(False)
        plot.live_readouts.reset_docked_height(persist=False)
        plot.live_readouts.reset_column_widths(persist=False)

        es = getattr(w, "event_search", None)
        if es is not None:
            es.reset_layout_keeping_results()

        ann_dock = getattr(w, "annotations_dock", None)
        if ann_dock is not None:
            ann_dock.reset_layout_keeping_annotations()

        # 4) Restore left signal workbench open, pinned, default width & column widths
        w._sidebar_pinned = True  # noqa: SLF001
        if hasattr(w, "btn_pin_sidebar"):
            w.btn_pin_sidebar.blockSignals(True)
            try:
                w.btn_pin_sidebar.setChecked(True)
            finally:
                w.btn_pin_sidebar.blockSignals(False)
        w._preview_sidebar_width = DEFAULT_SIDEBAR_WIDTH  # noqa: SLF001
        w._set_preview_sidebar_open(True, animate=False)  # noqa: SLF001
        total_w = max(800, w.width())
        w.preview_splitter.setSizes([DEFAULT_SIDEBAR_WIDTH, max(400, total_w - DEFAULT_SIDEBAR_WIDTH - 5)])
        ui.panel._wide_num_width = None  # noqa: SLF001
        ui.panel.reset_val_col_width()

        # 5) Restore manager window default geometry & uncollapsed source split
        ui.sources_host.set_saved_width(DEFAULT_MANAGER_SPLIT[0])
        ui.sources_host.set_saved_section_heights(DEFAULT_SOURCE_SECTIONS)
        for sec in ("blf", "other", "dbc"):
            w.set_sidebar_section_collapsed(sec, False)
        ui.manager.resize(*DEFAULT_MANAGER_SIZE)
        ui.management_split.setSizes(list(DEFAULT_MANAGER_SPLIT))
        ui.sources_host.reflow_sections()

        # 6) Reset HUD optional tools & minimap to default
        plot._hud_optional_tools.clear()  # noqa: SLF001
        plot._apply_hud_tool_visibility()  # noqa: SLF001
        plot.set_minimap_visible(False)

        # 7) Ensure main window is on screen and clear layout-only keys in ui_prefs.v1
        self._float_geoms.clear()
        self.ensure_all_windows_on_screen()
        self._clear_layout_prefs_file()
        ui.retranslate()
        ui.refresh()
        self.layout_reset.emit()

    def _clear_layout_prefs_file(self) -> None:
        """Reset only layout keys in ``ui_prefs.v1``; keep theme, language, dirs, presets, and history."""
        try:
            prefs = theme_tokens.load_ui_prefs()
            for key in LAYOUT_PREF_KEYS:
                prefs.pop(key, None)
            prefs["workspace_layout_version"] = LAYOUT_SCHEMA_VERSION
            for dock_key in ("event_search", "annotations_dock"):
                if isinstance(prefs.get(dock_key), dict):
                    dobj = dict(prefs[dock_key])
                    dobj["mode"] = "dock"
                    dobj.pop("dock_height", None)
                    dobj.pop("float", None)
                    dobj.pop("stay_on_top", None)
                    if isinstance(dobj.get("panel"), dict):
                        pobj = dict(dobj["panel"])
                        pobj["collapsed"] = False
                        pobj["cond_collapsed"] = False
                        dobj["panel"] = pobj
                    prefs[dock_key] = dobj
            path = theme_tokens._prefs_path()  # noqa: SLF001
            if path is not None:
                import json
                import os
                tmp = path.with_name(path.name + ".tmp")
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp.write_text(json.dumps(prefs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                os.replace(tmp, path)
            self.window._ui_prefs = dict(prefs)  # noqa: SLF001
        except Exception:  # noqa: BLE001
            pass


__all__ = [
    "CleanLayoutSnapshot",
    "DEFAULT_MAIN_SIZE",
    "DEFAULT_MANAGER_SIZE",
    "DEFAULT_MANAGER_SPLIT",
    "DEFAULT_READOUT_DOCK_H",
    "DEFAULT_SIDEBAR_WIDTH",
    "LAYOUT_PREF_KEYS",
    "LAYOUT_SCHEMA_VERSION",
    "MAX_READOUT_DOCK_H",
    "MIN_CANVAS_HEIGHT",
    "MIN_READOUT_DOCK_H",
    "WorkspaceLayoutController",
    "active_screen_geometries",
    "clamp_bottom_dock_heights",
    "clamp_rect_to_screens",
    "safe_int",
    "safe_int_list",
    "safe_rect_dict",
    "sanitize_layout_prefs",
]
