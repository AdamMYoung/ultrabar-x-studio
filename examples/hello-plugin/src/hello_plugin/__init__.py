"""hello-plugin: a sample action plugin."""

from __future__ import annotations

from ultrabarx_studio.plugins.api import (
    Capability,
    ParamSpec,
    Plugin,
    PluginContext,
    PluginManifest,
)


class HelloAction:
    """Example action: does nothing but log, bind it to a key to try it."""

    id = "hello_plugin.hello"
    title = "Say hello"
    params = (ParamSpec("name", "Name", required=False),)

    async def run(self, params: dict[str, str]) -> None:
        """Run the action."""
        print(f"Hello {params.get('name', 'world')}")


class HelloPluginPlugin(Plugin):
    """Registers the example action."""

    manifest = PluginManifest(
        id="hello_plugin",
        name="hello-plugin",
        version="0.1.0",
        capabilities=frozenset({Capability.ACTIONS}),
    )

    async def start(self, ctx: PluginContext) -> None:
        """Register contributions."""
        ctx.register_action(HelloAction())
