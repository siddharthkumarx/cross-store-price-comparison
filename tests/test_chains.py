"""The chain list (config/chains.yml)."""

from __future__ import annotations

from pathlib import Path

import pytest

from crossprice.chains import load_chains
from tests.lists import CHAINS


def test_the_four_chains_keep_their_letters() -> None:
    assert {c.id: c.alias for c in load_chains(CHAINS)} == {
        "drugstore-a": "Drugstore A",
        "drugstore-b": "Drugstore B",
        "supermarket-c": "Supermarket C",
        "hypermarket-d": "Hypermarket D",
    }


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("alias: Drugstore B", "alias: Drugstore A"),
        ("id: drugstore-b", "id: Drugstore B"),
        ("page: https://bipa.hr", "page: http://bipa.hr"),
        ('branch: "Zagreb_1947_"', 'branch: "Zagreb_(1947_"'),
    ],
)
def test_a_wrong_entry_is_refused(tmp_path: Path, old: str, new: str) -> None:
    text = CHAINS.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "chains.yml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(Exception):  # noqa: B017, PT011
        load_chains(path)
