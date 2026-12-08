"""The module list and layout Studio writes to a Core so that every gesture reaches it.

Shapes are described in docs/protocols.md. Each assigned gesture carries a text naming it,
which the Core sends back when the gesture happens.
"""

from __future__ import annotations

from dataclasses import dataclass

from ultrabarx_studio.domain.models import InputEvent, InputKind, ModuleKind, controls_for

ACTION = "ultrabarx"
"""Name of the computer action Studio assigns; others are not Studio's and are ignored."""

_PRODUCTS = {
    ModuleKind.DOT_KEY: ("DOT_KEY", "DotKey"),
    ModuleKind.KNOB_KEY: ("KNOB_KEY", "KnobKey"),
}
_GESTURES = {
    "singleClick": InputKind.PRESS,
    "doubleClick": InputKind.DOUBLE_PRESS,
    "longPress": InputKind.LONG_PRESS,
}
_KEY_CODES = {ModuleKind.DOT_KEY: (2, 3, 0), ModuleKind.KNOB_KEY: (0,)}
"""The Core's code for ``key1``, ``key2``... of each kind."""


@dataclass(frozen=True, slots=True)
class FoundModule:
    """A module as a Core's search reports it."""

    serial: str
    kind: ModuleKind
    net_id: int
    work_mode: int


def supported(kind: ModuleKind) -> bool:
    """True for the kinds Studio can write a layout for."""
    return kind in _PRODUCTS


def _gesture(name: str, event: InputEvent) -> dict[str, object]:
    payload = {
        "action": ACTION,
        "params": {"id": f"{event.module_serial}/{event.control}/{event.kind.value}"},
    }
    action = {
        "type": "PC_CONTROL",
        "values": [{"id": "1", "value": {"output": 10, "payload": payload}}],
    }
    return {"actions": [action], "name": name, "type": "MANUAL", "enabled": False, "show": False}


def _key(module: FoundModule, number: int) -> dict[str, object]:
    key: dict[str, object] = {"keyCode": _KEY_CODES[module.kind][number - 1]}
    for name, kind in _GESTURES.items():
        key[name] = _gesture(name, InputEvent(module.serial, f"key{number}", kind))
    return key


def _config(module: FoundModule) -> object:
    if module.kind is ModuleKind.KNOB_KEY:
        # Turns can only be bound to the computer's volume.
        turn = {"id": "pc:volume", "type": "PC_VOLUME"}
        return {"button": _key(module, 1), "clockwise": turn, "counterclockwise": turn}
    return [_key(module, number) for number in range(1, len(_KEY_CODES[module.kind]) + 1)]


def build(modules: list[FoundModule]) -> tuple[dict[str, object], list[dict[str, object]]]:
    """``(module list, layouts)`` for the supported modules among ``modules``."""
    endpoints, bound = [], []
    for uid, module in enumerate((m for m in modules if supported(m.kind)), 1):
        product, name = _PRODUCTS[module.kind]
        endpoints.append(
            {
                "serialNumber": module.serial,
                "uid": str(uid),
                "name": name,
                "interfaceType": "can",
                "productId": product,
                "netId": module.net_id,
                "workMode": module.work_mode,
            }
        )
        bound.append({"serialNo": module.serial, "productId": product, "config": _config(module)})
    widgets = [
        {"id": kind.lower(), "type": kind, "name": name, "iconScale": 100}
        for kind, name in (("TIME", "Clock"), ("CPU", "CPU"), ("MEMORY", "Memory"))
    ]
    layout = {
        "id": "ultrabarx-studio",
        "name": "UltraBar X Studio",
        "default": True,
        "showName": True,
        "iconScale": 100,
        "widget": widgets,
        "module": bound,
    }
    return {"canGateway": {"endpoints": endpoints}}, [layout]


def event_from(payload: object) -> InputEvent | None:
    """The gesture named by a computer action the Core sent, if it is one Studio wrote."""
    match payload:
        case {"action": str(action), "params": {"id": str(ident)}} if action == ACTION:
            parts = ident.split("/")
        case _:
            return None
    if len(parts) != 3 or not parts[0]:
        return None
    serial, control, kind = parts
    for module_kind in _PRODUCTS:
        for gesture in controls_for(module_kind).get(control, ()):
            if gesture.value == kind and gesture in _GESTURES.values():
                return InputEvent(serial, control, gesture)
    return None
