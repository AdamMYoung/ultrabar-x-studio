import sys
from pathlib import Path

from ultrabarx_studio.plugins.api.testing import check_plugin_conformance, run_plugin

EXAMPLE_SRC = Path(__file__).resolve().parents[2] / "examples" / "hello-plugin" / "src"


async def test_example_plugin_is_conformant_and_registers_its_action(monkeypatch):
    monkeypatch.syspath_prepend(str(EXAMPLE_SRC))
    sys.modules.pop("hello_plugin", None)
    from hello_plugin import HelloPluginPlugin

    assert check_plugin_conformance(HelloPluginPlugin) == []
    ctx = await run_plugin(HelloPluginPlugin)
    assert [a.id for a in ctx.actions] == ["hello_plugin.hello"]
