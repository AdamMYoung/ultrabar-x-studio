"""``ubx`` command line."""

from __future__ import annotations

import asyncio

import typer

from ultrabarx_studio import __version__
from ultrabarx_studio.app import build_studio

app = typer.Typer(help="Manage and control the Sanyron UltraBarX.", no_args_is_help=True)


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
