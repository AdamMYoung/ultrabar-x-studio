"""Parsing of user-typed action parameters (shared by the widget and Qt Quick UIs)."""

from __future__ import annotations


def parse_params(text: str) -> dict[str, str]:
    """Parse ``key=value key2="two words"`` style input; raises ``ValueError`` on bad tokens."""
    import shlex

    params: dict[str, str] = {}
    for token in shlex.split(text):
        key, separator, value = token.partition("=")
        if not separator or not key:
            raise ValueError(f"Expected key=value, got {token!r}")
        params[key] = value
    return params
