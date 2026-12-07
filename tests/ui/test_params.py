import pytest

from ultrabarx_studio.ui.params import parse_params


def test_parse_params():
    assert parse_params('percent=40 name="two words"') == {"percent": "40", "name": "two words"}
    assert parse_params("  ") == {}
    with pytest.raises(ValueError, match="key=value"):
        parse_params("novalue")
