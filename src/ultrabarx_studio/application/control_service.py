"""Routes module input gestures to registered actions."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

import structlog

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.events import GestureHandled, InputReceived
from ultrabarx_studio.domain.models import (
    SCENE_ACTIONS,
    ActionRequest,
    InputEvent,
    InputKind,
    ParamSpec,
)
from ultrabarx_studio.domain.ports import ActionHandler, EventBus, SettingsStore

_log = structlog.get_logger(__name__)
_NAMESPACE = "bindings"
_INDEX = "_index"


def binding_key(event: InputEvent) -> str:
    """Stable settings key for one gesture on one control."""
    return f"{event.module_serial}/{event.control}/{event.kind.value}"


def _switches(request: ActionRequest | None) -> bool:
    return request is not None and request.action_id.startswith(SCENE_ACTIONS)


TURN_TIMEOUT = 5.0


class ActionRegistry:
    """Holds every action contributed by plugins."""

    def __init__(self) -> None:
        """Create an empty registry."""
        self._handlers: dict[str, ActionHandler] = {}
        self._owners: dict[str, str] = {}

    def register(self, handler: ActionHandler, owner: str = "") -> None:
        """Add ``handler``; ids must be unique. ``owner`` is the registering plugin's id."""
        if handler.id in self._handlers:
            raise ActionError(f"Action already registered: {handler.id}")
        self._handlers[handler.id] = handler
        self._owners[handler.id] = owner

    def owned_by(self, plugin_id: str) -> set[str]:
        """Ids of the actions a plugin registered."""
        return {a for a, owner in self._owners.items() if owner == plugin_id}

    def get(self, action_id: str) -> ActionHandler:
        """Look up an action or raise ``ActionError``."""
        try:
            return self._handlers[action_id]
        except KeyError:
            raise ActionError(f"Unknown action: {action_id}") from None

    def params_for(self, action_id: str) -> tuple[ParamSpec, ...]:
        """Parameter specs an action declares through an optional ``params`` attribute."""
        return tuple(getattr(self.get(action_id), "params", ()))

    def validate(self, request: ActionRequest) -> None:
        """Raise ``ActionError`` if required params are missing or a choice is invalid."""
        for spec in self.params_for(request.action_id):
            value = request.params.get(spec.name, "")
            if spec.required and not value:
                raise ActionError(f"Missing parameter: {spec.name}")
            if value and spec.choices and value not in spec.choices:
                raise ActionError(f"Invalid value for {spec.name}: {value}")

    def label(self, action_id: str, param: str, value: str) -> str:
        """What to show for a suggested value, through an optional ``label`` method."""
        label = getattr(self.get(action_id), "label", None)
        return value if label is None else str(label(param, value))

    def describe(self, request: ActionRequest) -> str:
        """What a request does, through an optional ``describe`` method, else its title."""
        handler = self.get(request.action_id)
        describe = getattr(handler, "describe", None)
        return handler.title if describe is None else str(describe(request.params))

    async def suggestions(self, action_id: str, param: str) -> list[str]:
        """Values an action proposes for ``param`` via an optional async ``suggest`` method."""
        suggest = getattr(self.get(action_id), "suggest", None)
        if suggest is None:
            return []
        try:
            return [str(v) for v in await suggest(param)]
        except Exception:
            _log.warning("action_suggest_failed", action=action_id, exc_info=True)
            return []

    def all(self) -> list[ActionHandler]:
        """Every registered action, sorted by id."""
        return [self._handlers[k] for k in sorted(self._handlers)]


class ControlService:
    """Persists gesture→action bindings and runs them when input arrives."""

    def __init__(self, registry: ActionRegistry, settings: SettingsStore, bus: EventBus) -> None:
        """Subscribe to input events on ``bus``."""
        self._registry = registry
        self._settings = settings
        self._capture: asyncio.Future[InputEvent | None] | None = None
        self._turning: set[tuple[str, str]] = set()
        self._waiting: dict[tuple[str, str], InputEvent] = {}
        self._tasks: set[asyncio.Task[None]] = set()
        self._bus = bus
        self._override: Callable[[InputEvent], ActionRequest | None] = lambda _: None
        bus.subscribe(InputReceived, self._on_input)

    def bind(self, event: InputEvent, request: ActionRequest) -> None:
        """Bind a gesture to an action (replacing any previous binding)."""
        self._registry.get(request.action_id)
        self._registry.validate(request)
        key = binding_key(event)
        self._settings.set(_NAMESPACE, key, {"action": request.action_id, "params": request.params})
        self._set_index({*self._index(), key})

    def unbind(self, event: InputEvent) -> None:
        """Remove the binding of a gesture, if any."""
        key = binding_key(event)
        self._settings.set(_NAMESPACE, key, None)
        self._set_index(self._index() - {key})

    def replace_all(self, bindings: dict[str, ActionRequest]) -> None:
        """Swap in a whole set of bindings, keyed as :func:`binding_key` writes them.

        Actions no plugin provides are kept (running them reports "unknown action"), so a
        restore loses nothing when a plugin is not installed yet.
        """
        for key in self._index() - set(bindings):
            self._settings.set(_NAMESPACE, key, None)
        for key, request in bindings.items():
            value = {"action": request.action_id, "params": dict(request.params)}
            self._settings.set(_NAMESPACE, key, value)
        self._set_index(set(bindings))

    def bindings(self) -> dict[str, ActionRequest]:
        """Every saved binding by key, including modules that are not attached."""
        found = {}
        for key in sorted(self._index()):
            raw = self._settings.get(_NAMESPACE, key)
            if isinstance(raw, dict):
                found[key] = ActionRequest(str(raw["action"]), dict(raw.get("params", {})))
        return found

    def _index(self) -> set[str]:
        raw = self._settings.get(_NAMESPACE, _INDEX, [])
        return {str(k) for k in raw} if isinstance(raw, list) else set()

    def _set_index(self, keys: set[str]) -> None:
        self._settings.set(_NAMESPACE, _INDEX, sorted(keys))

    def binding_for(self, event: InputEvent) -> ActionRequest | None:
        """Return the binding for a gesture, if any."""
        raw = self._settings.get(_NAMESPACE, binding_key(event))
        if not isinstance(raw, dict):
            return None
        return ActionRequest(str(raw["action"]), dict(raw.get("params", {})))

    def resolve(self, event: InputEvent) -> ActionRequest | None:
        """What a gesture runs right now: the active setup's choice, else the saved binding.

        A key that switches scenes keeps doing so unless the setup gives it another scene
        action, so a scene cannot trap the user by replacing the way out.
        """
        override, bound = self._override(event), self.binding_for(event)
        if override is None or (_switches(bound) and not _switches(override)):
            return bound
        return override

    def wants(self, event: InputEvent) -> bool:
        """True if this gesture would mean something: it is bound, or one is being captured."""
        return self.capturing or self.resolve(event) is not None

    def use_override(self, override: Callable[[InputEvent], ActionRequest | None]) -> None:
        """Let ``override`` replace the binding of a gesture (the active scene does this)."""
        self._override = override

    @property
    def capturing(self) -> bool:
        """True while waiting for the user to touch a control."""
        return self._capture is not None

    async def capture(self, timeout: float = 10.0) -> InputEvent | None:
        """Wait for the next gesture without running its binding.

        Returns ``None`` on timeout or cancellation. Starting a new capture cancels the old one.
        """
        self.cancel_capture()
        future: asyncio.Future[InputEvent | None] = asyncio.get_running_loop().create_future()
        self._capture = future
        try:
            return await asyncio.wait_for(future, timeout)
        except TimeoutError:
            return None
        finally:
            if self._capture is future:
                self._capture = None

    def cancel_capture(self) -> None:
        """End a pending capture; its caller gets ``None``."""
        pending, self._capture = self._capture, None
        if pending is not None and not pending.done():
            pending.set_result(None)

    async def run(self, request: ActionRequest) -> None:
        """Run an action directly (also used by the UI's *Test* button)."""
        handler = self._registry.get(request.action_id)
        self._registry.validate(request)
        await handler.run(request.params)

    async def _on_input(self, received: InputReceived) -> None:
        if self._capture is not None and not self._capture.done():
            self._capture.set_result(received.event)
            return  # the gesture was only meant to pick the control
        event = received.event
        if event.kind in (InputKind.TURN_CW, InputKind.TURN_CCW):
            self._turn(event)
            return
        await self._handle(event)

    def _turn(self, event: InputEvent) -> None:
        """Run a dial turn without holding up input; a spin must not build up a backlog.

        While a dial's action is running only its newest turn waits; older ones are dropped.
        """
        dial = (event.module_serial, event.control)
        if dial in self._turning:
            self._waiting[dial] = event
            return
        self._turning.add(dial)
        # Eager, so a quick action has already happened when this returns.
        task = asyncio.eager_task_factory(asyncio.get_running_loop(), self._work(dial, event))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _work(self, dial: tuple[str, str], event: InputEvent | None) -> None:
        try:
            while event is not None:
                try:
                    await asyncio.wait_for(self._handle(event), TURN_TIMEOUT)
                except TimeoutError:
                    _log.error("turn_action_timeout", module=dial[0])
                event = self._waiting.pop(dial, None)
        finally:
            self._turning.discard(dial)

    async def _handle(self, event: InputEvent) -> None:
        request = self.resolve(event)
        if request is None:
            await self._bus.publish(GestureHandled(event))
            return
        error = ""
        try:
            await self.run(request)
        except Exception as exc:
            _log.exception("action_failed", action=request.action_id)
            error = str(exc)
        await self._bus.publish(GestureHandled(event, request.action_id, error))
