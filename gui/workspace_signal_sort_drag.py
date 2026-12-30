"""Drag previews and lane membership transitions for the current signal list."""
from __future__ import annotations

from dataclasses import dataclass
import json

from PySide6.QtCore import QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QWidget

try:
    import i18n
    import theme_tokens
except ImportError:
    from gui import i18n, theme_tokens


def _text(zh: str, en: str) -> str:
    return en if i18n.current_language() == "en" else zh


WORKBENCH_DRAG_MIME = "application/x-fast-blf-workbench-drag"


@dataclass
class DragPayload:
    """Structured drag payload for internal current-signal or group drags."""

    kind: str  # "signals" | "group" | "library"
    keys: list[str]
    group_name: str = ""

    def encode(self) -> bytes:
        return json.dumps(
            {"kind": self.kind, "keys": self.keys, "group_name": self.group_name},
            ensure_ascii=False,
        ).encode("utf-8")

    @classmethod
    def decode(cls, raw: bytes) -> "DragPayload | None":
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        if not isinstance(obj, dict):
            return None
        kind = str(obj.get("kind") or "")
        keys = obj.get("keys")
        if not isinstance(keys, list) or not all(isinstance(k, str) and k for k in keys):
            return None
        keys = list(dict.fromkeys(keys))
        gname = str(obj.get("group_name") or "").strip()
        if kind not in ("signals", "group", "library") or not keys:
            return None
        return cls(kind=kind, keys=keys, group_name=gname)


@dataclass
class VisualRowInfo:
    """Geometry and semantic metadata of one visible row in ``_SelectedSignalList``."""

    row_index: int
    rect: QRect
    is_header: bool
    key: str
    group_name: str
    label: str
    collapsed: bool = False


@dataclass
class DropDecision:
    """Evaluated cross-lane or intra-group drop target with preview geometry and ownership effect."""

    allowed: bool
    action: str  # "noop" | "locked" | "move_group" | "reorder_in_group" | "insert_lane" | "merge_group" | "merge_signal"
    preview_text: str = ""
    reason: str = ""
    indicator_y: int | None = None
    highlight_rect: QRect | None = None
    anchor_key: str = ""
    place_after: bool = False
    target_group: str = ""
    target_signal: str = ""
    group_insert_index: int = -1


def evaluate_drop_target(
    rows: list[VisualRowInfo],
    pos: QPoint,
    payload: DragPayload,
    *,
    canonical_order: list[str],
    group_of_key: dict[str, str],
    enum_of_key: dict[str, bool],
    missing_of_key: dict[str, str],
    drag_locked_reason: str = "",
) -> DropDecision:
    """Classify a drag hover position into lane-gap insertion, intra-group reorder, or co-axis merge."""
    if drag_locked_reason:
        return DropDecision(allowed=False, action="locked", reason=drag_locked_reason)

    drag_set = set(payload.keys)
    if payload.kind != "library" and not drag_set.issubset(canonical_order):
        return DropDecision(False, "noop", reason=_text("信号已移除", "Signal no longer selected"))
    if payload.kind == "group" and drag_set != {
        k for k in canonical_order if group_of_key.get(k) == payload.group_name
    }:
        return DropDecision(False, "noop", reason=_text("泳道组已变化", "Lane membership changed"))
    if not rows:
        return DropDecision(
            allowed=True,
            action="insert_lane",
            preview_text=_text("↕ 添加为新泳道", "↕ Add as new lane"),
            indicator_y=6,
            place_after=True,
        )

    # Locate hovered visual row
    hit: VisualRowInfo | None = None
    for info in rows:
        if info.rect.top() <= pos.y() <= info.rect.bottom():
            hit = info
            break
    if hit is None:
        if pos.y() < rows[0].rect.top():
            first = rows[0]
            first_key = _first_key_of_visual_row(first, canonical_order, group_of_key)
            return DropDecision(
                allowed=True,
                action="move_group" if payload.kind == "group" else "insert_lane",
                preview_text=(
                    _text(f"↕ 整组移至顶部：「{payload.group_name}」", f"↕ Move group '{payload.group_name}' to top")
                    if payload.kind == "group"
                    else _text("↕ 组间插入：顶部独立泳道", "↕ Insert at top as independent lane")
                ),
                indicator_y=max(2, first.rect.top()),
                anchor_key=first_key,
                place_after=False,
            )
        last = rows[-1]
        last_key = _last_key_of_visual_row(last, canonical_order, group_of_key)
        return DropDecision(
            allowed=True,
            action="move_group" if payload.kind == "group" else "insert_lane",
            preview_text=(
                _text(f"↕ 整组移至底部：「{payload.group_name}」", f"↕ Move group '{payload.group_name}' to bottom")
                if payload.kind == "group"
                else _text("↕ 组间插入：底部独立泳道", "↕ Insert at bottom as independent lane")
            ),
            indicator_y=last.rect.bottom(),
            anchor_key=last_key,
            place_after=True,
        )

    rel_y = (pos.y() - hit.rect.top()) / max(1.0, float(hit.rect.height()))

    # Case 1: Dragging an entire co-axis group header
    if payload.kind == "group":
        src_g = payload.group_name
        if hit.group_name == src_g:
            return DropDecision(allowed=True, action="noop")
        if hit.is_header or hit.group_name:
            # Snap cleanly before or after the target co-axis group (never nest a group inside another group)
            g_rows = [r for r in rows if r.group_name == hit.group_name]
            top_r, bot_r = g_rows[0], g_rows[-1]
            g_mid = 0.5 * (top_r.rect.top() + bot_r.rect.bottom())
            if pos.y() < g_mid:
                anchor = _first_key_of_group(hit.group_name, canonical_order, group_of_key)
                return DropDecision(
                    allowed=True,
                    action="move_group",
                    preview_text=_text(f"↕ 整组移至「{hit.group_name}」上方", f"↕ Move group above '{hit.group_name}'"),
                    indicator_y=max(2, top_r.rect.top()),
                    anchor_key=anchor,
                    place_after=False,
                )
            anchor = _last_key_of_group(hit.group_name, canonical_order, group_of_key)
            return DropDecision(
                allowed=True,
                action="move_group",
                preview_text=_text(f"↕ 整组移至「{hit.group_name}」下方", f"↕ Move group below '{hit.group_name}'"),
                indicator_y=bot_r.rect.bottom(),
                anchor_key=anchor,
                place_after=True,
            )
        # Standalone target row
        if 0.30 <= rel_y <= 0.70:
            return DropDecision(
                allowed=False,
                action="move_group",
                highlight_rect=hit.rect,
                reason=_text("共轴泳道组仅支持整组在泳道间上下移动，不能嵌套进单条曲线", "Co-axis groups move as whole lanes and cannot nest into another lane"),
            )
        before = rel_y < 0.5
        return DropDecision(
            allowed=True,
            action="move_group",
            preview_text=(
                _text(f"↕ 整组移至「{hit.label}」上方", f"↕ Move group above '{hit.label}'")
                if before
                else _text(f"↕ 整组移至「{hit.label}」下方", f"↕ Move group below '{hit.label}'")
            ),
            indicator_y=max(2, hit.rect.top()) if before else hit.rect.bottom(),
            anchor_key=hit.key,
            place_after=not before,
        )

    # Case 2: Dragging signal(s) (either internal current-signal rows or from Signal Library)
    src_groups = {str(group_of_key.get(k) or "").strip() for k in payload.keys}
    single_same_group = len(src_groups) == 1 and next(iter(src_groups)) != ""
    src_group_name = next(iter(src_groups)) if single_same_group else ""

    # Hovering over a co-axis group header
    if hit.is_header:
        gname = hit.group_name
        # Top 26% of a group header -> insert BEFORE the group as an independent lane!
        if rel_y < 0.26:
            anchor = _first_key_of_group(gname, canonical_order, group_of_key)
            detaching = bool(any(group_of_key.get(k) for k in payload.keys))
            return DropDecision(
                allowed=True,
                action="insert_lane",
                preview_text=(
                    _text(f"↕ 移出共轴组，置于「{gname}」上方独立泳道", f"↕ Detach as independent lane above '{gname}'")
                    if detaching
                    else _text(f"↕ 组间插入：「{gname}」上方独立泳道", f"↕ Insert independent lane above '{gname}'")
                ),
                indicator_y=max(2, hit.rect.top()),
                anchor_key=anchor,
                place_after=False,
            )
        # If group is collapsed and bottom 26% -> insert AFTER the collapsed group as independent lane!
        if hit.collapsed and rel_y > 0.74:
            anchor = _last_key_of_group(gname, canonical_order, group_of_key)
            detaching = bool(any(group_of_key.get(k) for k in payload.keys))
            return DropDecision(
                allowed=True,
                action="insert_lane",
                preview_text=(
                    _text(f"↕ 移出共轴组，置于「{gname}」下方独立泳道", f"↕ Detach as independent lane below '{gname}'")
                    if detaching
                    else _text(f"↕ 组间插入：「{gname}」下方独立泳道", f"↕ Insert independent lane below '{gname}'")
                ),
                indicator_y=hit.rect.bottom(),
                anchor_key=anchor,
                place_after=True,
            )
        # Otherwise hovering body of group header -> merge into target co-axis group (or reorder to front if same group)
        if src_group_name == gname:
            return DropDecision(
                allowed=True,
                action="reorder_in_group",
                preview_text=_text(f"↕ 移至「{gname}」组内首位", f"↕ Move to top of '{gname}'"),
                indicator_y=hit.rect.bottom(),
                target_group=gname,
                group_insert_index=0,
            )
        incompat = coaxis_incompatibility(
            payload.keys,
            _members_of_group(gname, canonical_order, group_of_key),
            enum_of_key=enum_of_key,
            missing_of_key=missing_of_key,
        )
        if incompat:
            return DropDecision(
                allowed=False,
                action="merge_group",
                highlight_rect=hit.rect,
                target_group=gname,
                reason=incompat,
            )
        return DropDecision(
            allowed=True,
            action="merge_group",
            preview_text=_text(f"⊕ 移入共轴组「{gname}」", f"⊕ Move into co-axis group '{gname}'"),
            highlight_rect=hit.rect,
            target_group=gname,
            group_insert_index=-1,
        )

    # Hovering over a member row inside a co-axis group
    if hit.group_name:
        gname = hit.group_name
        g_members = _members_of_group(gname, canonical_order, group_of_key)
        is_last_member = bool(g_members and g_members[-1] == hit.key)
        # Bottom 26% of the LAST visible member of a group -> insert AFTER the group as an independent lane!
        if is_last_member and rel_y > 0.74:
            detaching = bool(any(group_of_key.get(k) for k in payload.keys))
            return DropDecision(
                allowed=True,
                action="insert_lane",
                preview_text=(
                    _text(f"↕ 移出「{gname}」，在下方建立独立泳道", f"↕ Detach below '{gname}' as independent lane")
                    if detaching
                    else _text(f"↕ 组间插入：「{gname}」下方独立泳道", f"↕ Insert independent lane below '{gname}'")
                ),
                indicator_y=hit.rect.bottom(),
                anchor_key=hit.key,
                place_after=True,
            )
        member_idx = g_members.index(hit.key) if hit.key in g_members else len(g_members)
        ins_idx = member_idx if rel_y < 0.5 else member_idx + 1
        if src_group_name == gname:
            if hit.key in drag_set and len(drag_set) == 1:
                return DropDecision(allowed=True, action="noop")
            return DropDecision(
                allowed=True,
                action="reorder_in_group",
                preview_text=_text(f"↕ 调整「{gname}」组内顺序（保持坐标轴与单位）", f"↕ Reorder within '{gname}' (keep axis & unit)"),
                indicator_y=hit.rect.top() if rel_y < 0.5 else hit.rect.bottom(),
                target_group=gname,
                group_insert_index=ins_idx,
            )
        incompat = coaxis_incompatibility(
            payload.keys,
            g_members,
            enum_of_key=enum_of_key,
            missing_of_key=missing_of_key,
        )
        g_rect = _union_group_rect(rows, gname) or hit.rect
        if incompat:
            return DropDecision(
                allowed=False,
                action="merge_group",
                highlight_rect=g_rect,
                target_group=gname,
                reason=incompat,
            )
        return DropDecision(
            allowed=True,
            action="merge_group",
            preview_text=_text(f"⊕ 移入共轴组「{gname}」", f"⊕ Move into co-axis group '{gname}'"),
            highlight_rect=g_rect,
            target_group=gname,
            group_insert_index=ins_idx,
        )

    # Hovering over a standalone signal row
    if hit.key in drag_set and len(drag_set) == 1:
        return DropDecision(allowed=True, action="noop")

    # Top 26% or Bottom 26% of standalone signal -> insert between lanes as independent lane
    if rel_y < 0.26 or rel_y > 0.74:
        before = rel_y < 0.26
        detaching = bool(any(group_of_key.get(k) for k in payload.keys))
        if before:
            txt = (
                _text(f"↕ 移出共轴组，置于「{hit.label}」上方独立泳道", f"↕ Detach above '{hit.label}' as independent lane")
                if detaching
                else _text(f"↕ 组间插入：「{hit.label}」上方独立泳道", f"↕ Insert independent lane above '{hit.label}'")
            )
        else:
            txt = (
                _text(f"↕ 移出共轴组，置于「{hit.label}」下方独立泳道", f"↕ Detach below '{hit.label}' as independent lane")
                if detaching
                else _text(f"↕ 组间插入：「{hit.label}」下方独立泳道", f"↕ Insert independent lane below '{hit.label}'")
            )
        return DropDecision(
            allowed=True,
            action="insert_lane",
            preview_text=txt,
            indicator_y=max(2, hit.rect.top()) if before else hit.rect.bottom(),
            anchor_key=hit.key,
            place_after=not before,
        )

    # Center 48% of standalone signal -> merge into co-axis lane with target signal
    incompat = coaxis_incompatibility(
        payload.keys,
        [hit.key],
        enum_of_key=enum_of_key,
        missing_of_key=missing_of_key,
    )
    if incompat:
        return DropDecision(
            allowed=False,
            action="merge_signal",
            highlight_rect=hit.rect,
            target_signal=hit.key,
            reason=incompat,
        )
    return DropDecision(
        allowed=True,
        action="merge_signal",
        preview_text=_text(f"⊕ 与「{hit.label}」合并为共轴泳道", f"⊕ Share Y-axis with '{hit.label}'"),
        highlight_rect=hit.rect,
        target_signal=hit.key,
    )


def apply_drop_decision(
    decision: DropDecision,
    payload: DragPayload,
    *,
    canonical_order: list[str],
    axis_groups: dict[str, list[str]],
    lane_weights: dict[str, float] | None = None,
) -> tuple[list[str], dict[str, list[str]], dict[str, float]]:
    """Pure state transition for applying a validated ``DropDecision``.

    Returns ``(new_order, new_axis_groups, updated_lane_weights)``, migrating custom lane-height weights
    whenever a standalone lane becomes a co-axis group or a 2-member group dissolves back to 1 standalone lane.
    """
    order = list(dict.fromkeys(canonical_order))
    groups = {g: [m for m in ms if m in order or m in payload.keys] for g, ms in axis_groups.items()}
    weights = dict(lane_weights or {})
    if not decision.allowed or decision.action in ("noop", "locked"):
        return order, {g: ms for g, ms in groups.items() if len(ms) >= 2}, weights

    moved = [k for k in dict.fromkeys(payload.keys) if k]
    if not moved:
        return order, {g: ms for g, ms in groups.items() if len(ms) >= 2}, weights

    if decision.action == "move_group" and payload.kind == "group":
        gname = payload.group_name
        g_members = [k for k in order if k in set(groups.get(gname, moved))]
        if not g_members:
            return order, groups, weights
        rest = [k for k in order if k not in set(g_members)]
        ins_pos = _anchor_insert_pos(rest, decision.anchor_key, decision.place_after)
        new_order = rest[:ins_pos] + g_members + rest[ins_pos:]
        return new_order, {g: ms for g, ms in groups.items() if len(ms) >= 2}, weights

    if decision.action == "reorder_in_group":
        gname = decision.target_group
        old_members = list(groups.get(gname, []))
        if not old_members:
            return order, groups, weights
        # Compute target index among remaining members
        kept = [m for m in old_members if m not in set(moved)]
        before_slice = old_members[: max(0, decision.group_insert_index)]
        adj_idx = sum(1 for m in before_slice if m not in set(moved))
        new_members = kept[:adj_idx] + [m for m in moved if m in set(old_members)] + kept[adj_idx:]
        groups[gname] = new_members
        first_pos = min((order.index(m) for m in old_members if m in order), default=len(order))
        rest = [k for k in order if k not in set(new_members)]
        new_order = rest[:first_pos] + new_members + rest[first_pos:]
        return new_order, {g: ms for g, ms in groups.items() if len(ms) >= 2}, weights

    # Detach moved keys from any previous co-axis groups first (migrating dissolving 2->1 group lane height!)
    # Compute insertion offsets before removal, including the case where
    # the anchor itself is the first/last member being detached.
    moving = set(moved)
    if decision.action == "insert_lane":
        idx = _anchor_insert_pos(order, decision.anchor_key, decision.place_after)
        pos = sum(k not in moving for k in order[:idx])
    if decision.action == "merge_group" and decision.target_group in groups:
        # Members from the destination stay in place on a mixed multi-selection.
        moved = [k for k in moved if k not in groups[decision.target_group]]
    _detach_keys_from_groups(moved, groups, weights)

    if decision.action == "insert_lane":
        rest = [k for k in order if k not in set(moved)]
        new_order = rest[:pos] + moved + rest[pos:]
        return new_order, {g: ms for g, ms in groups.items() if len(ms) >= 2}, weights

    if decision.action == "merge_group":
        gname = decision.target_group
        cur_members = [m for m in groups.get(gname, []) if m not in set(moved)]
        if decision.group_insert_index < 0 or decision.group_insert_index > len(cur_members):
            ins_m = len(cur_members)
        else:
            ins_m = decision.group_insert_index
        new_members = cur_members[:ins_m] + moved + cur_members[ins_m:]
        groups[gname] = new_members
        keep = set(new_members)
        rest = [k for k in order if k not in keep]
        first = next((i for i, k in enumerate(order) if k in cur_members), len(order))
        pos = sum(k not in keep for k in order[:first])
        new_order = rest[:pos] + new_members + rest[pos:]
        return new_order, {g: ms for g, ms in groups.items() if len(ms) >= 2}, weights

    if decision.action == "merge_signal":
        target_k = decision.target_signal
        if not target_k or target_k in set(moved):
            return order, {g: ms for g, ms in groups.items() if len(ms) >= 2}, weights
        base = target_k.rsplit("/", 1)[-1]
        new_gname = _alloc_group_name(groups, _text(f"组{len(groups) + 1}", f"Axis {len(groups) + 1}") if not base else _text(f"{base} 共轴组", f"{base} axis"))
        new_members = [target_k, *moved]
        groups[new_gname] = new_members
        if target_k in weights:
            weights[f"共轴·{new_gname}"] = weights.pop(target_k)
        rest_before = [k for k in (order[: order.index(target_k)] if target_k in order else order) if k not in set(new_members)]
        rest_after = [k for k in (order[order.index(target_k) + 1 :] if target_k in order else []) if k not in set(new_members)]
        new_order = rest_before + new_members + rest_after
        return new_order, {g: ms for g, ms in groups.items() if len(ms) >= 2}, weights

    return order, {g: ms for g, ms in groups.items() if len(ms) >= 2}, weights


def _detach_keys_from_groups(
    keys_to_remove: list[str],
    groups: dict[str, list[str]],
    weights: dict[str, float],
) -> None:
    rem_set = set(keys_to_remove)
    for gname in list(groups.keys()):
        before = groups[gname]
        after = [k for k in before if k not in rem_set]
        if len(after) == len(before):
            continue
        if len(after) >= 2:
            groups[gname] = after
        else:
            groups.pop(gname, None)
            lane_key = f"共轴·{gname}"
            if len(after) == 1 and lane_key in weights:
                weights[after[0]] = weights.pop(lane_key)


def _anchor_insert_pos(rest: list[str], anchor_key: str, place_after: bool) -> int:
    if not anchor_key or anchor_key not in rest:
        return len(rest) if place_after else 0
    idx = rest.index(anchor_key)
    return idx + 1 if place_after else idx


def _alloc_group_name(existing: dict[str, list[str]], preferred: str) -> str:
    if preferred not in existing:
        return preferred
    i = 2
    while f"{preferred} {i}" in existing:
        i += 1
    return f"{preferred} {i}"


def _members_of_group(gname: str, order: list[str], group_of_key: dict[str, str]) -> list[str]:
    return [k for k in order if str(group_of_key.get(k) or "").strip() == gname]


def _first_key_of_group(gname: str, order: list[str], group_of_key: dict[str, str]) -> str:
    ms = _members_of_group(gname, order, group_of_key)
    return ms[0] if ms else ""


def _last_key_of_group(gname: str, order: list[str], group_of_key: dict[str, str]) -> str:
    ms = _members_of_group(gname, order, group_of_key)
    return ms[-1] if ms else ""


def _first_key_of_visual_row(row: VisualRowInfo, order: list[str], group_of_key: dict[str, str]) -> str:
    if row.is_header and row.group_name:
        return _first_key_of_group(row.group_name, order, group_of_key)
    return row.key


def _last_key_of_visual_row(row: VisualRowInfo, order: list[str], group_of_key: dict[str, str]) -> str:
    if row.is_header and row.group_name:
        return _last_key_of_group(row.group_name, order, group_of_key)
    return row.key


def _union_group_rect(rows: list[VisualRowInfo], gname: str) -> QRect | None:
    g_rows = [r.rect for r in rows if r.group_name == gname]
    if not g_rows:
        return None
    out = QRect(g_rows[0])
    for r in g_rows[1:]:
        out = out.united(r)
    return out


def coaxis_incompatibility(
    src_keys: list[str],
    dst_keys: list[str],
    *,
    enum_of_key: dict[str, bool],
    missing_of_key: dict[str, str],
) -> str:
    for k in (*src_keys, *dst_keys):
        miss = str(missing_of_key.get(k) or "").strip()
        if miss:
            return _text("不兼容：包含来源缺失或不可用的信号", "Incompatible: contains unavailable signal source")
    src_enums = {bool(enum_of_key.get(k, False)) for k in src_keys}
    dst_enums = {bool(enum_of_key.get(k, False)) for k in dst_keys}
    if len(src_enums | dst_enums) > 1:
        return _text(
            "不兼容：枚举状态信号与连续数值信号不能合并共轴",
            "Incompatible: discrete enum signals and numeric signals cannot share a Y-axis",
        )
    return ""


class DropPreviewOverlay(QWidget):
    """Transparent viewport overlay painting cross-lane gap line, target merge box, and reason pill."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._decision: DropDecision | None = None
        self.hide()

    def set_decision(self, decision: DropDecision | None) -> None:
        if decision is None or (decision.action == "noop" and not decision.reason):
            self._decision = None
            self.hide()
            return
        self._decision = decision
        if self.parentWidget() is not None:
            self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.update()

    def clear(self) -> None:
        self.set_decision(None)

    def current_decision(self) -> DropDecision | None:
        return self._decision

    def paintEvent(self, _event) -> None:  # noqa: N802
        dec = self._decision
        if dec is None:
            return
        pal = theme_tokens.current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        accent = QColor(pal.accent if dec.allowed else pal.error)

        anchor_y = self.height() // 2
        if dec.indicator_y is not None:
            y = max(3, min(self.height() - 4, int(dec.indicator_y)))
            anchor_y = y
            pen = QPen(accent, 2.2)
            painter.setPen(pen)
            painter.drawLine(10, y, max(20, self.width() - 8), y)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(accent)
            painter.drawEllipse(QRectF(5.0, y - 3.5, 7.0, 7.0))
        elif dec.highlight_rect is not None:
            hr = QRectF(dec.highlight_rect).adjusted(2.0, 1.5, -2.0, -1.5)
            anchor_y = int(hr.center().y())
            fill = QColor(accent)
            fill.setAlpha(26 if dec.allowed else 32)
            pen = QPen(accent, 1.6, Qt.PenStyle.SolidLine if dec.allowed else Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(fill)
            painter.drawRoundedRect(hr, 5.0, 5.0)

        badge_txt = dec.preview_text if dec.allowed else (f"⊘ {dec.reason}" if dec.reason else "")
        if badge_txt:
            font = QFont(self.font())
            font.setPointSizeF(max(8.5, font.pointSizeF() - 1.2))
            font.setWeight(QFont.Weight.DemiBold)
            fm = QFontMetrics(font)
            max_bw = max(60, self.width() - 16)
            elided = fm.elidedText(badge_txt, Qt.TextElideMode.ElideRight, max_bw - 14)
            bw = min(max_bw, fm.horizontalAdvance(elided) + 14)
            bh = 20
            by = anchor_y - bh - 6 if anchor_y > bh + 12 else min(max(4, self.height() - bh - 4), anchor_y + 8)
            bx = max(6, min(self.width() - bw - 6, 12))
            pill = QRectF(bx, by, bw, bh)
            bg = QColor(pal.surface)
            bg.setAlpha(242)
            painter.setPen(QPen(accent, 1.1))
            painter.setBrush(bg)
            painter.drawRoundedRect(pill, 4.0, 4.0)
            painter.setFont(font)
            painter.setPen(QColor(pal.accent_soft_text if dec.allowed else pal.error))
            painter.drawText(pill.adjusted(6, 0, -6, 0), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), elided)
        painter.end()
