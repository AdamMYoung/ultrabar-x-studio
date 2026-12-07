import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QObject, qInstallMessageHandler
from PySide6.QtWidgets import QApplication

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.models import ActionRequest, ParamSpec
from ultrabarx_studio.domain.scenes import Scene
from ultrabarx_studio.plugins.builtin.home_assistant import HomeAssistantPlugin
from ultrabarx_studio.plugins.builtin.pc_actions import PcActionsPlugin
from ultrabarx_studio.ui.forms import FormsViewModel, field_for
from ultrabarx_studio.ui.params import parse_params
from ultrabarx_studio.ui.qml_app import load_engine


@pytest.fixture
async def studio(settings, secrets, platform):
    s = build_studio(
        settings=settings,
        secrets=secrets,
        platform=platform,
        plugin_classes=[PcActionsPlugin, HomeAssistantPlugin],
    )
    await s.plugins.start(s.plugin_classes)
    s.scenes.add(Scene("work", "Work"))
    yield s
    await s.stop()


@pytest.fixture
def forms(studio):
    return FormsViewModel(studio)


def one(forms, action, params=""):
    (row,) = forms.fields(action, params)
    return row


@pytest.mark.parametrize(
    ("spec", "value", "suggested", "kind", "shown", "options"),
    [
        (ParamSpec("a"), "", [], "text", "", []),
        (ParamSpec("a", presets=("x",)), "", ["x", "y"], "list", "", ["x", "y"]),
        (ParamSpec("a", choices=("p", "q"), default="q"), "", [], "list", "q", ["p", "q"]),
        (ParamSpec("a", kind="choice"), "gone", ["here"], "list", "gone", ["here", "gone"]),
        (ParamSpec("a", kind="choice"), "", [], "text", "", []),
        (ParamSpec("a", kind="number", minimum=3), "", [], "number", "3", []),
        (ParamSpec("a", kind="number"), "-5", [], "number", "-5", []),
        (ParamSpec("a", kind="number"), "0.5", [], "text", "0.5", []),
    ],
)
def test_which_field_a_parameter_gets(spec, value, suggested, kind, shown, options):
    row = field_for(spec, value, suggested)
    assert (row["type"], row["value"], row["options"]) == (kind, shown, options)


def test_every_built_in_parameter_starts_usable(forms, studio):
    for action in studio.action_registry.all():
        for row in forms.fields(action.id, ""):
            assert row["label"] != row["name"], action.id
    assert [f["value"] for f in forms.fields("pc.set_volume", "")] == ["50", "default"]
    assert [f["value"] for f in forms.fields("pc.volume_up", "")] == ["5", "default"]
    assert one(forms, "pc.delay")["value"] == "1"
    url = one(forms, "pc.open_url")
    assert url["labels"][0] == "YouTube" and url["other"]


async def test_choices_arrive_with_their_names(forms):
    arrived = []
    forms.suggested.connect(arrived.append)
    assert one(forms, "pc.launch_program")["type"] == "text"
    await forms.load("pc.launch_program")
    await forms.load("pc.launch_program")  # nothing new
    assert arrived == ["pc.launch_program"]
    row = one(forms, "pc.launch_program", "command='editor --new'")
    assert row["labels"] == ["Editor", "Web"] and row["value"] == "editor --new"
    await forms.load("scene.activate")
    scene = one(forms, "scene.activate")
    assert (scene["options"], scene["labels"], scene["other"]) == (["work"], ["Work"], False)
    service = forms.fields("home_assistant.call_service", "")[1]
    assert service["value"] == "toggle" and service["labels"][1] == "Turn on"


async def test_request_runs_in_the_background(forms, qtbot):
    arrived = []
    forms.suggested.connect(arrived.append)
    forms.request("pc.launch_program")
    for task in list(forms._tasks):
        await task
    assert arrived == ["pc.launch_program"]


def test_request_without_a_loop_waits(forms):
    forms.request("pc.launch_program")
    assert not forms._tasks


async def test_unknown_actions_and_damaged_values_show_nothing(forms):
    assert forms.fields("", "") == forms.fields("gone.action", "") == []
    assert forms.fields("pc.set_volume", "not a pair") == []
    await forms.load("gone.action")
    await forms.load("")


def test_answers_round_trip(forms):
    values = {"command": "editor --new file's", "note": "", "step": "5"}
    assert parse_params(forms.text(values)) == {"command": "editor --new file's", "step": "5"}


def walk(item):
    yield item
    for child in item.childItems():
        yield from walk(child)


def find(form, name):
    return next(i for i in walk(form) if i.objectName() == name)


async def test_forms_on_the_pages_save_what_is_picked(studio, qtbot):
    messages = []
    qInstallMessageHandler(lambda mode, context, message: messages.append(message))
    try:
        studio.settings.set("ui", "onboarded", True)
        engine, vm = load_engine(studio)
        window = engine.rootObjects()[0]
        vm.refresh_plugins()
        picker = window.findChild(QObject, "actionPicker")
        form = window.findChild(QObject, "paramsForm")
        ids = [a["id"] for a in vm.actions]
        forms = engine.rootContext().contextProperty("forms")
        for index in range(len(ids)):
            picker.setProperty("currentIndex", index)
            QApplication.processEvents()
        picker.setProperty("currentIndex", ids.index("pc.set_volume"))
        QApplication.processEvents()
        assert parse_params(form.text()) == {"percent": "50", "device": "default"}
        picker.setProperty("currentIndex", ids.index("pc.launch_program"))
        QApplication.processEvents()
        await forms.load("pc.launch_program")
        QApplication.processEvents()
        find(form, "pick_command").activated.emit(1)
        assert parse_params(form.text()) == {"command": "web"}
        find(form, "pick_command").activated.emit(2)  # Something else
        typed = find(form, "type_command")
        typed.setProperty("text", "mine")
        typed.textEdited.emit()
        assert parse_params(form.text()) == {"command": "mine"}
        box = find(form, "pick_command")
        box.activated.emit(0)  # back to a listed program
        assert box.property("currentIndex") == 0
        assert parse_params(form.text()) == {"command": "editor --new"}
        box.activated.emit(2)
        typed.setProperty("text", "mine")
        typed.textEdited.emit()
        await studio.controls.run(ActionRequest("pc.launch_program", parse_params(form.text())))
        engine.deleteLater()
    finally:
        qInstallMessageHandler(None)
    assert [m for m in messages if ".qml" in m] == []
