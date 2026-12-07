import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "check_ui_strings", ROOT / "scripts" / "check_ui_strings.py"
)
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


def test_the_qt_quick_ui_has_no_untranslatable_strings():
    assert checker.problems() == []


@pytest.mark.parametrize(
    ("qml", "lines"),
    [
        ('Text { text: "Hello" }', [1]),
        ('Text { text: qsTr("Hello") }', []),
        ('Text { text: qsTr("%1 min").arg(x) }', []),
        ('Text { text: x ? "Yes please" : y }', [1]),
        ('text: x\n    ? "Nope" : ""', [1]),
        ('textRole: "name"\ncolor: "#abcdef"\ntext: "#abcdef"\ntext: " (" + a + ")"', []),
        ('Accessible.name: "Close"', [1]),
    ],
)
def test_qml_rules(qml, lines):
    assert checker.check_qml(qml) == lines


@pytest.mark.parametrize(
    ("source", "count"),
    [
        ('self._status = "Hello"', 1),
        ('self._status = self.tr("Hello")', 0),
        ('self._set_status(f"Failed: {x}")', 1),
        ('QAction("Quit", menu)', 1),
        ('x._update_status = name or "Fallback text"', 1),
        ('self._status = ""', 0),
    ],
)
def test_python_rules(source, count):
    assert len(checker.check_python(source)) == count


def test_main_reports_and_skips_legacy(tmp_path, monkeypatch, capsys):
    (tmp_path / "pages").mkdir()
    (tmp_path / "pages" / "old.py").write_text('self._status = "Old"')
    (tmp_path / "A.qml").write_text('text: "Raw"')
    monkeypatch.setattr("sys.argv", ["x", str(tmp_path)])
    assert checker.main() == 1 and "A.qml:1" in capsys.readouterr().out
    (tmp_path / "A.qml").unlink()
    assert checker.main() == 0
