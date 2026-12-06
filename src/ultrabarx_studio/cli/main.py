"""``ubx`` command line."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Annotated

import typer

from ultrabarx_studio import __version__
from ultrabarx_studio.app import build_studio
from ultrabarx_studio.plugins.scaffold import create_plugin_project

app = typer.Typer(help="Manage and control the Sanyron UltraBarX.", no_args_is_help=True)


plugin_app = typer.Typer(help="Plugin development tools.", no_args_is_help=True)
app.add_typer(plugin_app, name="plugin")


@plugin_app.command("new")
def plugin_new(
    name: Annotated[str, typer.Argument(help="Project name, e.g. my-plugin.")],
    directory: Annotated[Path, typer.Option("--dir", help="Where to create the project.")] = Path(),
) -> None:
    """Create a new plugin project with tests and CI."""
    try:
        root = create_plugin_project(name, directory)
    except (ValueError, FileExistsError) as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Created {root}")


@app.command()
def version() -> None:
    """Print the installed version."""
    typer.echo(__version__)


@app.command()
def discover(timeout: float = typer.Option(3.0, help="Seconds to wait for replies.")) -> None:
    """List Cores found on the network."""

    async def run() -> None:
        for device in await build_studio(plugin_classes=[]).devices.discover(timeout):
            typer.echo(f"{device.serial}\t{device.address}\t{device.name}")

    asyncio.run(run())


@app.command()
def plugins() -> None:
    """List installed plugins and whether they started."""

    async def run() -> None:
        studio = build_studio()
        await studio.plugins.start(studio.plugin_classes)
        for plugin_id in studio.plugins.running:
            typer.echo(f"ok\t{plugin_id}")
        for plugin_id, reason in studio.plugins.failed.items():
            typer.echo(f"failed\t{plugin_id}\t{reason}")
        await studio.plugins.stop()

    asyncio.run(run())


@app.command()
def metrics() -> None:
    """Print one reading of every metric."""

    async def run() -> None:
        studio = build_studio()
        await studio.plugins.start(studio.plugin_classes)
        for sample in await studio.metrics.sample_once():
            typer.echo(f"{sample.key}\t{sample.value:.1f}{sample.unit}")
        await studio.plugins.stop()

    asyncio.run(run())
