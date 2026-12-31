"""Waveform query scope for a scrolling canvas, plus pixel-independent cursor samples.

The canvas supplies public Qt geometry, active keys and the current display
range. No session activation, pyramid ownership or widget state is changed here.
"""
from __future__ import annotations

from math import inf, isfinite, nextafter

from PySide6.QtCore import QPoint, QRect, QRectF

try:
    from plot_format import SeriesCache
    from plot_transport import query_view
except ImportError:
    from gui.plot_format import SeriesCache
    from gui.plot_transport import query_view


def viewport_rect(canvas, scroll) -> QRectF:
    if scroll is None:
        return QRectF(canvas.rect())
    viewport = scroll.viewport()
    origin = canvas.mapFrom(viewport, QPoint())
    return QRectF(QRect(origin, viewport.size())).intersected(QRectF(canvas.rect()))


def lane_keys(groups, clip: QRectF) -> list[str]:
    """Retain all members of an intersecting lane or common-unit group."""
    return [key for keys, rect in groups
            if rect.bottom() >= clip.top() - 2 and rect.top() <= clip.bottom() + 2
            for key in keys]


def _point_value(item, time, style, sample_at_time):
    if item is None or any(a < time < b for a, b in item.get("gaps") or ()):
        return None
    # No representable timestamp lies between the endpoints. The session
    # supplies the physical value at a hit, or raw neighbours for an empty slot.
    values = item["mean"]
    if len(values) and isfinite(values[0]):
        return float(values[0])

    left, right = item.get("left"), item.get("right")
    if style == "scatter" and left and right:
        return min((left, right), key=lambda point: abs(point[0] - time))[1]
    # Reuse the empty-window rule: interpolate lines, hold steps on the left.
    anchors = SeriesCache(item["key"], (), (), (), (), left_anchor=left, right_anchor=right)
    return sample_at_time(anchors, time, line_style=style)


def point_sampler(session, line_styles, sample_at_time, intervals=None):
    """Read all requested numeric lanes together, independent of display pixels.

    Native view_keys includes both endpoints and returns the actual neighbouring
    samples as anchors. Its window must be nonempty. Use the smallest possible
    forward span so a normal frame interval is never a display bucket.
    """
    def sample(keys, times):
        rows = {key: [] for key in keys}
        for time in times:
            result = query_view(session, time, nextafter(time, inf), 1, keys, intervals)
            series = {item["key"]: item for item in result.get("series", [])}
            for key in keys:
                rows[key].append(_point_value(series.get(key), time, line_styles.get(key, "line"),
                                              sample_at_time))
        return rows

    return sample
