"""Deciding which scene wins when triggers fire. Pure, so the UI simulator can reuse it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from ultrabarx_studio.domain.scenes import Scene

Context = dict[str, str]
"""What is true right now, by trigger kind: ``{"app": "code", "presence": "seated"}``."""


@dataclass(frozen=True, slots=True)
class Decision:
    """The outcome of one evaluation, with a plain-language explanation."""

    scene_id: str | None
    """Scene that should be active afterwards (``None`` means the Base)."""
    changed: bool
    reason: str
    matching: tuple[str, ...] = ()
    """Ids of every scene whose trigger matched, in priority order."""


def decide(
    scenes: list[Scene],
    context: Context,
    active_id: str | None,
    active_since: datetime | None,
    now: datetime,
) -> Decision:
    """Pick the scene to run. ``scenes`` is in priority order (first wins).

    A matching scene higher in the list beats lower ones; the active scene's hold time stops
    anything else switching it away early; with no match the current scene stays.
    """
    matching = tuple(s.id for s in scenes if any(t.matches(context) for t in s.triggers))
    if not matching:
        return Decision(active_id, False, "No scene trigger matches, so nothing changes.", matching)
    winner = next(s for s in scenes if s.id == matching[0])
    if winner.id == active_id:
        return Decision(active_id, False, f"{winner.name} is already active.", matching)
    active = next((s for s in scenes if s.id == active_id), None)
    if active is not None and active.hold_minutes > 0 and active_since is not None:
        remaining = timedelta(minutes=active.hold_minutes) - (now - active_since)
        if remaining > timedelta(0):
            minutes = max(1, round(remaining.total_seconds() / 60))
            return Decision(
                active_id,
                False,
                f"{winner.name} matched, but {active.name} is held for {minutes} more minute"
                f"{'' if minutes == 1 else 's'}.",
                matching,
            )
    reason = f"{winner.name} matches"
    if len(matching) > 1:
        others = ", ".join(next(s.name for s in scenes if s.id == i) for i in matching[1:])
        reason += f" and wins over {others} because it is higher in the priority list"
    return Decision(winner.id, True, reason + ".", matching)
