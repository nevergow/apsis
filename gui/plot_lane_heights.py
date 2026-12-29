"""Independent lane-height state, separator hit-testing, and drag resizing (Roadmap 3.8)."""
from __future__ import annotations

import math

from PySide6.QtCore import QRectF

MIN_LANE_HEIGHT: float = 48.0


class LaneHeightState:
    """Stores relative lane-height weights so resized lanes keep proportions across resizes and repaints."""

    def __init__(self, min_height: float = MIN_LANE_HEIGHT) -> None:
        self._min_height = max(40.0, float(min_height))
        self._weights: dict[str, float] = {}

    @property
    def min_height(self) -> float:
        return self._min_height

    def has_custom(self, lane_ids: list[str] | None = None) -> bool:
        if lane_ids is None:
            return bool(self._weights)
        if not lane_ids:
            return False
        even = 1.0 / len(lane_ids)
        return any(abs(self._weights.get(lid, even) - even) > 1e-6 for lid in lane_ids)

    def reset_equal(self, lane_ids: list[str] | None = None) -> bool:
        if lane_ids is None:
            changed = bool(self._weights)
            self._weights.clear()
            return changed
        changed = False
        for lid in lane_ids:
            if lid in self._weights:
                self._weights.pop(lid, None)
                changed = True
        return changed

    def heights_for(self, lane_ids: list[str], total_height: float) -> list[float]:
        """Use fractions of the unmodified viewport, never of the expanded canvas.

        Historical ratios summing to one still fill the view. Independent resizing
        allows the sum to exceed one (scroll) or fall below one (free space).
        """
        if not lane_ids:
            return []
        base = max(float(len(lane_ids)), float(total_height))
        even = 1.0 / len(lane_ids)
        minimum = min(self._min_height, base * even)
        return [max(minimum, base * self._weights.get(lid, even)) for lid in lane_ids]

    def apply_drag(
        self,
        lane_ids: list[str],
        orig_heights: list[float],
        sep_idx: int,
        dy: float,
        *,
        base_height: float | None = None,
    ) -> list[float]:
        """Resize only the lane above the dragged edge, relative to the press snapshot."""
        heights = list(orig_heights)
        if not 0 <= sep_idx < len(lane_ids) or len(heights) != len(lane_ids):
            return heights
        base = base_height
        if base is None:
            # The original heights may already include earlier independent drags.
            even = 1.0 / len(lane_ids)
            base = sum(heights) / sum(self._weights.get(lid, even) for lid in lane_ids)
        if base <= 0 or not math.isfinite(base) or not math.isfinite(dy):
            return heights
        lid = lane_ids[sep_idx]
        heights[sep_idx] = max(self._min_height, heights[sep_idx] + dy)
        weight = heights[sep_idx] / base
        if math.isclose(weight, 1.0 / len(lane_ids)):
            self._weights.pop(lid, None)
        else:
            self._weights[lid] = weight
        return heights

    def to_dict(self) -> dict[str, float]:
        return {k: round(float(v), 6) for k, v in self._weights.items() if math.isfinite(v) and v > 0}

    def load_dict(self, data: dict | None) -> None:
        self._weights.clear()
        if not isinstance(data, dict):
            return
        for k, v in data.items():
            try:
                fv = float(v)
            except (TypeError, ValueError):
                continue
            if math.isfinite(fv) and fv > 0:
                self._weights[str(k)] = fv


def hit_separator(rects: list[QRectF], y: float, tol: float = 5.0) -> int | None:
    """Hit the bottom edge of a lane, including the last lane."""
    best_idx: int | None = None
    best_dist = float(tol) + 1e-6
    for i, rect in enumerate(rects):
        boundary = rect.bottom()
        if i + 1 < len(rects):
            boundary = 0.5 * (boundary + rects[i + 1].top())
        dist = abs(float(y) - boundary)
        if dist <= best_dist:
            best_dist = dist
            best_idx = i
    return best_idx
