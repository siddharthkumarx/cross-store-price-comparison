"""scripts/recount.py counts every published number again, without the page's code."""

from __future__ import annotations

import subprocess
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from crossprice.readme import context, render
from crossprice.run import run
from crossprice.site import build
from crossprice.visuals import write_all
from tests.lists import CHAINS, GOODS, PUBLIC, ROOT, T0, B, C, Goods, dyes, reader
from tests.test_run import cfg

DAY = timedelta(days=1)
LOW: Goods = {**GOODS, **dyes(14, "5,00")}
HIGH: Goods = {
    **GOODS,
    **dyes(14, "7,00"),
    2: {**GOODS[2], B: (GOODS[2][B][0], "8,00")},
}
Run = tuple[timedelta, Goods | None, dict[str, str]]
DAYS: dict[str, list[Run]] = {
    "the first day": [(0 * DAY, LOW, {})],
    "a day with moves": [(0 * DAY, LOW, {}), (DAY, HIGH, {})],
    "a day without a move": [(0 * DAY, LOW, {}), (DAY, LOW, {})],
    "one chain missing": [(0 * DAY, LOW, {}), (DAY, HIGH, {C: "http 403"})],
    "the chain is back": [(0 * DAY, LOW, {}), (DAY, LOW, {C: "x"}), (2 * DAY, HIGH, {})],
    "two chains missing, held": [(0 * DAY, LOW, {}), (DAY, HIGH, {B: "x", C: "y"})],
    "a run that stopped": [(0 * DAY, LOW, {}), (DAY, None, {})],
    "a late run": [(0 * DAY, LOW, {}), (DAY + timedelta(hours=7), HIGH, {})],
    "a day without a run": [(0 * DAY, LOW, {}), (2 * DAY, HIGH, {})],
    "two runs on one day": [
        (0 * DAY, LOW, {}),
        (DAY, HIGH, {}),
        (DAY + timedelta(hours=2), LOW, {}),
    ],
}


def broken(*_: object) -> list[Any]:
    raise RuntimeError("no network")


def publish(root: Path, runs: list[Run]) -> None:
    for after, goods, problems in runs:
        run(cfg(root), T0 + after, reader(goods, problems) if goods else broken)
    build(root / "data", CHAINS, PUBLIC, root / "site")
    write_all(root / "data", CHAINS, root / "assets")
    facts = context(root / "data", ROOT)
    for template, target in (("README.md.j2", "README.md"), ("DATASET_CARD.md.j2", "card.md")):
        (root / target).write_text(render(ROOT / "templates" / template, facts), encoding="utf-8")


def recount(root: Path) -> subprocess.CompletedProcess[str]:
    where = {"data": "data", "page": "site/index.html", "readme": "README.md", "card": "card.md"}
    args = [x for k, v in {**where, "assets": "assets"}.items() for x in (f"--{k}", str(root / v))]
    # -S and -I: no installed package, so nothing of the page's code can be imported.
    script = str(ROOT / "scripts" / "recount.py")
    return subprocess.run(
        [sys.executable, "-I", "-S", script, *args], capture_output=True, text=True
    )


@pytest.mark.parametrize("kind", DAYS)
def test_every_published_number_agrees(tmp_path: Path, kind: str) -> None:
    publish(tmp_path, DAYS[kind])
    result = recount(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert ", 0 differ" in result.stdout


@pytest.mark.parametrize(
    ("file", "old", "new", "named"),
    [
        ("site/index.html", 'value">17</div>', 'value">18</div>', "Products compared"),
        ("site/index.html", "shade 2; shade 3;", "shade 3;", "every price move"),
        ("site/index.html", "<b>€1.99</b>", "<b>€1.89</b>", "one line per kind"),
        ("README.md", "14 | up 40.0%", "13 | up 40.0%", "price moves by kind"),
        ("card.md", "| 17 |", "| 71 |", "rows of comparison.csv"),
        ("data/public/feed.json", '"held_total": 2', '"held_total": 3', "comparison: held_total"),
        ("data/latest/comparison.csv", ",1.99,", ",2.99,", "lowest, highest, gap"),
    ],
)  # fmt: skip
def test_a_wrong_number_is_found(tmp_path: Path, file: str, old: str, new: str, named: str) -> None:
    publish(tmp_path, DAYS["a day with moves"])
    path = tmp_path / file
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    result = recount(tmp_path)
    assert result.returncode == 1
    assert named in result.stdout


def test_the_recount_uses_none_of_the_pages_code() -> None:
    text = (ROOT / "scripts" / "recount.py").read_text(encoding="utf-8")
    assert "from crossprice" not in text
    assert "import crossprice" not in text
