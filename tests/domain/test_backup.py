"""Backups carry only the setup, and anything damaged is rejected whole."""

import json

import pytest

from ultrabarx_studio.domain.backup import (
    MAX_BYTES,
    Backup,
    BackupFormatError,
    export_backup,
    read_backup,
)
from ultrabarx_studio.domain.models import ActionRequest
from ultrabarx_studio.domain.scenes import Layer, Scene

SAMPLE = Backup(
    Layer(slots=("cpu.usage",), keys={"S": (ActionRequest("pc.toggle_mute"),)}),
    (
        Scene(
            "dev",
            "Developer",
            {"keys": {"S": (None, ActionRequest("gone.act", {"a": "1"}))}},
            enter=(ActionRequest("pc.open_url", {"url": "https://example.com"}),),
        ),
    ),
    {"S/key1/press": ActionRequest("pc.open_program", {"program": "x"})},
    {"ui.high_contrast": True},
)


def test_round_trip_and_everything_it_could_run_is_listed():
    loaded = read_backup(export_backup(SAMPLE))
    assert loaded == SAMPLE
    assert sorted(r.action_id for r in loaded.requests()) == [
        "gone.act",
        "pc.open_program",
        "pc.open_url",
        "pc.toggle_mute",
    ]
    known = ["pc.open_program", "pc.open_url", "pc.toggle_mute"]
    assert loaded.missing_actions(known) == ("gone.act",)


def document(**changes):
    return json.dumps(json.loads(export_backup(SAMPLE)) | changes)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{", "not valid JSON"),
        ("[" * 100_000, "not valid JSON"),
        ("x" * (MAX_BYTES + 1), "too large"),
        ('{"format": "ubx-scene"}', "not a Studio backup"),
        ("[]", "not a Studio backup"),
        (document(version=0), "no valid version"),
        (document(version=99), "newer Studio"),
        (document(scenes=3), "damaged"),
        (document(bindings={"nope": {"action": "a"}}), "damaged"),
        (document(bindings={"S/key1/smash": {"action": "a"}}), "damaged"),
        (document(base=[]), "damaged"),
        (document(base="face"), "damaged"),
        (document(scenes={}), "damaged"),
        (document(preferences=[]), "damaged"),
        (document(scenes=[{"id": "a", "name": "A", "hold_minutes": float("inf")}]), "damaged"),
        (document(scenes=[SAMPLE.scenes[0].to_json()] * 2), "damaged"),
    ],
)
def test_bad_files_are_rejected_whole(text, message):
    with pytest.raises(BackupFormatError, match=message):
        read_backup(text)
