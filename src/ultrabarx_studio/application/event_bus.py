"""In-process asynchronous event bus."""

from __future__ import annotations

import asyncio
import inspect
from collections import defaultdict
from collections.abc import Callable
from typing import Any

import structlog

from ultrabarx_studio.domain.events import DomainEvent
from ultrabarx_studio.domain.ports import EventHandler

_log = structlog.get_logger(__name__)


class InProcessEventBus:
    """Delivers events to handlers registered for the event's type or a base type.

    Guarantees: handlers run sequentially in registration order (exact type first, then base
    types); ``publish`` returns after all handlers finish; a handler that raises or exceeds
    ``handler_timeout`` seconds is logged and skipped; subscribing or unsubscribing during a
    publish affects only later publishes.
    """

    def __init__(self, handler_timeout: float = 5.0) -> None:
        """Create an empty bus; async handlers are cancelled after ``handler_timeout`` seconds."""
        self._timeout = handler_timeout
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
                        await asyncio.wait_for(result, self._timeout)
                except TimeoutError:
                    _log.error("event_handler_timeout", event_type=type(event).__name__)
                except Exception:
                    _log.exception("event_handler_failed", event_type=type(event).__name__)
