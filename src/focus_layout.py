"""Pure geometry and relationship model for the focus-tree editor.

Coordinates are game cells, independent of Tk pixels, zoom, and viewport offsets.
The caller remains responsible for confirming drafts before committing updates.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext
import math
from typing import Iterable

import hoi4modstudio as core


@dataclass(frozen=True)
class FocusEdge:
    kind: str
    source: str
    target: str
    group: int = 0


@dataclass
class FocusLayout:
    nodes: dict[str, dict]
    positions: dict[str, tuple[float, float]]
    children: dict[str, set[str]]
    edges: list[FocusEdge]
    errors: list[str]

    def affected(self, selected: Iterable[str]) -> set[str]:
        """Return selected nodes and all relative descendants, tolerating cycles."""
        pending = [key for key in selected if key in self.nodes]
        result: set[str] = set()
        while pending:
            key = pending.pop()
            if key in result:
                continue
            result.add(key)
            pending.extend(self.children.get(key, ()))
        return result

    def move_roots(self, selected: Iterable[str]) -> set[str]:
        """Move each relative branch once; a selected ancestor carries its children.

        A selected node inside a relative cycle is excluded as its own descendant.
        Thus malformed cyclic branches never receive ambiguous partial movements.
        """
        roots = {key for key in selected if key in self.nodes}
        pending = [child for key in roots for child in self.children.get(key, ())]
        visited: set[str] = set()
        while pending:
            key = pending.pop()
            if key in visited:
                continue
            visited.add(key)
            roots.discard(key)
            pending.extend(self.children.get(key, ()))
        return roots


def _number(value) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def compute_layout(focuses) -> FocusLayout:
    """Resolve relative positions iteratively in O(nodes + relationships + source).

    The first occurrence of a duplicate ID wins. Broken parents are treated as
    absent. Each member of a relative cycle falls back to its own local position.
    Unknown prerequisite/exclusion sources remain visible as diagnostic edges.
    Input dictionaries and lists are never modified.
    """
    nodes: dict[str, dict] = {}
    errors: list[str] = []
    reported: set[str] = set()

    def report(text: str):
        if text not in reported:
            reported.add(text)
            errors.append(text)

    if not isinstance(focuses, (list, tuple)):
        return FocusLayout({}, {}, {}, [], ["NF一覧の形式が不正です。"])
    for index, focus in enumerate(focuses):
        if not isinstance(focus, dict):
            report(f"NF {index + 1}: データの形式が不正です。")
            continue
        key = focus.get("id")
        if not isinstance(key, str) or not key.strip():
            report(f"NF {index + 1}: IDがありません。")
            continue
        if key in nodes:
            report(f"{key}: NF IDが重複しています。先頭の定義を表示します。")
            continue
        nodes[key] = dict(focus)

    children: dict[str, set[str]] = {key: set() for key in nodes}
    parents: dict[str, str | None] = {}
    local: dict[str, tuple[float, float]] = {}
    edges: list[FocusEdge] = []
    exclusive_pairs: set[tuple[str, str]] = set()
    for key, focus in nodes.items():
        values = []
        for axis in ("x", "y"):
            number = _number(focus.get(axis, 0))
            if number is None:
                report(f"{key}: {axis}座標が不正なため0として表示します。")
                number = 0.0
            values.append(number)
        local[key] = (values[0], values[1])
        parent = focus.get("relativeId", "")
        if parent is None:
            parent = ""
        if not isinstance(parent, str):
            report(f"{key}: 相対配置の親IDが不正です。")
            parent = ""
        parents[key] = parent if parent in nodes else None
        if parent:
            edges.append(FocusEdge("relative", parent, key))
            if parent in nodes:
                children[parent].add(key)
            else:
                report(f"{key}: 相対配置の親NF {parent} が見つかりません。")

        try:
            groups = core.focus_prerequisite_groups(focus)
        except (TypeError, ValueError, KeyError, AttributeError, RecursionError):
            report(f"{key}: 元の前提条件を読み取れません。登録済みの前提IDを表示します。")
            flat = focus.get("prereqs", [])
            groups = [flat] if isinstance(flat, list) else []
        for group_index, group in enumerate(groups):
            if not isinstance(group, (list, tuple)):
                report(f"{key}: 前提条件グループの形式が不正です。")
                continue
            valid, seen = [], set()
            for source in group:
                if not isinstance(source, str) or not source:
                    report(f"{key}: 前提NFのIDが不正です。")
                elif source not in seen:
                    valid.append(source)
                    seen.add(source)
            kind = "alternative" if len(valid) > 1 else "required"
            for source in valid:
                edges.append(FocusEdge(kind, source, key, group_index))
                if source not in nodes:
                    report(f"{key}: 前提NF {source} が見つかりません。")
        exclusions = focus.get("mutualExclusives", [])
        if not isinstance(exclusions, (list, tuple)):
            report(f"{key}: 排他NF一覧の形式が不正です。")
            exclusions = []
        for target in exclusions:
            if not isinstance(target, str) or not target:
                report(f"{key}: 排他NFのIDが不正です。")
                continue
            if target == key:
                report(f"{key}: 自身が排他NFに指定されています。")
                continue
            pair = tuple(sorted((key, target)))
            if pair not in exclusive_pairs:
                exclusive_pairs.add(pair)
                edges.append(FocusEdge("exclusive", pair[0], pair[1]))
            if target not in nodes:
                report(f"{key}: 排他NF {target} が見つかりません。")

    positions: dict[str, tuple[float, float]] = {}
    for start in nodes:
        if start in positions:
            continue
        path: list[str] = []
        path_index: dict[str, int] = {}
        current: str | None = start
        while current is not None and current not in positions:
            if current in path_index:
                cycle = path[path_index[current]:]
                report("相対配置が循環しています: " + " → ".join([*cycle, current]))
                for key in cycle:
                    positions[key] = local[key]
                break
            path_index[current] = len(path)
            path.append(current)
            current = parents[current]
        for key in reversed(path):
            if key in positions:
                continue
            parent = parents[key]
            if parent is None:
                positions[key] = local[key]
                continue
            absolute = (positions[parent][0] + local[key][0], positions[parent][1] + local[key][1])
            if not all(math.isfinite(value) for value in absolute):
                report(f"{key}: 絶対座標が大きすぎるためローカル座標で表示します。")
                positions[key] = local[key]
            else:
                positions[key] = absolute
    return FocusLayout(nodes, positions, children, edges, errors)


def _coordinate_text(value: Decimal) -> str:
    if value.is_zero():
        return "0"
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def movement_updates(layout: FocusLayout, selected: Iterable[str], dx, dy) -> dict[str, tuple[str, str]]:
    """Return new local coordinates for movement roots, without changing input.

    Nonfinite/invalid deltas and zero movement are harmless no-ops. Decimal sums
    retain fractional coordinates instead of the old int() truncation on release.
    """
    shift_x, shift_y = _number(dx), _number(dy)
    if shift_x is None or shift_y is None or (shift_x == 0 and shift_y == 0):
        return {}
    result: dict[str, tuple[str, str]] = {}
    with localcontext() as context:
        # Finite Python floats have at most 309 integer and 324 fractional places.
        context.prec = 700
        offset_x, offset_y = Decimal(str(shift_x)), Decimal(str(shift_y))
        for key in layout.move_roots(selected):
            focus = layout.nodes[key]
            x = _number(focus.get("x", 0))
            y = _number(focus.get("y", 0))
            new_x = Decimal(str(0.0 if x is None else x)) + offset_x
            new_y = Decimal(str(0.0 if y is None else y)) + offset_y
            if math.isfinite(float(new_x)) and math.isfinite(float(new_y)):
                result[key] = (_coordinate_text(new_x), _coordinate_text(new_y))
    return result
