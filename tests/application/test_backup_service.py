"""Restoring replaces the setup, can be undone and never touches anything sensitive."""

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.backup import Backup, read_backup
from ultrabarx_studio.domain.models import ActionRequest, InputEvent, InputKind
from ultrabarx_studio.domain.scenes import Layer, Scene

PRESS = InputEvent("S", "key1", InputKind.PRESS)


async def test_restore_replaces_the_setup_and_can_be_undone(settings, secrets, platform):
    studio = build_studio(settings=settings, secrets=secrets, platform=platform)
    await studio.plugins.start(studio.plugin_classes)
    try:
        studio.scenes.add(Scene("old", "Old"))
        await studio.scenes.activate("old")
        studio.controls.bind(PRESS, ActionRequest("pc.toggle_mute"))
        settings.set("monitor", "cpu_threshold", 70)
        settings.set("plugin.home_assistant", "url", "http://mine")
        saved = studio.backups.export()
        assert "http://mine" not in saved and "plugin" not in saved

        other = Backup(
            Layer(slots=("memory.usage",)),
            (Scene("new", "New"),),
            {"S/key2/press": ActionRequest("gone.act")},
            {"monitor.cpu_threshold": "not a number", "plugins.approved": {"evil": True}},
        )
        studio.backups.apply(other)
        assert [s.id for s in studio.scenes.scenes] == ["new"] and studio.scenes.active_id is None
        assert list(studio.controls.bindings()) == ["S/key2/press"]
        assert studio.controls.binding_for(PRESS) is None
        assert settings.get("monitor", "cpu_threshold") == 70
        assert settings.get("plugins", "approved") is None
        assert settings.get("plugin.home_assistant", "url") == "http://mine"

        assert studio.backups.undo_apply()
        assert studio.backups.current() == read_backup(saved)
        assert not studio.backups.undo_apply()
    finally:
        await studio.stop()


async def test_the_active_scene_survives_when_the_backup_has_it(settings, secrets, platform):
    studio = build_studio(settings=settings, secrets=secrets, platform=platform, plugin_classes=[])
    studio.scenes.add(Scene("keep", "Keep"))
    await studio.scenes.activate("keep")
    studio.backups.apply(Backup(scenes=(Scene("keep", "Kept"),)))
    assert studio.scenes.active_id == "keep"
    await studio.stop()
