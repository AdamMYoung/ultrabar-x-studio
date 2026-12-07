import sys

import pytest

from ultrabarx_studio.domain.models import InstallChannel
from ultrabarx_studio.infrastructure.updates import detect_channel


@pytest.fixture
def installed(tmp_path):
    package = tmp_path / "site-packages" / "ultrabarx_studio"
    package.mkdir(parents=True)
    return {"env": {}, "flatpak_info": tmp_path / "none", "package_dir": package}


def test_pypi_by_default(installed):
    assert detect_channel(**installed, frozen=False) is InstallChannel.PYPI


def test_flatpak_by_env_or_marker_file(installed, tmp_path):
    env = {**installed, "env": {"FLATPAK_ID": "io.x"}}
    assert detect_channel(**env, frozen=True) is InstallChannel.FLATPAK
    marker = tmp_path / ".flatpak-info"
    marker.touch()
    assert detect_channel(**{**installed, "flatpak_info": marker}) is InstallChannel.FLATPAK


def test_frozen_installer(installed, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert detect_channel(**installed) is InstallChannel.FROZEN_INSTALLER


def test_source_checkout_is_dev(installed, tmp_path):
    package = tmp_path / "repo" / "src" / "ultrabarx_studio"
    package.mkdir(parents=True)
    (tmp_path / "repo" / "pyproject.toml").touch()
    result = detect_channel(**{**installed, "package_dir": package}, frozen=False)
    assert result is InstallChannel.DEV
    assert (
        detect_channel(env={}, frozen=False, flatpak_info=tmp_path / "none") is InstallChannel.DEV
    )


@pytest.mark.parametrize("channel", list(InstallChannel))
def test_policy_and_hints(channel):
    assert channel.can_self_install is (channel is InstallChannel.FROZEN_INSTALLER)
    assert bool(channel.upgrade_hint) is (channel is not InstallChannel.DEV)
