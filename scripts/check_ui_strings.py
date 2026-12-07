#!/usr/bin/env python3
"""Fail when the Qt Quick UI shows a string that cannot be translated.

QML: ``text``, ``placeholderText``, ``title`` and ``Accessible.name`` must wrap literals in
``qsTr``. Python: literals handed to tray menu entries or status fields must use ``self.tr``.
The legacy widget UI is skipped; it is removed when ticket U17 finishes.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "src" / "ultrabarx_studio" / "ui"
LEGACY = ("main.py", "main_window.py", "presenter.py", "params.py", "pages")

_PROPERTY = re.compile(r"(?<![\w.])(?:text|placeholderText|title|Accessible\.name)\s*:")
_TRANSLATED = re.compile(r'qsTr\(\s*"(?:[^"\\]|\\.)*"')
_LITERAL = re.compile(r'"((?:[^"\\]|\\.)*)"')
_SINK_CALLS = {"QAction", "setToolTip", "_set_status"}
_SINK_FIELDS = {"_status", "_update_status", "_action_result", "_connection", "_update"}


def _has_words(text: str) -> bool:
    if text.startswith("#"):  # a colour
        return False
    return re.search(r"[A-Za-z]{2}", re.sub(r"%\d", "", text)) is not None


def check_qml(source: str) -> list[int]:
    """Line numbers with an untranslated literal."""
    lines = source.splitlines()
    bad = []
    for number, line in enumerate(lines, 1):
        for match in _PROPERTY.finditer(line):
            expression = line[match.end() :].split(";")[0]
            following = number
            while following < len(lines) and lines[following].lstrip()[:1] in ("?", ":", "+"):
                expression += lines[following]
                following += 1
            rest = _TRANSLATED.sub("", expression)
            if any(_has_words(text) for text in _LITERAL.findall(rest)):
                bad.append(number)
    return bad


def _raw_literal(node: ast.expr) -> bool:
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str) and _has_words(node.value)
    if isinstance(node, ast.JoinedStr):
        return any(_raw_literal(part) for part in node.values)
    if isinstance(node, ast.BoolOp):
        return any(_raw_literal(part) for part in node.values)
    return False


def check_python(source: str) -> list[int]:
    """Line numbers where a raw literal reaches the user."""
    bad = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and node.args:
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            if name in _SINK_CALLS and _raw_literal(node.args[0]):
                bad.append(node.lineno)
        elif isinstance(node, ast.Assign):
            fields = {t.attr for t in node.targets if isinstance(t, ast.Attribute)}
            if fields & _SINK_FIELDS and node.value is not None and _raw_literal(node.value):
                bad.append(node.lineno)
    return sorted(bad)


def problems(root: Path = UI) -> list[str]:
    """``path:line`` for every violation under ``root``."""
    found = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if relative.parts[0] in LEGACY or path.suffix not in (".qml", ".py"):
            continue
        check = check_qml if path.suffix == ".qml" else check_python
        found += [f"{relative}:{n}" for n in check(path.read_text(encoding="utf-8"))]
    return found


def main() -> int:
    """Print violations and return 1 if there are any."""
    found = problems(Path(sys.argv[1]) if len(sys.argv) > 1 else UI)
    for item in found:
        print(f"untranslatable UI string: {item}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
