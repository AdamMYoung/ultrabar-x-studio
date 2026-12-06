from ultrabarx_studio.plugins.api import ParamSpec, PluginManifest


def test_manifest_metadata_defaults_and_values():
    plain = PluginManifest("a", "A", "1.0")
    assert plain.author == plain.homepage == plain.min_studio_version == ""
    full = PluginManifest(
        "a", "A", "1.0", author="me", homepage="https://x", min_studio_version="0.2"
    )
    assert full.min_studio_version == "0.2"


def test_param_spec_exported_from_sdk():
    assert ParamSpec("x").required is True
