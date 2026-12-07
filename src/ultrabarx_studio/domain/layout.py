"""Where modules sit around the Core.

The bus says which modules are attached, not where, so the user arranges them and Studio
remembers the order, left to right.
"""

from __future__ import annotations

from collections.abc import Sequence

CORE = ""
"""Stands for the Core in an order."""


def _full(saved: Sequence[str], present: Sequence[str]) -> list[str]:
    """``saved`` without repeats, plus the Core (first) and any new modules (last)."""
    order = list(dict.fromkeys(saved))
    if CORE not in order:
        order.insert(0, CORE)
    return order + [serial for serial in present if serial not in order]


def arrange(saved: Sequence[str], present: Sequence[str]) -> list[str]:
    """The Core and the attached modules, left to right."""
    here = {CORE, *present}
    return [item for item in _full(saved, present) if item in here]


def move(saved: Sequence[str], present: Sequence[str], serial: str, by: int) -> list[str]:
    """The order to save after moving ``serial`` one place left (-1) or right (+1).

    Detached modules keep their place for when they come back.
    """
    order = _full(saved, present)
    shown = arrange(order, present)
    if serial not in shown or serial == CORE:
        return order
    target = shown.index(serial) + by
    if not 0 <= target < len(shown):
        return order
    here, there = order.index(serial), order.index(shown[target])
    order[here], order[there] = order[there], order[here]
    return order
