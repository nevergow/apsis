"""Draggable, stay-on-top floating window hosting the merged View & Reference Lines panel (Roadmap 3.3)."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

try:
    import i18n
    import icons as ui_icons
    import platform_polish
    import theme_tokens
    import workspace_layout
except ImportError:
    from gui import i18n, icons as ui_icons, platform_polish, theme_tokens, workspace_layout


class ViewRefFloatingWindow(QFrame):
    """Compact, draggable floating panel for View & Reference Lines with Stay-on-Top toggle."""

    closed = Signal()
    geometry_changed = Signal()
    stay_on_top_changed = Signal(bool)

    TITLE_BAR_H = 32
    COLLAPSED_HOST_H = 34
    DEFAULT_WIDTH = 344
    MIN_WIDTH = 260
    MAX_WIDTH = 1280
    MIN_HEIGHT = 200
    MAX_HEIGHT = 1040

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        title_key: str = "视图与参考线",
        default_width: int = DEFAULT_WIDTH,
        default_height: int = 430,
    ) -> None:
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("viewStylePopover")
        self.setMinimumSize(self.MIN_WIDTH, self.MIN_HEIGHT)
        self.setMaximumSize(self.MAX_WIDTH, self.MAX_HEIGHT)
        self._title_key: str = str(title_key or "视图与参考线")
        self._hosted: QWidget | None = None
        self._stay_on_top: bool = False
        self._pin_allowed: bool = True
        self._corner_radius: float = 9.0
        self._drag_offset: QPoint | None = None
        self._user_moved: bool = False
        self._user_resized: bool = False
        self._expanded_width: int = max(self.MIN_WIDTH, min(self.MAX_WIDTH, int(default_width)))
        self._expanded_height: int = max(self.MIN_HEIGHT, min(self.MAX_HEIGHT, int(default_height)))
        self._default_width: int = self._expanded_width
        self._default_height: int = self._expanded_height

        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(*((0, 0, 0, 0) if self._pin_allowed else (1, 1, 1, 5)))
        self._lay.setSpacing(0)

        # Draggable custom title bar
        self._title_bar = QFrame(self)
        self._title_bar.setObjectName("floatingPanelHeader")
        self._title_bar.setFixedHeight(self.TITLE_BAR_H)
        self._title_bar.setCursor(Qt.CursorShape.OpenHandCursor)
        hdr = QHBoxLayout(self._title_bar)
        hdr.setContentsMargins(10, 0, 6, 0)
        hdr.setSpacing(6)

        self._lbl_title = QLabel(i18n.tr(self._title_key), self._title_bar)
        self._lbl_title.setObjectName("floatingPanelTitle")
        hdr.addWidget(self._lbl_title, 1)

        self.btn_pin = QToolButton(self._title_bar)
        self.btn_pin.setObjectName("floatingPanelPinBtn")
        self.btn_pin.setCheckable(True)
        self.btn_pin.setChecked(False)
        self.btn_pin.setText(i18n.tr("置顶"))
        self.btn_pin.setFixedHeight(22)
        self.btn_pin.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pin.setToolTip(i18n.tr("窗口置顶显示"))
        self.btn_pin.toggled.connect(self.set_stay_on_top)
        hdr.addWidget(self.btn_pin, 0)

        self.btn_close = QToolButton(self._title_bar)
        self.btn_close.setObjectName("floatingPanelCloseBtn")
        self.btn_close.setIcon(ui_icons.icon("x", size=12))
        self.btn_close.setIconSize(QSize(12, 12))
        self.btn_close.setFixedSize(22, 22)
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.setToolTip(i18n.tr("关闭"))
        self.btn_close.clicked.connect(self.hide)
        hdr.addWidget(self.btn_close, 0)

        self._lay.addWidget(self._title_bar, 0)
        self._resize_ctrl = platform_polish.FramelessResizeController(
            self, on_resized=self._on_user_resized
        )
        self.resize(self._expanded_width, self._expanded_height)
        self.apply_theme()

    def _on_user_resized(self) -> None:
        self._user_resized = True
        collapsed = bool(getattr(self._hosted, "is_collapsed", lambda: False)()) if self._hosted is not None else False
        self._expanded_width = max(self.MIN_WIDTH, self.width())
        if not collapsed:
            self._expanded_height = max(self.MIN_HEIGHT, self.height())
        self.geometry_changed.emit()

    def apply_saved_geometry(self, rect: QRect) -> None:
        clamped = workspace_layout.clamp_rect_to_screens(
            rect, min_w=self.MIN_WIDTH, min_h=self.MIN_HEIGHT, title_bar_h=self.TITLE_BAR_H
        )
        self._expanded_width = max(self.MIN_WIDTH, min(self.MAX_WIDTH, clamped.width()))
        self._expanded_height = max(self.MIN_HEIGHT, min(self.MAX_HEIGHT, clamped.height()))
        self._user_resized = True
        self._user_moved = True
        self.sync_hosted_size()
        self.setGeometry(QRect(clamped.topLeft(), self.size()))

    def reset_floating_geometry(self) -> None:
        self._user_moved = False
        self._user_resized = False
        self._expanded_width = self._default_width
        self._expanded_height = self._default_height

    def ensure_on_screen(self, screens=None) -> None:
        if not self.isVisible():
            return
        cur = self.geometry()
        clamped = workspace_layout.clamp_rect_to_screens(
            cur, screens, min_w=self.MIN_WIDTH, min_h=self.MIN_HEIGHT, title_bar_h=self.TITLE_BAR_H
        )
        if clamped != cur:
            self.setGeometry(clamped)

    def host_widget(self, w: QWidget) -> None:
        """Adopt *w* (typically AxisViewPanel) and ensure zero stale height constraints."""
        if self._hosted is w and w.parentWidget() is self:
            self.sync_hosted_size()
            return
        if self._hosted is not None and hasattr(self._hosted, "collapse_toggled"):
            try:
                self._hosted.collapse_toggled.disconnect(self._on_hosted_collapse_toggled)
            except (RuntimeError, TypeError):
                pass
        self._hosted = w
        w.setParent(self)
        w.setVisible(True)
        self._lay.addWidget(w, 1)
        if hasattr(w, "collapse_toggled"):
            w.collapse_toggled.connect(self._on_hosted_collapse_toggled)
        self.sync_hosted_size()

    def _on_hosted_collapse_toggled(self, _collapsed: bool) -> None:
        if self._hosted is not None and self._hosted.parentWidget() is self:
            self.sync_hosted_size()

    def sync_hosted_size(self) -> None:
        """Keep the floating frame tightly fitted to its hosted panel while respecting user resizing."""
        w = self._hosted
        if w is None or w.parentWidget() is not self:
            return
        collapsed = bool(getattr(w, "is_collapsed", lambda: False)())
        target_w = max(self.MIN_WIDTH, min(self.MAX_WIDTH, self._expanded_width))
        if collapsed:
            if not self._pin_allowed:
                self._lay.setContentsMargins(1, 1, 1, 2)
            w.setMinimumHeight(self.COLLAPSED_HOST_H)
            w.setMaximumHeight(self.COLLAPSED_HOST_H)
            target_h = self.TITLE_BAR_H + self.COLLAPSED_HOST_H + (2 if self._pin_allowed else 3)
            self.setMinimumHeight(target_h)
            self.setMaximumHeight(target_h)
            self.resize(target_w, target_h)
        else:
            self._lay.setContentsMargins(*((0, 0, 0, 0) if self._pin_allowed else (1, 1, 1, 5)))
            w.setMinimumHeight(140)
            w.setMaximumHeight(16777215)
            self.setMinimumHeight(self.MIN_HEIGHT)
            self.setMaximumHeight(self.MAX_HEIGHT)
            hint_h = (
                max(self.MIN_HEIGHT, min(self.MAX_HEIGHT, self._expanded_height))
                if self._user_resized
                else max(self.MIN_HEIGHT, min(560, self._expanded_height))
            )
            self.resize(target_w, hint_h)

    def set_pin_visible(self, visible: bool) -> None:
        """显示或隐藏浮窗置顶按钮；隐藏时自动清除已有或持久化的置顶窗口标志。"""
        if self._pin_allowed != bool(visible):
            self._pin_allowed = bool(visible)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, not self._pin_allowed)
            self._lay.setContentsMargins(*((0, 0, 0, 0) if visible else (1, 1, 1, 5)))
            self.apply_theme()
        self.btn_pin.setVisible(self._pin_allowed)
        if not self._pin_allowed and (
            self._stay_on_top or bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        ):
            self.set_stay_on_top(False)

    def is_stay_on_top(self) -> bool:
        return bool(self._stay_on_top)

    def set_stay_on_top(self, enabled: bool) -> None:
        flag = bool(enabled) and self._pin_allowed
        if flag == self._stay_on_top and bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint) == flag:
            return
        self._stay_on_top = flag
        if self.btn_pin.isChecked() != flag:
            self.btn_pin.blockSignals(True)
            try:
                self.btn_pin.setChecked(flag)
            finally:
                self.btn_pin.blockSignals(False)
        was_visible = self.isVisible()
        geo = self.geometry()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, flag)
        if was_visible:
            self.setGeometry(geo)
            self.show()
            self.raise_()
        self.stay_on_top_changed.emit(flag)

    def _clamp_to_screen(self, target: QPoint) -> QPoint:
        clamped = workspace_layout.clamp_rect_to_screens(
            QRect(target, self.size()),
            min_w=self.MIN_WIDTH,
            min_h=self.MIN_HEIGHT,
            title_bar_h=self.TITLE_BAR_H,
        )
        return clamped.topLeft()

    def show_above(self, anchor_global: QPoint) -> None:
        self.sync_hosted_size()
        if not self._user_moved:
            target = QPoint(anchor_global.x() - self.width() // 2, anchor_global.y() - self.height() - 8)
            self.move(self._clamp_to_screen(target))
        else:
            self.move(self._clamp_to_screen(self.pos()))
        self.show()
        self.raise_()

    def show_near(self, anchor_global: QPoint) -> None:
        self.sync_hosted_size()
        if not self._user_moved:
            target = QPoint(anchor_global.x() - self.width() - 8, anchor_global.y() + 6)
            self.move(self._clamp_to_screen(target))
        else:
            self.move(self._clamp_to_screen(self.pos()))
        self.show()
        self.raise_()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._resize_ctrl.is_resizing():
            return
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= self.TITLE_BAR_H:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._title_bar.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            target = event.globalPosition().toPoint() - self._drag_offset
            self.move(self._clamp_to_screen(target))
            self._user_moved = True
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = None
            self._title_bar.setCursor(Qt.CursorShape.OpenHandCursor)
            self.geometry_changed.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self.closed.emit()

    def paintEvent(self, _event) -> None:  # noqa: N802
        if self._pin_allowed:
            return super().paintEvent(_event)
        pal = theme_tokens.current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, self._corner_radius, self._corner_radius)
        painter.fillPath(path, QColor(pal.surface))
        painter.setPen(QPen(QColor(pal.border_hover), 1.0))
        painter.drawPath(path)
        painter.end()

    def apply_theme(self) -> None:
        pal = theme_tokens.current()
        self._lbl_title.setText(i18n.tr(self._title_key))
        self.btn_pin.setText(i18n.tr("置顶"))
        self.btn_pin.setToolTip(i18n.tr("窗口置顶显示"))
        self.btn_close.setToolTip(i18n.tr("关闭"))
        self.btn_close.setIcon(ui_icons.icon("x", size=12, color=pal.text_secondary))
        frame_style = ("background: transparent; border: none;" if not self._pin_allowed
                       else f"background: {pal.surface}; border: 1px solid {pal.border_hover}; border-radius: 8px;")
        self.setStyleSheet(
            f"QFrame#viewStylePopover {{ {frame_style} }}"
            f"QFrame#floatingPanelHeader {{ background: {pal.surface_header}; "
            f"border-bottom: 1px solid {pal.border}; border-top-left-radius: 8px; border-top-right-radius: 8px; }}"
            f"QLabel#floatingPanelTitle {{ color: {pal.text_primary}; font-size: 12px; font-weight: 600; }}"
            f"QToolButton#floatingPanelPinBtn {{ background: {pal.control}; color: {pal.text_secondary}; "
            f"border: 1px solid {pal.border}; border-radius: 4px; font-size: 11px; padding: 0px 8px; }}"
            f"QToolButton#floatingPanelPinBtn:hover {{ color: {pal.text_primary}; border-color: {pal.border_hover}; }}"
            f"QToolButton#floatingPanelPinBtn:checked {{ background: {pal.accent_soft_bg}; color: {pal.accent}; "
            f"border: 1px solid {pal.accent_soft_border}; font-weight: 600; }}"
            f"QToolButton#floatingPanelCloseBtn {{ background: transparent; border: none; border-radius: 4px; }}"
            f"QToolButton#floatingPanelCloseBtn:hover {{ background: {pal.hover}; }}"
        )
        self.update()
