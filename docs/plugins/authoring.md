# Authoring a plugin

A plugin is a normal Python package that advertises one class in the
`ultrabarx_studio.plugins` entry-point group.

```toml
[project.entry-points."ultrabarx_studio.plugins"]
my_plugin = "my_package:MyPlugin"
```

```python
from ultrabarx_studio.plugins.api import Capability, Plugin, PluginContext, PluginManifest


class Hello:
    id = "my.hello"
    title = "Say hello"

    async def run(self, params: dict[str, str]) -> None:
        print("hello", params)


class MyPlugin(Plugin):
    manifest = PluginManifest(
        id="my_plugin",
        name="My plugin",
        version="1.0.0",
        capabilities=frozenset({Capability.ACTIONS}),
    )

    async def start(self, ctx: PluginContext) -> None:
        ctx.register_action(Hello())
```

## Rules

- Import only from `ultrabarx_studio.plugins.api` and `ultrabarx_studio.domain`.
- Declare every [capability](capabilities.md) you use; undeclared use fails *your* plugin, never the host.
- Release resources in `stop()`.
- Test with `ultrabarx_studio.plugins.api.testing.check_plugin_conformance(MyPlugin)` in your CI.

The built-in plugins under `src/ultrabarx_studio/plugins/builtin/` are worked examples.

## Action parameters

An action may declare an optional `params` tuple of `ParamSpec` (name, label, required, secret, choices, help). Studio validates requests against it before binding or running, and UIs render forms from it.

## API versioning policy

`API_VERSION` is a single integer major. Additive changes (new optional manifest fields, new `PluginContext` methods, new capabilities) keep the major; removing or changing the meaning of anything bumps it, and plugins built for another major are refused at load. Manifest metadata (`author`, `homepage`, `min_studio_version`) is optional and informational. Lifecycle is `start(ctx)` then `stop()`.

## Startup safety

Each plugin's `start` is bounded by a timeout (default 10 s); a plugin that hangs or raises is marked failed and the rest still start. Users can disable plugins (`plugins/disabled` in settings); disabled plugins are never instantiated or started.

## Testing your plugin

`ultrabarx_studio.plugins.api.testing` provides `check_plugin_conformance(MyPlugin)`, `FakeContext(capabilities)` (enforces capabilities, records registered actions and metric sources, in-memory settings/secrets/bus) and `await run_plugin(MyPlugin)`, which starts and stops a plugin with exactly its declared capabilities.

## Scaffold a plugin

`ubx plugin new my-plugin --dir ~/code` creates a project with `pyproject.toml` (entry point included), a sample action plugin, tests using `run_plugin`, and a CI workflow. Run `pytest` inside it.
