import pytest

from ultrabarx_studio.infrastructure.platform import LinuxPlatform, MacPlatform, SubprocessPlatform
from ultrabarx_studio.infrastructure.platform import linux as linux_module

ENTRY = "[Desktop Entry]\nType=Application\nName={}\nExec={}\n{}"


@pytest.mark.parametrize(
    ("line", "command"),
    [
        ("firefox %u", "firefox"),
        ('"/opt/My App/run" --new %F', "'/opt/My App/run' --new"),
        (
            "flatpak run --command=web --file-forwarding org.web.Web @@u %u @@",
            "flatpak run --command=web org.web.Web",
        ),
        ("printf 100%%", "printf 100%"),
    ],
)
def test_desktop_command(line, command):
    assert linux_module.desktop_command(line) == command


async def test_linux_lists_menu_programs(tmp_path, monkeypatch):
    mine, system = tmp_path / "mine", tmp_path / "system"
    for folder in (mine, system):
        (folder / "applications").mkdir(parents=True)
    files = {
        (mine, "web"): ENTRY.format("Web", "web --mine %u", ""),
        (system, "web"): ENTRY.format("Web", "web %u", ""),
        (system, "editor"): ENTRY.format("editor", "editor", ""),
        (system, "hidden"): ENTRY.format("Hidden", "x", "NoDisplay=true"),
        (system, "terminal"): ENTRY.format("Term", "x", "Terminal=true"),
        (system, "link"): "[Desktop Entry]\nType=Link\nName=L\n",
        (system, "empty"): ENTRY.format("Empty", "%u", ""),
        (system, "broken"): "not an ini file",
        (system, "unbalanced"): ENTRY.format("Bad", 'x "', ""),
    }
    for (folder, name), text in files.items():
        (folder / "applications" / f"{name}.desktop").write_text(text)
    monkeypatch.setattr(
        linux_module, "application_dirs", lambda: [mine / "applications", system / "applications"]
    )
    assert await LinuxPlatform().applications() == [("editor", "editor"), ("Web", "web --mine")]


def test_linux_search_path(monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", "/h")
    monkeypatch.setenv("XDG_DATA_DIRS", "/a:/b:")
    folders = [str(p) for p in linux_module.application_dirs()]
    assert folders[:3] == ["/h/applications", "/a/applications", "/b/applications"]
    assert "/var/lib/flatpak/exports/share/applications" in folders


async def test_mac_lists_application_bundles(tmp_path, monkeypatch):
    (tmp_path / "My App.app").mkdir()
    monkeypatch.setattr(MacPlatform, "app_dirs", (tmp_path,))
    assert await MacPlatform().applications() == [("My App", "open -a 'My App'")]


async def test_other_platforms_list_nothing():
    assert await SubprocessPlatform().applications() == []
