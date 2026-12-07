import pytest

from ultrabarx_studio.domain.layout import CORE, arrange, move

PRESENT = ["a", "b"]


@pytest.mark.parametrize(
    ("saved", "shown"),
    [
        ([], [CORE, "a", "b"]),
        (["b", CORE, "a"], ["b", CORE, "a"]),
        (["gone", "b", "b"], [CORE, "b", "a"]),
        (["a"], [CORE, "a", "b"]),
    ],
)
def test_arrange(saved, shown):
    assert arrange(saved, PRESENT) == shown


def test_moving_past_the_core_and_the_ends():
    order = move([], PRESENT, "a", -1)
    assert arrange(order, PRESENT) == ["a", CORE, "b"]
    assert move(order, PRESENT, "a", -1) == order  # already leftmost
    assert move(order, PRESENT, CORE, 1) == order
    assert move(order, PRESENT, "stranger", 1) == order


def test_a_detached_module_keeps_its_place():
    saved = ["x", CORE, "a"]
    order = move(saved, ["a"], "a", -1)
    assert arrange(order, ["a"]) == ["a", CORE]
    assert arrange(order, ["a", "x"]) == ["x", "a", CORE]
