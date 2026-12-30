#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""已选信号栏高性能列表委托与拖曳排序列表（``gui/plot_selected_list.py``）。

包含 ``_SEL_*_ROLE`` 数据角色常量、:class:`_SelectedSignalDelegate` 与 :class:`_SelectedSignalList`。
所有交互均通过 Qt Signal 发出，不直接操作主窗口或画布私有状态。
"""

from __future__ import annotations

import json
import math
import re

from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QFont, QFontMetrics, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QToolTip,
    QWidget,
)

try:
    import i18n  # type: ignore
    import icons as ui_icons  # type: ignore
    import theme_loader  # type: ignore
    import theme_tokens  # type: ignore
    from plot_format import (  # type: ignore
        SIGNAL_DRAG_MIME,
        _scaled_font,
    )
    from workspace_signal_sort import status_placeholder
    from workspace_signal_sort_drag import (  # type: ignore
        WORKBENCH_DRAG_MIME,
        DragPayload,
        DropDecision,
        DropPreviewOverlay,
        VisualRowInfo,
        evaluate_drop_target,
    )
except ImportError:
    from gui import i18n  # type: ignore
    from gui import icons as ui_icons  # type: ignore
    from gui import theme_loader  # type: ignore
    from gui import theme_tokens  # type: ignore
    from gui.plot_format import (  # type: ignore
        SIGNAL_DRAG_MIME,
        _scaled_font,
    )
    from gui.workspace_signal_sort import status_placeholder
    from gui.workspace_signal_sort_drag import (  # type: ignore
        WORKBENCH_DRAG_MIME,
        DragPayload,
        DropDecision,
        DropPreviewOverlay,
        VisualRowInfo,
        evaluate_drop_target,
    )

_SEL_KEY_ROLE = Qt.ItemDataRole.UserRole + 1
_SEL_NAME_ROLE = Qt.ItemDataRole.UserRole + 2
_SEL_UNIT_ROLE = Qt.ItemDataRole.UserRole + 3
_SEL_CTX_ROLE = Qt.ItemDataRole.UserRole + 4
_SEL_COLOR_ROLE = Qt.ItemDataRole.UserRole + 5
_SEL_VIS_ROLE = Qt.ItemDataRole.UserRole + 6
_SEL_PENDING_ROLE = Qt.ItemDataRole.UserRole + 7
_SEL_VAL_ROLE = Qt.ItemDataRole.UserRole + 8
_SEL_BASE_TIP_ROLE = Qt.ItemDataRole.UserRole + 9
_SEL_LINE_STYLE_ROLE = Qt.ItemDataRole.UserRole + 10
_SEL_LOADING_ROLE = Qt.ItemDataRole.UserRole + 11
_SEL_GROUP_ROLE = Qt.ItemDataRole.UserRole + 12
_SEL_GROUP_COLOR_ROLE = Qt.ItemDataRole.UserRole + 13
_SEL_COMPUTED_ROLE = Qt.ItemDataRole.UserRole + 14
_SEL_MISSING_REASON_ROLE = Qt.ItemDataRole.UserRole + 15
# Common Axis 图例分组栏（父节点）专用角色：这些角色只出现在分组标题行上。
_SEL_GROUP_HEADER_ROLE = Qt.ItemDataRole.UserRole + 16
_SEL_GROUP_COUNT_ROLE = Qt.ItemDataRole.UserRole + 17
_SEL_GROUP_COLLAPSED_ROLE = Qt.ItemDataRole.UserRole + 18
_SEL_COMPARE_ROLE = Qt.ItemDataRole.UserRole + 19
_SEL_DISAMBIG_ROLE = Qt.ItemDataRole.UserRole + 20
_SEL_RAW_NUMS_ROLE = Qt.ItemDataRole.UserRole + 21
_SEL_EXPR_ROLE = Qt.ItemDataRole.UserRole + 22
_SEL_CALC_ERROR_ROLE = Qt.ItemDataRole.UserRole + 23
_SEL_HAS_ENUM_ROLE = Qt.ItemDataRole.UserRole + 24

_COMPACT_EXP_RE = re.compile(r"e([+-])0*(\d+)$", re.IGNORECASE)


def format_adaptive_value(
    text_val: str,
    raw_val: float | None,
    fm: QFontMetrics,
    max_px: int,
    *,
    signed: bool = False,
) -> str:
    """按实际像素列宽自适应压缩数值显示（保留符号、数量级和关键有效位，不回写精度设置）。"""
    txt = str(text_val or "").strip()
    if not txt or txt == "—" or max_px <= 0:
        return txt or "—"
    if fm.horizontalAdvance(txt) <= max_px:
        return txt
    if raw_val is not None and isinstance(raw_val, (int, float)) and math.isfinite(float(raw_val)):
        val = float(raw_val)
        sign_fmt = "+" if signed else ""
        candidates: list[str] = []
        if val == 0.0:
            candidates.append("+0" if signed else "0")
        else:
            abs_v = abs(val)
            for sig in (4, 3, 2):
                if 1e-3 <= abs_v < 1e4:
                    c = f"{val:{sign_fmt}.{sig}g}"
                else:
                    c = f"{val:{sign_fmt}.{max(1, sig - 1)}e}"
                c = _COMPACT_EXP_RE.sub(
                    lambda m: f"e{'-' if m.group(1) == '-' else ''}{m.group(2)}", c
                )
                if c not in candidates:
                    candidates.append(c)
            c_min = _COMPACT_EXP_RE.sub(
                lambda m: f"e{'-' if m.group(1) == '-' else ''}{m.group(2)}",
                f"{val:{sign_fmt}.0e}",
            )
            if c_min not in candidates:
                candidates.append(c_min)
        for cand in candidates:
            if fm.horizontalAdvance(cand) <= max_px:
                return cand
        fallback = candidates[-1] if candidates else txt
        if fallback[:1] in ("-", "+") and max_px > fm.horizontalAdvance(fallback[:1]) + 8:
            prefix = fallback[:1]
            rest = fm.elidedText(
                fallback[1:], Qt.TextElideMode.ElideRight, max_px - fm.horizontalAdvance(prefix)
            )
            return prefix + rest
        return fm.elidedText(fallback, Qt.TextElideMode.ElideRight, max_px)
    return fm.elidedText(txt, Qt.TextElideMode.ElideRight, max_px)


class _SelectedSignalDelegate(QStyledItemDelegate):
    """高性能自绘委托：颜色+线型徽标 + 紧凑信号名 + 右侧等宽 Y 值（含可选单位） + ⚙/× 热区。"""

    ROW_H = 31
    WORKSPACE_ROW_H = 28
    WORKSPACE_COMPARE_2LINE_H = 40
    HEADER_H = 26
    CHK_X = 6
    CHK_SIZE = 14
    DOT_X = 24
    DOT_W = 18
    DOT_H = 13
    GEAR_SIZE = 22
    RM_SIZE = 22
    RM_RIGHT_PAD = 4

    @classmethod
    def check_rect(cls, rect: QRect) -> QRect:
        top = rect.top() + (rect.height() - cls.CHK_SIZE) // 2
        return QRect(rect.left() + cls.CHK_X, top, cls.CHK_SIZE, cls.CHK_SIZE)

    @classmethod
    def dot_rect(cls, rect: QRect) -> QRect:
        top = rect.top() + (rect.height() - cls.DOT_H) // 2
        return QRect(rect.left() + cls.DOT_X, top, cls.DOT_W, cls.DOT_H)

    @classmethod
    def remove_rect(cls, rect: QRect) -> QRect:
        top = rect.top() + (rect.height() - cls.RM_SIZE) // 2
        left = rect.right() - cls.RM_RIGHT_PAD - cls.RM_SIZE + 1
        return QRect(left, top, cls.RM_SIZE, cls.RM_SIZE)

    @classmethod
    def gear_rect(cls, rect: QRect) -> QRect:
        rr = cls.remove_rect(rect)
        top = rect.top() + (rect.height() - cls.GEAR_SIZE) // 2
        return QRect(rr.left() - cls.GEAR_SIZE - 2, top, cls.GEAR_SIZE, cls.GEAR_SIZE)

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:  # noqa: N802
        if str(index.data(_SEL_GROUP_HEADER_ROLE) or "").strip():
            return QSize(180, self.HEADER_H)
        sz = super().sizeHint(option, index)
        w = option.widget
        workspace = bool(w and w.property("workspaceColumns"))
        if workspace:
            compare = bool(w.property("compareRows"))
            wide_compare = bool(w.property("wideCompare"))
            if compare and not wide_compare:
                return QSize(sz.width(), self.WORKSPACE_COMPARE_2LINE_H)
            return QSize(sz.width(), self.WORKSPACE_ROW_H)
        compare = bool(w and w.property("compareRows"))
        return QSize(sz.width(), self.ROW_H + (21 if compare else 0))

    @staticmethod
    def _paint_comparison_subrow(
        painter: QPainter,
        rect: QRect,
        values: list[str] | tuple[str, ...],
        raw_nums: tuple[float | None, ...] | None,
        font: QFont,
        pal,
    ) -> None:
        """窄栏第二行：A、B、ΔY 同行紧凑三等分列，低对比竖线分隔，数值右对齐。"""
        val_font = _scaled_font(font, -2.0, weight=QFont.Weight.Medium)
        val_font.setFamily(theme_loader.mono_font_family())
        val_font.setStyleHint(QFont.StyleHint.Monospace)
        tag_font = _scaled_font(font, -2.4, weight=QFont.Weight.DemiBold)
        val_fm = QFontMetrics(val_font)
        tag_fm = QFontMetrics(tag_font)

        left = rect.left() + 24
        right = rect.right() - 4
        span = max(36, right - left)
        col_w = span // 3
        row_top = rect.bottom() - 18
        row_h = 17
        grid_pen = QPen(QColor(pal.border), 1.0)

        for i, (label, number) in enumerate(zip(("A", "B", "ΔY"), values)):
            c_left = left + col_w * i
            c_right = right if i == 2 else (c_left + col_w)
            if i > 0:
                painter.setPen(grid_pen)
                painter.drawLine(c_left, row_top + 2, c_left, row_top + row_h - 2)
            pad_l = 4 if i > 0 else 0
            tag_w = tag_fm.horizontalAdvance(label) + 3
            tag_box = QRect(c_left + pad_l, row_top, tag_w, row_h)
            painter.setFont(tag_font)
            painter.setPen(QColor(pal.accent_soft_text if i != 1 else pal.text_muted))
            painter.drawText(tag_box, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), label)

            num_left = tag_box.right() + 2
            num_w = max(12, c_right - 3 - num_left)
            raw_v = raw_nums[i + 1] if (raw_nums and len(raw_nums) > i + 1) else None
            compact = format_adaptive_value(
                str(number), raw_v, val_fm, num_w, signed=(i == 2)
            )
            num_box = QRect(num_left, row_top, num_w, row_h)
            painter.setFont(val_font)
            painter.setPen(QColor(pal.text_secondary))
            painter.drawText(
                num_box,
                int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                compact,
            )

    def _paint_group_header(
        self, painter: QPainter, opt: QStyleOptionViewItem, index, r: QRect, hovered: bool
    ) -> None:
        """共轴分组栏：折叠箭头 + 组色条 + 组名 + 信号数量徽标。"""
        pal = theme_tokens.current()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(pal.row_hover))
            painter.drawRoundedRect(QRectF(r).adjusted(2, 2, -2, -2), 5.0, 5.0)
        name = str(index.data(_SEL_GROUP_HEADER_ROLE) or "")
        collapsed = bool(index.data(_SEL_GROUP_COLLAPSED_ROLE))
        try:
            count = int(index.data(_SEL_GROUP_COUNT_ROLE) or 0)
        except (TypeError, ValueError):
            count = 0
        col_hex = str(index.data(_SEL_GROUP_COLOR_ROLE) or "").strip()
        left = r.left() + 4
        chev = ui_icons.pixmap(
            "chevron-right" if collapsed else "chevron-down",
            size=13,
            color=pal.text_secondary,
        )
        painter.drawPixmap(QPointF(left, r.top() + (r.height() - 13) * 0.5), chev)
        bar_x = left + 18.0
        bar_col = QColor(col_hex) if (col_hex and QColor(col_hex).isValid()) else QColor(pal.accent)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bar_col)
        painter.drawRoundedRect(QRectF(bar_x, r.top() + 6.5, 3.0, r.height() - 13.0), 1.5, 1.5)
        font = _scaled_font(opt.font, -0.5, weight=QFont.Weight.DemiBold)
        fm = QFontMetrics(font)
        text_left = int(bar_x + 9)
        badge_text = str(count)
        badge_w = max(24, fm.horizontalAdvance(badge_text) + 14)
        badge_h = 17
        badge_rect = QRectF(
            r.right() - 8 - badge_w, r.top() + (r.height() - badge_h) * 0.5, badge_w, badge_h
        )
        view = opt.widget
        drag_locked = bool(view and view.property("dragLocked"))
        grip_reserve = 10 if (hovered and view and view.property("workspaceColumns") and not drag_locked) else 0
        if grip_reserve:
            self._paint_drag_grip(painter, int(badge_rect.left()) - 9, r.center().y(), pal.text_muted)
        avail = max(0, int(badge_rect.left()) - 6 - grip_reserve - text_left)
        if avail > 8:
            painter.setFont(font)
            painter.setPen(QColor(pal.text_primary))
            painter.drawText(
                QRect(text_left, r.top(), avail, r.height()),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                fm.elidedText(name, Qt.TextElideMode.ElideRight, avail),
            )
        painter.setPen(QPen(QColor(pal.accent_soft_border), 0.9))
        painter.setBrush(QColor(pal.accent_soft_bg))
        painter.drawRoundedRect(badge_rect, badge_h * 0.5, badge_h * 0.5)
        painter.setFont(_scaled_font(opt.font, -1.2, weight=QFont.Weight.DemiBold))
        painter.setPen(QColor(pal.accent_soft_text))
        painter.drawText(badge_rect, int(Qt.AlignmentFlag.AlignCenter), badge_text)
        painter.restore()

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:  # noqa: N802
        pal = theme_tokens.current()
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        r = opt.rect
        hovered = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)

        # 共轴分组栏（父节点）：独立绘制，不响应显隐/样式/移除热区
        if str(index.data(_SEL_GROUP_HEADER_ROLE) or "").strip():
            self._paint_group_header(painter, opt, index, r, hovered)
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # 行背景
        if selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(pal.row_selected))
            painter.drawRoundedRect(QRectF(r).adjusted(2, 1, -2, -1), 5.0, 5.0)
        elif hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(pal.row_hover))
            painter.drawRoundedRect(QRectF(r).adjusted(2, 1, -2, -1), 5.0, 5.0)

        visible = bool(index.data(_SEL_VIS_ROLE))
        pending = bool(index.data(_SEL_PENDING_ROLE))
        loading = bool(index.data(_SEL_LOADING_ROLE))
        color_hex = str(index.data(_SEL_COLOR_ROLE) or "").strip()
        line_style = str(index.data(_SEL_LINE_STYLE_ROLE) or "line").strip()
        group_name = str(index.data(_SEL_GROUP_ROLE) or "").strip()
        group_col_hex = str(index.data(_SEL_GROUP_COLOR_ROLE) or "").strip()
        name = str(index.data(_SEL_NAME_ROLE) or index.data(_SEL_KEY_ROLE) or "")
        unit = str(index.data(_SEL_UNIT_ROLE) or "").strip()
        val_text = str(index.data(_SEL_VAL_ROLE) or "").strip()
        missing_reason = str(index.data(_SEL_MISSING_REASON_ROLE) or "").strip()
        calc_error = str(index.data(_SEL_CALC_ERROR_ROLE) or "").strip()

        view = opt.widget
        show_units = bool(getattr(view, "_show_units", True)) if view is not None else True

        # Common Axis 共轴分组左侧细色条标识
        if group_name:
            bar_col = QColor(group_col_hex) if (group_col_hex and QColor(group_col_hex).isValid()) else QColor(pal.accent)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bar_col)
            painter.drawRoundedRect(QRectF(r.left() + 1.5, r.top() + 3.0, 2.5, r.height() - 6.0), 1.2, 1.2)

        workspace = bool(view and view.property("workspaceColumns"))
        compare = bool(workspace and view.property("compareRows"))
        wide_compare = bool(compare and view.property("wideCompare"))
        raw_nums = index.data(_SEL_RAW_NUMS_ROLE)
        full_r = QRect(r)
        if compare and not wide_compare:
            values = index.data(_SEL_COMPARE_ROLE)
            if not visible or pending or loading or missing_reason or calc_error:
                values = ("—", "—", "—")
                raw_nums = None
            if values:
                self._paint_comparison_subrow(painter, full_r, values, raw_nums, opt.font, pal)
            r = QRect(r.left(), r.top() + 1, r.width(), 21)

        # 1) 左侧可见性复选框
        cr = self.check_rect(r)
        if visible:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(pal.accent_hover if hovered else pal.accent))
            painter.drawRoundedRect(QRectF(cr).adjusted(0.5, 0.5, -0.5, -0.5), 3.5, 3.5)
            mark_pen = QPen(QColor(pal.chk_mark), 1.8)
            mark_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            mark_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(mark_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            mark = QPainterPath()
            mark.moveTo(cr.left() + 3.0, cr.center().y() + 0.4)
            mark.lineTo(cr.center().x() - 0.6, cr.bottom() - 3.0)
            mark.lineTo(cr.right() - 2.6, cr.top() + 3.0)
            painter.drawPath(mark)
        else:
            painter.setPen(QPen(QColor(pal.chk_border_hover if hovered else pal.chk_border_unchecked), 1.4))
            painter.setBrush(QColor(pal.chk_bg_unchecked))
            painter.drawRoundedRect(QRectF(cr).adjusted(0.75, 0.75, -0.75, -0.75), 3.5, 3.5)

        # 2) 颜色 + 线型图例徽标（折线 / 阶梯 / 散点）
        dr = self.dot_rect(r)
        dot_color = QColor(color_hex) if (color_hex and QColor(color_hex).isValid()) else QColor(pal.border_hover)
        painter.save()
        if not visible:
            painter.setOpacity(0.32)
        badge_bg = QColor(dot_color)
        badge_bg.setAlpha(28 if pal.mode == theme_tokens.LIGHT_MODE else 38)
        painter.setPen(QPen(QColor(pal.border), 0.7))
        painter.setBrush(badge_bg)
        painter.drawRoundedRect(QRectF(dr), 3.0, 3.0)

        x0 = dr.left() + 3.0
        x1 = dr.right() - 2.0
        xm = (x0 + x1) * 0.5
        yt = dr.top() + 3.2
        yb = dr.bottom() - 2.2
        ym = (yt + yb) * 0.5
        if line_style == "scatter":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(dot_color)
            for px, py in ((x0 + 1.5, yb - 1.2), (xm, yt + 1.5), (x1 - 1.5, ym + 0.6)):
                painter.drawEllipse(QPointF(px, py), 2.0, 2.0)
        elif line_style == "step":
            spen = QPen(dot_color, 1.8)
            spen.setCapStyle(Qt.PenCapStyle.RoundCap)
            spen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
            painter.setPen(spen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            sp = QPainterPath()
            sp.moveTo(x0, yb)
            sp.lineTo(x0 + (x1 - x0) * 0.36, yb)
            sp.lineTo(x0 + (x1 - x0) * 0.36, yt)
            sp.lineTo(x0 + (x1 - x0) * 0.72, yt)
            sp.lineTo(x0 + (x1 - x0) * 0.72, ym + 1.0)
            sp.lineTo(x1, ym + 1.0)
            painter.drawPath(sp)
        else:
            lpen = QPen(dot_color, 1.9)
            lpen.setCapStyle(Qt.PenCapStyle.RoundCap)
            lpen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(lpen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            lp = QPainterPath()
            lp.moveTo(x0, yb - 0.5)
            lp.lineTo(x0 + (x1 - x0) * 0.38, yt + 0.5)
            lp.lineTo(x0 + (x1 - x0) * 0.68, yb - 1.0)
            lp.lineTo(x1, yt + 1.5)
            painter.drawPath(lp)
        painter.restore()

        # 3) 右侧 ⚙ 样式按钮 & × 移除按钮（原型工作区移除行尾按钮，空间归还名称与读数）
        text_left = dr.right() + (5 if workspace else 7)
        if not workspace:
            rr = self.remove_rect(r)
            gr = self.gear_rect(r)
            hover_part = getattr(view, "_hover_part", "") if view is not None else ""
            hover_row = getattr(view, "_hover_row", -1) if view is not None else -1
            hover_gear = (hovered and hover_part == "gear" and hover_row == index.row())
            hover_rm = (hovered and hover_part == "remove" and hover_row == index.row())

            if hover_gear:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(pal.accent_soft_bg))
                painter.drawRoundedRect(QRectF(gr), 4.0, 4.0)
            gear_col = pal.accent if hover_gear else (pal.text_primary if (hovered or selected) else pal.text_secondary)
            gear_pm = ui_icons.pixmap("gear", size=14, color=gear_col)
            painter.save()
            painter.setOpacity(1.0 if (hovered or selected) else 0.62)
            painter.drawPixmap(
                QPointF(gr.left() + (gr.width() - 14) * 0.5, gr.top() + (gr.height() - 14) * 0.5),
                gear_pm,
            )
            painter.restore()

            if hover_rm:
                painter.setPen(Qt.PenStyle.NoPen)
                err_bg = QColor(pal.error)
                err_bg.setAlpha(36)
                painter.setBrush(err_bg)
                painter.drawRoundedRect(QRectF(rr), 4.0, 4.0)
            rm_color = pal.error if hover_rm else (pal.text_primary if hovered else pal.text_secondary)
            pm = ui_icons.pixmap("x", size=14, color=rm_color)
            painter.save()
            painter.setOpacity(1.0 if hovered else 0.62)
            painter.drawPixmap(
                QPointF(rr.left() + (rr.width() - 14) * 0.5, rr.top() + (rr.height() - 14) * 0.5),
                pm,
            )
            painter.restore()
            text_right = gr.left() - 4
        else:
            text_right = r.right() - 5

        # 4) 紧凑列布局：原版双列；工作区原型支持「信号 │ Y」与宽栏单行「信号 │ Y │ A │ B │ ΔY」
        avail_w = max(0, text_right - text_left)
        concentrated_unit = False
        if avail_w > 12:
            if loading or pending:
                tag_font = _scaled_font(opt.font, -2.5, weight=QFont.Weight.DemiBold)
                tag_fm = QFontMetrics(tag_font)
                tag_text = "加载中…" if loading else "待加载"
                tag_w = tag_fm.horizontalAdvance(tag_text) + 10
                if avail_w > tag_w + 36:
                    tag_rect = QRectF(text_right - tag_w, r.top() + (r.height() - 17) * 0.5, tag_w, 17)
                    painter.setPen(QPen(QColor(pal.warning if loading else pal.accent_soft_border), 0.9))
                    bg = QColor(pal.warning if loading else pal.accent_soft_bg)
                    if loading:
                        bg.setAlpha(28)
                    painter.setBrush(bg)
                    painter.drawRoundedRect(tag_rect, 4.0, 4.0)
                    painter.setFont(tag_font)
                    painter.setPen(QColor(pal.warning if loading else pal.accent_soft_text))
                    painter.drawText(tag_rect, int(Qt.AlignmentFlag.AlignCenter), tag_text)
                    text_right -= int(tag_w) + 6
                    avail_w = max(0, text_right - text_left)
            elif workspace and wide_compare:
                # 宽栏单行五列：信号 (含集中单位) │ Y │ A │ B │ ΔY
                val_font = QFont(opt.font)
                val_font.setFamily(theme_loader.mono_font_family())
                val_font.setStyleHint(QFont.StyleHint.Monospace)
                val_font = _scaled_font(val_font, -1.7, weight=QFont.Weight.Medium)
                val_fm = QFontMetrics(val_font)

                num_total_w = int(view.property("workspaceNumWidth") or 208)
                num_total_w = max(148, min(num_total_w, max(148, full_r.width() - text_left - 64)))
                col_x0 = full_r.right() - num_total_w
                base_cw = num_total_w // 4
                rem = num_total_w - base_cw * 4
                bounds = [col_x0]
                for ci in range(4):
                    bounds.append(bounds[-1] + base_cw + (1 if ci < rem else 0))

                cmp_vals = index.data(_SEL_COMPARE_ROLE) or ("—", "—", "—")
                has_real_y = bool(visible and not missing_reason and not calc_error and val_text and val_text != "—")
                ph = status_placeholder(
                    visible=visible,
                    pending=pending,
                    loading=loading,
                    missing_reason=missing_reason,
                    calc_error=calc_error,
                    has_sample=has_real_y,
                    narrow=(base_cw < 54),
                )
                y_disp = val_text if has_real_y else (ph[0] if ph else "—")
                row_ok = bool(visible and not missing_reason and not calc_error)
                cells = (
                    (y_disp, raw_nums[0] if (raw_nums and has_real_y) else None, False, True),
                    (str(cmp_vals[0]) if row_ok else "—", raw_nums[1] if (raw_nums and len(raw_nums) > 1 and row_ok) else None, False, False),
                    (str(cmp_vals[1]) if row_ok else "—", raw_nums[2] if (raw_nums and len(raw_nums) > 2 and row_ok) else None, False, False),
                    (str(cmp_vals[2]) if row_ok else "—", raw_nums[3] if (raw_nums and len(raw_nums) > 3 and row_ok) else None, True, False),
                )
                grid_pen = QPen(QColor(pal.border), 1.0)
                for ci, (c_txt, c_raw, is_signed, is_primary) in enumerate(cells):
                    cx_l, cx_r = bounds[ci], bounds[ci + 1]
                    painter.setPen(grid_pen)
                    painter.drawLine(cx_l, full_r.top() + 2, cx_l, full_r.bottom() - 2)
                    pad_r = 5 if ci == 3 else 4
                    c_box = QRect(cx_l + 3, r.top(), max(10, cx_r - cx_l - 3 - pad_r), r.height())
                    has_v = bool(row_ok and c_txt and c_txt not in ("—", "无样本", "No data"))
                    shown = format_adaptive_value(
                        c_txt,
                        c_raw if has_v else None,
                        val_fm,
                        c_box.width(),
                        signed=is_signed,
                    )
                    painter.setFont(val_font)
                    if ci == 0 and (calc_error or missing_reason):
                        painter.setPen(QColor(pal.error if calc_error else pal.warning))
                    elif not has_v:
                        painter.setPen(QColor(pal.text_muted))
                    elif is_primary:
                        painter.setPen(QColor(pal.text_primary))
                    else:
                        painter.setPen(QColor(pal.text_secondary))
                    painter.drawText(
                        c_box,
                        int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                        shown,
                    )
                concentrated_unit = True
                text_right = col_x0 - 5
                avail_w = max(0, text_right - text_left)
            elif workspace:
                col_w = int(getattr(view, "_val_col_w", None) or 86)
                col_w = max(44, min(col_w, max(44, full_r.width() - text_left - 56)))
                div_x = full_r.right() - col_w
                cell_right = full_r.right() - 5
                cell_left = div_x + 4
                cell_w = max(16, cell_right - cell_left)
                has_num = bool(visible and not missing_reason and not calc_error and val_text and val_text != "—")
                ph = status_placeholder(
                    visible=visible,
                    pending=pending,
                    loading=loading,
                    missing_reason=missing_reason,
                    calc_error=calc_error,
                    has_sample=has_num,
                    narrow=(cell_w < 56),
                )
                val_display = val_text if has_num else (ph[0] if ph else "—")
                val_font = QFont(opt.font)
                val_font.setFamily(theme_loader.mono_font_family())
                val_font.setStyleHint(QFont.StyleHint.Monospace)
                val_font = _scaled_font(val_font, -1.5, weight=QFont.Weight.Medium)
                val_fm = QFontMetrics(val_font)
                unit_font = _scaled_font(opt.font, -2.2, weight=QFont.Weight.Normal)
                unit_fm = QFontMetricsF(unit_font)

                painter.setPen(QPen(QColor(pal.border), 1.0))
                line_bot = r.bottom() - 1 if compare else full_r.bottom() - 2
                painter.drawLine(div_x, full_r.top() + 2, div_x, line_bot)

                compact_unit_mode = bool(view.property("compactUnit"))
                concentrated_unit = compact_unit_mode
                unit_suffix = f" {unit}" if (show_units and unit and has_num and not compact_unit_mode) else ""
                val_w = val_fm.horizontalAdvance(val_display)
                # 短单位的实际宽度可能为 16.41 px，取整到 16 px 再省略会只剩“…”。
                unit_w = math.ceil(unit_fm.horizontalAdvance(unit_suffix)) if unit_suffix else 0
                if unit_w > 0 and val_w + unit_w > cell_w:
                    if cell_w - val_w >= 28:
                        # 数值已能按完整精度展开，用剩余列宽展示长单位前缀
                        unit_suffix = unit_fm.elidedText(unit_suffix, Qt.TextElideMode.ElideRight, cell_w - val_w)
                        unit_w = math.ceil(unit_fm.horizontalAdvance(unit_suffix))
                    else:
                        # 数值空间紧张时自动将单位集中到信号名旁，保证关键有效位
                        unit_w = 0
                        unit_suffix = ""
                        concentrated_unit = True

                # 同列共享统一右对齐锚点：表头与全部行数值严格垂直对齐，随分隔线联动且不死贴最右边框
                col_content_w = int(view.property("workspaceValContentWidth") or 0)
                if col_content_w <= 0:
                    col_content_w = min(cell_w, max(73, val_w + unit_w))
                right_cursor = min(cell_right, cell_left + min(cell_w, max(73, col_content_w)))
                if unit_suffix and unit_w > 0:
                    u_rect = QRect(right_cursor - unit_w, r.top(), unit_w, r.height())
                    painter.setFont(unit_font)
                    painter.setPen(QColor(pal.text_muted))
                    painter.drawText(
                        u_rect,
                        int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                        unit_suffix,
                    )
                    right_cursor -= unit_w
                num_budget = max(14, right_cursor - cell_left)
                y_raw = raw_nums[0] if (raw_nums and len(raw_nums) > 0) else None
                shown_num = format_adaptive_value(
                    val_display, y_raw if has_num else None, val_fm, num_budget
                )
                num_rect = QRect(cell_left, r.top(), num_budget, r.height())
                painter.setFont(val_font)
                if calc_error:
                    painter.setPen(QColor(pal.error))
                elif missing_reason:
                    painter.setPen(QColor(pal.warning))
                else:
                    painter.setPen(QColor(pal.text_primary if has_num else pal.text_muted))
                painter.drawText(
                    num_rect,
                    int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                    shown_num,
                )
                text_right = div_x - 5
                avail_w = max(0, text_right - text_left)
            elif avail_w >= 84 or (view is not None and getattr(view, "_val_col_w", None) is not None and avail_w >= 72):
                val_display = val_text if (visible and val_text) else "—"
                has_num = bool(visible and val_display != "—")
                unit_suffix = f" {unit}" if (show_units and unit and has_num) else ""
                val_font = QFont(opt.font)
                val_font.setFamily(theme_loader.mono_font_family())
                val_font.setStyleHint(QFont.StyleHint.Monospace)
                val_font = _scaled_font(val_font, -1.5, weight=QFont.Weight.Medium)
                val_fm = QFontMetrics(val_font)
                unit_font = _scaled_font(opt.font, -2.2, weight=QFont.Weight.Normal)
                unit_fm = QFontMetricsF(unit_font)

                custom_val_w = getattr(view, "_val_col_w", None) if view is not None else None
                if custom_val_w is not None:
                    max_val_w = max(44, min(int(custom_val_w), max(44, avail_w - 36)))
                else:
                    max_val_w = min(142 if unit_suffix else 116, max(56, int(avail_w * 0.50)))
                unit_w = math.ceil(unit_fm.horizontalAdvance(unit_suffix)) if unit_suffix else 0
                if unit_w > 46:
                    unit_suffix = unit_fm.elidedText(unit_suffix, Qt.TextElideMode.ElideRight, 46)
                    unit_w = math.ceil(unit_fm.horizontalAdvance(unit_suffix))
                num_budget = max(28, max_val_w - unit_w)
                elided_num = val_fm.elidedText(val_display, Qt.TextElideMode.ElideLeft, num_budget)
                num_w = val_fm.horizontalAdvance(elided_num)
                total_w = max_val_w if custom_val_w is not None else min(max_val_w, max(40, num_w + unit_w + 4))

                right_cursor = text_right
                if unit_suffix and unit_w > 0:
                    u_rect = QRect(right_cursor - unit_w, r.top(), unit_w, r.height())
                    painter.setFont(unit_font)
                    painter.setPen(QColor(pal.text_muted))
                    painter.drawText(
                        u_rect,
                        int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                        unit_suffix,
                    )
                    right_cursor -= unit_w
                num_rect = QRect(right_cursor - num_w - 2, r.top(), num_w + 2, r.height())
                painter.setFont(val_font)
                painter.setPen(QColor(pal.text_primary if has_num else pal.text_muted))
                painter.drawText(
                    num_rect,
                    int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                    elided_num,
                )
                text_right -= total_w + 6
                avail_w = max(0, text_right - text_left)

            name_font = _scaled_font(
                opt.font, -0.5,
                weight=QFont.Weight.DemiBold if visible else QFont.Weight.Normal,
            )
            name_fm = QFontMetrics(name_font)
            sub_font = _scaled_font(opt.font, -2.1, weight=QFont.Weight.Normal)
            sub_fm = QFontMetrics(sub_font)
            is_computed = bool(index.data(_SEL_COMPUTED_ROLE))
            disambig = str(index.data(_SEL_DISAMBIG_ROLE) or "").strip() if workspace else ""
            disp_name = f"ƒ {name}" if is_computed else name
            if workspace and hovered and not bool(view.property("dragLocked")) and avail_w > 42:
                self._paint_drag_grip(painter, text_right - 5, r.center().y(), pal.text_muted)
                text_right -= 9
                avail_w = max(0, text_right - text_left)

            # 构建右侧轻量后缀（优先保留同名信号区分来源，窄宽时集中展示单位）
            meta_parts: list[str] = []
            if disambig:
                meta_parts.append(disambig)
            if workspace and concentrated_unit and show_units and unit:
                meta_parts.append(f"[{unit}]")
            suffix_txt = f" {' · '.join(meta_parts)}" if meta_parts else ""
            suffix_w = min(max(0, avail_w // 2), sub_fm.horizontalAdvance(suffix_txt)) if suffix_txt else 0
            name_budget = max(16, avail_w - suffix_w) if suffix_w > 0 else avail_w

            painter.setFont(name_font)
            if calc_error:
                painter.setPen(QColor(pal.error))
            elif missing_reason or not visible:
                painter.setPen(QColor(pal.text_muted))
            else:
                painter.setPen(QColor(pal.text_primary))
            elided_label = name_fm.elidedText(disp_name, Qt.TextElideMode.ElideRight, name_budget)
            painter.drawText(
                QRect(text_left, r.top(), name_budget, r.height()),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                elided_label,
            )
            if suffix_w > 0:
                drawn_nw = min(name_budget, name_fm.horizontalAdvance(elided_label))
                sx = text_left + drawn_nw + 2
                sw = max(0, text_right - sx)
                if sw >= 14:
                    painter.setFont(sub_font)
                    painter.setPen(QColor(pal.text_muted))
                    painter.drawText(
                        QRect(sx, r.top(), sw, r.height()),
                        int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                        sub_fm.elidedText(suffix_txt.strip(), Qt.TextElideMode.ElideRight, sw),
                    )

        painter.restore()

    @staticmethod
    def _paint_drag_grip(painter: QPainter, x: int, cy: int, color_hex: str) -> None:
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        col = QColor(color_hex)
        col.setAlpha(155)
        painter.setBrush(col)
        for dx in (0, 3):
            for dy in (-4, 0, 4):
                painter.drawEllipse(QPointF(float(x + dx), float(cy + dy)), 1.0, 1.0)
        painter.restore()


class _SelectedSignalList(QListWidget):
    """支持内部拖拽排序、从 DBC 树拖入信号、点击热区与 Delete 键移除的已选信号列表。"""

    visibility_toggled = Signal(str, bool)
    color_pick_requested = Signal(str)
    style_requested = Signal(str)
    style_requested_at = Signal(str, QPoint)
    menu_requested_at = Signal(str, QPoint)
    remove_requested = Signal(list)
    signal_selected = Signal(str)
    signal_hovered = Signal(str)
    signal_double_clicked = Signal(str)
    signals_dropped = Signal(list, int)
    order_changed = Signal(list)
    cross_lane_drop_requested = Signal(object, object)
    # 图例分组折叠/展开（仅影响图例展示；不触碰波形显隐）
    group_collapse_changed = Signal(str, bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("selectedSignalsList")
        self.setItemDelegate(_SelectedSignalDelegate(self))
        # 分组栏比信号行矮，不能再声明所有行等高
        self.setUniformItemSizes(False)
        self.setAlternatingRowColors(False)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self._hover_row: int = -1
        self._hover_part: str = ""
        self._hovered_key: str = ""
        self._drop_active: bool = False
        self._show_units: bool = True
        self._val_col_w: int | None = None
        self._drag_lock_reason: str = ""
        self._press_pos: QPoint | None = None
        self._pressed_group_row: int = -1
        self._drag_started: bool = False
        self.canonical_order_provider = None
        self.library_signal_info = None
        self._drop_overlay = DropPreviewOverlay(self.viewport())
        self.model().rowsMoved.connect(self._on_internal_rows_moved)

    def set_drag_locked(self, locked: bool, reason: str = "") -> None:
        flag = bool(locked)
        self._drag_lock_reason = str(reason or "") if flag else ""
        self.setProperty("dragLocked", flag)
        if not bool(self.property("workspaceColumns")):
            self.setDragEnabled(not flag)
        self.viewport().update()

    def drag_lock_reason(self) -> str:
        return self._drag_lock_reason

    def val_col_width(self) -> int | None:
        return self._val_col_w

    def set_val_col_width(self, width: int | None) -> None:
        normalized = None if width is None else max(44, min(360, int(width)))
        if normalized == self._val_col_w:
            return
        self._val_col_w = normalized
        self.viewport().update()

    @staticmethod
    def is_group_header(item: QListWidgetItem | None) -> bool:
        return item is not None and bool(str(item.data(_SEL_GROUP_HEADER_ROLE) or "").strip())

    def _group_member_items(self, header_item: QListWidgetItem) -> list[QListWidgetItem]:
        """返回紧跟在分组栏之后、直到下一个分组栏/未分组信号前的同组成员。"""
        out: list[QListWidgetItem] = []
        start = self.row(header_item)
        if start < 0:
            return out
        for i in range(start + 1, self.count()):
            it = self.item(i)
            if it is None:
                continue
            if self.is_group_header(it) or not str(it.data(_SEL_GROUP_ROLE) or "").strip():
                break
            out.append(it)
        return out

    def set_group_collapsed(self, group_name: str, collapsed: bool) -> None:
        """设置某共轴组的图例折叠态（仅隐藏/显示成员行，不改信号显隐）。"""
        name = str(group_name or "").strip()
        if not name:
            return
        for i in range(self.count()):
            it = self.item(i)
            if it is not None and str(it.data(_SEL_GROUP_HEADER_ROLE) or "").strip() == name:
                flag = bool(collapsed)
                it.setData(_SEL_GROUP_COLLAPSED_ROLE, flag)
                for member in self._group_member_items(it):
                    member.setHidden(flag)
                self.viewport().update()
                self.group_collapse_changed.emit(name, flag)
                return

    def toggle_group(self, header_item: QListWidgetItem) -> None:
        name = str(header_item.data(_SEL_GROUP_HEADER_ROLE) or "").strip()
        if not name:
            return
        collapsed = not bool(header_item.data(_SEL_GROUP_COLLAPSED_ROLE))
        self.set_group_collapsed(name, collapsed)

    def _signal_order_index(self, row: int) -> int:
        """把含分组栏的视觉行号换算成已选信号序号（拖入插入点用）。"""
        if row < 0:
            return 0
        idx = 0
        limit = min(int(row), self.count())
        for i in range(limit):
            it = self.item(i)
            if it is not None and str(it.data(_SEL_KEY_ROLE) or "").strip():
                idx += 1
        return idx

    def _hit_part(self, item: QListWidgetItem, pos: QPoint) -> str:
        if self.is_group_header(item):
            return "header"
        rect = self.visualItemRect(item)
        workspace = bool(self.property("workspaceColumns"))
        if workspace:
            if self.property("compareRows") and not self.property("wideCompare"):
                rect = QRect(rect.left(), rect.top() + 1, rect.width(), 21)
        elif self.property("compareRows"):
            rect.setHeight(_SelectedSignalDelegate.ROW_H)
        if _SelectedSignalDelegate.check_rect(rect).adjusted(-3, -4, 3, 4).contains(pos):
            return "check"
        if _SelectedSignalDelegate.dot_rect(rect).adjusted(-2, -4, 2, 4).contains(pos):
            return "dot"
        if not workspace:
            if _SelectedSignalDelegate.gear_rect(rect).adjusted(-2, -3, 2, 3).contains(pos):
                return "gear"
            if _SelectedSignalDelegate.remove_rect(rect).adjusted(-2, -3, 2, 3).contains(pos):
                return "remove"
        return "body"

    def _on_internal_rows_moved(self, *_args) -> None:
        keys = [
            str(self.item(i).data(_SEL_KEY_ROLE) or "")
            for i in range(self.count())
            if self.item(i) is not None
        ]
        keys = [k for k in keys if k]
        if keys:
            self.order_changed.emit(keys)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self._pressed_group_row = -1
        self._press_pos = None
        self._drag_started = False
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            item = self.itemAt(pos)
            if item is not None:
                if self.is_group_header(item):
                    if bool(self.property("workspaceColumns")):
                        self._pressed_group_row = self.row(item)
                        self._press_pos = QPoint(pos)
                    else:
                        self.toggle_group(item)
                    event.accept()
                    return
                key = str(item.data(_SEL_KEY_ROLE) or "")
                part = self._hit_part(item, pos)
                if part == "check" and key:
                    cur = bool(item.data(_SEL_VIS_ROLE))
                    self.visibility_toggled.emit(key, not cur)
                    event.accept()
                    return
                if part == "dot" and key:
                    self.color_pick_requested.emit(key)
                    event.accept()
                    return
                if part == "gear" and key:
                    self.signal_selected.emit(key)
                    rect = self.visualItemRect(item)
                    gr = _SelectedSignalDelegate.gear_rect(rect)
                    gpos = self.viewport().mapToGlobal(gr.center())
                    self.menu_requested_at.emit(key, gpos)
                    event.accept()
                    return
                if part == "remove" and key:
                    self.remove_requested.emit([key])
                    event.accept()
                    return
                if key:
                    if bool(self.property("workspaceColumns")):
                        self._press_pos = QPoint(pos)
                    self.signal_selected.emit(key)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._pressed_group_row >= 0
            and not self._drag_started
        ):
            pos = event.position().toPoint()
            item = self.itemAt(pos)
            pressed_item = self.item(self._pressed_group_row)
            self._pressed_group_row = -1
            self._press_pos = None
            if item is not None and item is pressed_item and self.is_group_header(item):
                self.toggle_group(item)
                event.accept()
                return
        self._pressed_group_row = -1
        self._press_pos = None
        self._drag_started = False
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            item = self.itemAt(pos)
            if item is not None:
                if self.is_group_header(item):
                    event.accept()
                    return
                part = self._hit_part(item, pos)
                key = str(item.data(_SEL_KEY_ROLE) or "")
                if part == "body" and key:
                    self.signal_double_clicked.emit(key)
                    event.accept()
                    return
                if part in ("check", "dot", "gear", "remove"):
                    event.accept()
                    return
        super().mouseDoubleClickEvent(event)

    _PART_TOOLTIPS: dict[str, tuple[str, str]] = {
        "check": ("显示 / 隐藏曲线", "Show / hide curve"),
        "dot": ("修改曲线颜色", "Change curve color"),
        "gear": ("曲线样式 / Y 轴 / 异常值设置", "Curve style / Y axis / outlier filter"),
        "remove": ("移出已选信号", "Remove signal"),
    }

    def viewportEvent(self, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.ToolTip:
            pos = event.pos()
            item = self.itemAt(pos)
            if item is not None:
                is_en = i18n.current_language() == "en"
                if self.is_group_header(item):
                    name = str(item.data(_SEL_GROUP_HEADER_ROLE) or "")
                    count = int(item.data(_SEL_GROUP_COUNT_ROLE) or 0)
                    tip = (
                        f"{name} · {count} signals (click to collapse / expand)"
                        if is_en
                        else f"{name} · {count} 条信号（点击折叠 / 展开）"
                    )
                    QToolTip.showText(event.globalPos(), tip, self.viewport())
                    return True
                part = self._hit_part(item, pos)
                pair = self._PART_TOOLTIPS.get(part)
                if pair:
                    QToolTip.showText(event.globalPos(), pair[1] if is_en else pair[0], self.viewport())
                    return True
        return super().viewportEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position().toPoint()
        if (
            bool(self.property("workspaceColumns"))
            and (event.buttons() & Qt.MouseButton.LeftButton)
            and self._press_pos is not None
            and not self._drag_started
            and (pos - self._press_pos).manhattanLength() >= QApplication.startDragDistance()
        ):
            self._drag_started = True
            self._start_workbench_drag()
            self._pressed_group_row = -1
            self._press_pos = None
            return
        item = self.itemAt(pos)
        new_row = self.row(item) if item is not None else -1
        new_part = self._hit_part(item, pos) if item is not None else ""
        new_key = str(item.data(_SEL_KEY_ROLE) or "") if item is not None else ""
        if new_part in ("check", "dot", "gear", "remove", "header"):
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        if new_row != self._hover_row or new_part != self._hover_part:
            self._hover_row = new_row
            self._hover_part = new_part
            QToolTip.hideText()
            self.viewport().update()
        if new_key != self._hovered_key:
            self._hovered_key = new_key
            self.signal_hovered.emit(new_key)
        if not bool(self.property("workspaceColumns")):
            super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        if self._hover_row != -1 or self._hover_part:
            self._hover_row = -1
            self._hover_part = ""
            self.viewport().update()
        if self._hovered_key:
            self._hovered_key = ""
            self.signal_hovered.emit("")
        super().leaveEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            keys = [
                str(it.data(_SEL_KEY_ROLE) or "")
                for it in self.selectedItems()
                if it is not None and not it.isHidden() and it.data(_SEL_KEY_ROLE)
            ]
            if keys:
                self.remove_requested.emit(keys)
                event.accept()
                return
        super().keyPressEvent(event)

    @staticmethod
    def _decode_signal_mime(mime: QMimeData) -> list[str]:
        if not mime.hasFormat(SIGNAL_DRAG_MIME):
            return []
        try:
            raw = bytes(mime.data(SIGNAL_DRAG_MIME)).decode("utf-8")
            parsed = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            return []
        if not isinstance(parsed, list):
            return []
        return [str(k) for k in parsed if k]

    def _build_drag_payload(self) -> DragPayload | None:
        if self._pressed_group_row >= 0:
            header = self.item(self._pressed_group_row)
            if header is not None and self.is_group_header(header):
                gname = str(header.data(_SEL_GROUP_HEADER_ROLE) or "").strip()
                members = [
                    str(m.data(_SEL_KEY_ROLE) or "")
                    for m in self._group_member_items(header)
                    if m is not None and m.data(_SEL_KEY_ROLE)
                ]
                if gname and members:
                    return DragPayload(kind="group", keys=members, group_name=gname)
        keys = [
            str(it.data(_SEL_KEY_ROLE) or "")
            for it in self.selectedItems()
            if it is not None and not it.isHidden() and it.data(_SEL_KEY_ROLE)
        ]
        if not keys and self._press_pos is not None:
            it = self.itemAt(self._press_pos)
            if it is not None and it.data(_SEL_KEY_ROLE):
                keys = [str(it.data(_SEL_KEY_ROLE))]
        if not keys:
            return None
        # Preserve canonical visual order among selected rows
        sel_set = set(keys)
        ordered = [
            str(self.item(i).data(_SEL_KEY_ROLE))
            for i in range(self.count())
            if self.item(i) is not None and str(self.item(i).data(_SEL_KEY_ROLE) or "") in sel_set
        ]
        return DragPayload(kind="signals", keys=ordered or keys)

    def _start_workbench_drag(self) -> None:
        payload = self._build_drag_payload()
        if payload is None:
            return
        mime = QMimeData()
        mime.setData(WORKBENCH_DRAG_MIME, payload.encode())
        mime.setData(SIGNAL_DRAG_MIME, json.dumps(payload.keys, ensure_ascii=False).encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        try:
            drag.exec(Qt.DropAction.MoveAction)
        finally:
            self._drop_overlay.clear()

    def _collect_visual_rows(self) -> tuple[list[VisualRowInfo], list[str], dict[str, str], dict[str, bool], dict[str, str]]:
        rows: list[VisualRowInfo] = []
        group_of_key: dict[str, str] = {}
        enum_of_key: dict[str, bool] = {}
        missing_of_key: dict[str, str] = {}
        fallback_order: list[str] = []
        for i in range(self.count()):
            it = self.item(i)
            if it is None:
                continue
            if self.is_group_header(it):
                gname = str(it.data(_SEL_GROUP_HEADER_ROLE) or "").strip()
                if not it.isHidden():
                    rows.append(
                        VisualRowInfo(
                            row_index=i,
                            rect=self.visualItemRect(it),
                            is_header=True,
                            key="",
                            group_name=gname,
                            label=gname,
                            collapsed=bool(it.data(_SEL_GROUP_COLLAPSED_ROLE)),
                        )
                    )
                continue
            k = str(it.data(_SEL_KEY_ROLE) or "")
            if not k:
                continue
            fallback_order.append(k)
            g = str(it.data(_SEL_GROUP_ROLE) or "").strip()
            group_of_key[k] = g
            enum_of_key[k] = bool(it.data(_SEL_HAS_ENUM_ROLE))
            missing_of_key[k] = str(it.data(_SEL_MISSING_REASON_ROLE) or "").strip()
            if not it.isHidden():
                nm = str(it.data(_SEL_NAME_ROLE) or k)
                dis = str(it.data(_SEL_DISAMBIG_ROLE) or "").strip()
                rows.append(
                    VisualRowInfo(
                        row_index=i,
                        rect=self.visualItemRect(it),
                        is_header=False,
                        key=k,
                        group_name=g,
                        label=f"{nm} ({dis})" if dis else nm,
                    )
                )
        canonical = (
            list(self.canonical_order_provider())
            if callable(self.canonical_order_provider)
            else fallback_order
        )
        return rows, canonical, group_of_key, enum_of_key, missing_of_key

    def evaluate_drop_at(self, pos: QPoint, payload: DragPayload) -> DropDecision:
        rows, canonical, group_of_key, enum_of_key, missing_of_key = self._collect_visual_rows()
        if payload.kind == "library" and self.library_signal_info:
            for key in payload.keys:
                enum_of_key[key], missing_of_key[key] = self.library_signal_info(key)
                if missing_of_key[key]:
                    return DropDecision(False, "noop", reason=(
                        "Source unavailable" if i18n.current_language() == "en" else "信号来源不可用"
                    ))
        return evaluate_drop_target(
            rows,
            pos,
            payload,
            canonical_order=canonical,
            group_of_key=group_of_key,
            enum_of_key=enum_of_key,
            missing_of_key=missing_of_key,
            drag_locked_reason=self._drag_lock_reason,
        )

    def _decode_drag_payload(self, mime: QMimeData) -> DragPayload | None:
        if mime.hasFormat(WORKBENCH_DRAG_MIME):
            return DragPayload.decode(bytes(mime.data(WORKBENCH_DRAG_MIME)))
        if mime.hasFormat(SIGNAL_DRAG_MIME):
            keys = self._decode_signal_mime(mime)
            if keys:
                return DragPayload(kind="library", keys=keys)
        return None

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if bool(self.property("workspaceColumns")):
            payload = self._decode_drag_payload(event.mimeData())
            if payload is not None:
                self._drop_active = True
                self.setProperty("dropActive", True)
                dec = self.evaluate_drop_at(event.position().toPoint(), payload)
                self._drop_overlay.set_decision(dec)
                event.acceptProposedAction()
                return
            event.ignore()
            return
        if event.mimeData().hasFormat(SIGNAL_DRAG_MIME):
            self._drop_active = True
            self.setProperty("dropActive", True)
            self.style().unpolish(self)
            self.style().polish(self)
            event.acceptProposedAction()
            return
        if event.source() is self:
            super().dragEnterEvent(event)
            return
        event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if bool(self.property("workspaceColumns")):
            payload = self._decode_drag_payload(event.mimeData())
            if payload is not None:
                dec = self.evaluate_drop_at(event.position().toPoint(), payload)
                self._drop_overlay.set_decision(dec)
                event.acceptProposedAction()
                return
            self._drop_overlay.clear()
            event.ignore()
            return
        if event.mimeData().hasFormat(SIGNAL_DRAG_MIME):
            event.acceptProposedAction()
            return
        if event.source() is self:
            super().dragMoveEvent(event)
            return
        event.ignore()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self._drop_overlay.clear()
        if self._drop_active:
            self._drop_active = False
            self.setProperty("dropActive", False)
            self.style().unpolish(self)
            self.style().polish(self)
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        self._drop_overlay.clear()
        if self._drop_active:
            self._drop_active = False
            self.setProperty("dropActive", False)
            self.style().unpolish(self)
            self.style().polish(self)
        if bool(self.property("workspaceColumns")):
            payload = self._decode_drag_payload(event.mimeData())
            if payload is not None:
                dec = self.evaluate_drop_at(event.position().toPoint(), payload)
                if dec.allowed and dec.action not in ("noop", "locked"):
                    self.cross_lane_drop_requested.emit(dec, payload)
                    event.acceptProposedAction()
                    return
            event.ignore()
            return
        if event.mimeData().hasFormat(SIGNAL_DRAG_MIME):
            keys = self._decode_signal_mime(event.mimeData())
            if keys:
                item = self.itemAt(event.position().toPoint())
                visual_row = self.row(item) if item is not None else self.count()
                # signals_dropped 的插入点语义是“已选信号序号”，分组栏不占序号
                self.signals_dropped.emit(keys, self._signal_order_index(visual_row))
                event.acceptProposedAction()
                return
            event.ignore()
            return
        if event.source() is self:
            super().dropEvent(event)
            self._on_internal_rows_moved()
            return
        event.ignore()
