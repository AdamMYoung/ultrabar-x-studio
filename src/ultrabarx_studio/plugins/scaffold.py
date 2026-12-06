"""Generates a ready-to-test third-party plugin project."""

from __future__ import annotations

import re
from pathlib import Path

_NAME = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")


def package_name(project: str) -> str:
    """Python package name for a project name (``my-plugin`` -> ``my_plugin``)."""
    return project.replace("-", "_")


def create_plugin_project(project: str, target: Path) -> Path:
    """Write a plugin project named ``project`` under ``target`` and return its folder.

    Raises ``ValueError`` for an invalid name and ``FileExistsError`` if the folder exists.
    """
    if not _NAME.fullmatch(project):
        raise ValueError("Name must be lowercase words joined by hyphens, e.g. 'my-plugin'.")
    root = target / project
    if root.exists():
        raise FileExistsError(str(root))
    pkg = package_name(project)
    cls = "".join(part.capitalize() for part in project.split("-")) + "Plugin"
    files = {
        "pyproject.toml": _PYPROJECT.format(project=project, pkg=pkg, cls=cls),
        f"src/{pkg}/__init__.py": _PLUGIN.format(project=project, pkg=pkg, cls=cls),
        "tests/test_plugin.py": _TEST.format(pkg=pkg, cls=cls),
        ".github/workflows/ci.yml": _CI,
        "README.md": f"# {project}\n\nAn UltraBar X Studio plugin. Run `pytest` to test it.\n",
    }
    for relative, content in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root


_PYPROJECT = """[project]
name = "{project}"
version = "0.1.0"
description = "An UltraBar X Studio plugin."
requires-python = ">=3.12"
dependencies = ["ultrabarx-studio"]

[project.entry-points."ultrabarx_studio.plugins"]
{pkg} = "{pkg}:{cls}"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/{pkg}"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
pythonpath = ["src"]
"""

_PLUGIN = '''"""{project}: a sample action plugin."""

from __future__ import annotations

from ultrabarx_studio.plugins.api import Capability, ParamSpec, Plugin, PluginContext, PluginManifest


class HelloAction:
    """Example action: does nothing but log, bind it to a key to try it."""

    id = "{pkg}.hello"
    title = "Say hello"
    params = (ParamSpec("name", "Name", required=False),)

    async def run(self, params: dict[str, str]) -> None:
        """Run the action."""
        print(f"Hello {{params.get('name', 'world')}}")


class {cls}(Plugin):
    """Registers the example action."""

    manifest = PluginManifest(
        id="{pkg}",
        name="{project}",
        version="0.1.0",
        capabilities=frozenset({{Capability.ACTIONS}}),
    )

    async def start(self, ctx: PluginContext) -> None:
        """Register contributions."""
        ctx.register_action(HelloAction())
'''

_TEST = """from ultrabarx_studio.plugins.api.testing import check_plugin_conformance, run_plugin

from {pkg} import {cls}


def test_conformance():
    assert check_plugin_conformance({cls}) == []


async def test_registers_action():
    ctx = await run_plugin({cls})
    assert [a.id for a in ctx.actions] == ["{pkg}.hello"]
"""

_CI = """name: CI
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - run: uv sync --all-extras || uv pip install --system -e . pytest pytest-asyncio
      - run: uv run pytest
"""
