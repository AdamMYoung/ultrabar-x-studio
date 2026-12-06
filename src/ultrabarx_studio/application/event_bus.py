"""In-process asynchronous event bus."""

from __future__ import annotations

import inspect
from collections import defaultdict
from collections.abc import Callable
from typing import Any

import structlog

from ultrabarx_studio.domain.events import DomainEvent
from ultrabarx_studio.domain.ports import EventHandler

_log = structlog.get_logger(__name__)


class InProcessEventBus:
    """Delivers events to handlers registered for the event's type or a base type."""

    def __init__(self) -> None:
        """Create an empty bus."""
        self._handlers: dict[type[DomainEvent], list[EventHandler[Any]]] = defaultdict(list)

    def subscribe[E: DomainEvent](
        self, event_type: type[E], handler: EventHandler[E]
    ) -> Callable[[], None]:
        """Register ``handler``; the returned callable unsubscribes it."""
        self._handlers[event_type].append(handler)

        def unsubscribe() -> None:
            if handler in self._handlers[event_type]:
                self._handlers[event_type].remove(handler)

        return unsubscribe

    async def publish(self, event: DomainEvent) -> None:
        """Deliver ``event``; a failing handler is logged and never blocks the others."""
        for event_type in type(event).__mro__:
            for handler in list(self._handlers.get(event_type, ())):  # ty: ignore[invalid-argument-type]
                try:
                    result = handler(event)
                    if inspect.isawaitable(result):
                        await result
                except Exception:
                    _log.exception("event_handler_failed", event_type=type(event).__name__)
