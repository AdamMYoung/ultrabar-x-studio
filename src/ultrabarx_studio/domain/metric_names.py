"""Names people can read for metric keys such as ``gpu0.temperature``."""

from __future__ import annotations

import re

BUILTIN_NAMES = {
    "cpu.usage": "CPU usage",
    "cpu.temperature": "CPU temperature",
    "memory.usage": "Memory usage",
    "disk.usage": "Disk usage",
    "gpu.usage": "GPU {} usage",
    "gpu.memory": "GPU {} memory",
    "gpu.temperature": "GPU {} temperature",
    "clock.time": "Clock",
    "clock.datetime": "Clock and date",
}
"""English names of the built-in readings and widgets; ``{}`` takes the card's number."""

MAX_NAME = 60
_GPU = re.compile(r"gpu(\d{1,3})\.(\w+)")
_ACRONYMS = {"cpu": "CPU", "gpu": "GPU", "ram": "RAM", "ssd": "SSD", "ip": "IP"}


def builtin_metric(key: str) -> tuple[str, str] | None:
    """``(name template, number)`` for a built-in reading, else ``None``.

    Cards are numbered from 1 for people, from 0 in keys.
    """
    match = _GPU.fullmatch(key)
    number = ""
    if match:
        number, key = str(int(match[1]) + 1), f"gpu.{match[2]}"
    elif key.startswith("gpu."):
        return None
    template = BUILTIN_NAMES.get(key)
    return None if template is None else (template, number)


def clean_name(name: str) -> str:
    """A name from a plugin made safe to show: one short line without markup."""
    printable = "".join(c for c in name if c.isprintable() and c not in "<>&")
    return " ".join(printable.split())[:MAX_NAME]


def fallback_name(key: str) -> str:
    """Words made from the key itself: ``fan.case_front`` becomes ``Fan case front``."""
    words = [_ACRONYMS.get(w.lower(), w) for w in re.split(r"[._\-\s]+", clean_name(key)) if w]
    if not words:
        return key
    first = words[0]
    return " ".join([first[:1].upper() + first[1:], *words[1:]])


def metric_name(key: str, supplied: str = "") -> str:
    """The English name of a reading; ``supplied`` is what its source calls it, if anything."""
    builtin = builtin_metric(key)
    if builtin is not None:
        template, number = builtin
        return template.format(number)
    return clean_name(supplied) or fallback_name(key)
