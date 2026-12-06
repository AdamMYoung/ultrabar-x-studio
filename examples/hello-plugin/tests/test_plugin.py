from hello_plugin import HelloPluginPlugin

from ultrabarx_studio.plugins.api.testing import check_plugin_conformance, run_plugin


def test_conformance():
    assert check_plugin_conformance(HelloPluginPlugin) == []


async def test_registers_action():
    ctx = await run_plugin(HelloPluginPlugin)
    assert [a.id for a in ctx.actions] == ["hello_plugin.hello"]
