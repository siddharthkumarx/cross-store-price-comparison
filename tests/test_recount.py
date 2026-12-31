"""scripts/recount.py counts every published number again, without the page's code."""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from collections.abc import Iterator, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from crossprice.chains import Chain
from crossprice.reading import ChainRead
from crossprice.readme import context, render
from crossprice.run import Reader, run
from crossprice.site import build
from crossprice.visuals import write_all
from tests.lists import CHAINS, GOODS, PUBLIC, ROOT, T0, A, B, C, D, Goods, dyes, read, reader
from tests.test_run import cfg

DAY = timedelta(days=1)
LOW: Goods = {**GOODS, **dyes(14, "5,00")}
HIGH: Goods = {
    **GOODS,
    **dyes(14, "7,00"),
    2: {**GOODS[2], B: (GOODS[2][B][0], "8,00")},
}


def files_of(days: dict[str, int], goods: Goods) -> Reader:
    """Every chain serves the file of the day given for it, or of its own day."""

    def reads(chains: Sequence[Chain], now: datetime) -> list[ChainRead]:
        return [read(c.id, goods, T0 + days[c.id] * DAY if c.id in days else now) for c in chains]

    return reads


Run = tuple[timedelta, Goods | Reader | None, dict[str, str]]
DAYS: dict[str, list[Run]] = {
    "the first day": [(0 * DAY, LOW, {})],
    "a day with moves": [(0 * DAY, LOW, {}), (DAY, HIGH, {})],
    "a day without a move": [(0 * DAY, LOW, {}), (DAY, LOW, {})],
    "one chain missing": [(0 * DAY, LOW, {}), (DAY, HIGH, {C: "http 403"})],
    "the chain is back": [(0 * DAY, LOW, {}), (DAY, LOW, {C: "x"}), (2 * DAY, HIGH, {})],
    "two chains missing, held": [(0 * DAY, LOW, {}), (DAY, HIGH, {B: "x", C: "y"})],
    "a run that stopped": [(0 * DAY, LOW, {}), (DAY, None, {})],
    "a late run": [(0 * DAY, LOW, {}), (DAY + timedelta(hours=7), HIGH, {})],
    "one old file again": [(0 * DAY, LOW, {}), (DAY, files_of({A: 0}, LOW), {})],
    "all the old files again": [
        (0 * DAY, LOW, {}),
        (DAY, files_of(dict.fromkeys((A, B, C, D), 0), LOW), {}),
    ],
    "an older file came back": [
        (0 * DAY, LOW, {}),
        (DAY, LOW, {}),
        (2 * DAY, files_of({A: 0}, HIGH), {}),
    ],
    "the day after an older file": [
        (0 * DAY, LOW, {}),
        (DAY, LOW, {}),
        (2 * DAY, files_of({A: 0}, HIGH), {}),
        (3 * DAY, HIGH, {}),
    ],
    "a sale that ended": [
        (0 * DAY, {**GOODS, **dyes(14, "4,00*")}, {}),
        (DAY, {**GOODS, **dyes(14, "7,00")}, {}),
    ],
    "a late run, then a held one": [
        (0 * DAY, LOW, {}),
        (DAY + timedelta(hours=7), HIGH, {}),
        (2 * DAY, HIGH, {B: "x", C: "y"}),
    ],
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
        chosen = reader(goods, problems) if isinstance(goods, dict) else goods or broken
        run(cfg(root), T0 + after, chosen)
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


@pytest.fixture(scope="module")
def script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("recount", ROOT / "scripts" / "recount.py")
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def changed(text: str, seen: str) -> Iterator[tuple[str, str]]:
    """``text`` with one number changed, for each number inside the matches of ``seen``."""
    for part in re.finditer(seen, text, re.S):
        escaped = r"(?:&#x?|\\u)[0-9a-f]+"  # &#39; and \u0027 are an apostrophe
        for m in re.finditer(rf"{escaped}|(?P<n>\d+)", part[0]):
            if not m["n"]:
                continue
            at = part.start() + m.end() - 1
            other = str((int(text[at]) + 1) % 10)
            around = text[max(0, at - 60) : at] + f"[{other}]" + text[at + 1 : at + 30]
            yield text[:at] + other + text[at + 1 :], around


# What a reader or a search engine sees of a page: the text between the tags, the
# descriptions and the structured data; of a Markdown file all but its link addresses.
PAGE_TEXT = (
    r"(?<=>)[^<>]*\d[^<>]*(?=<)|(?<=description\" content=\")[^\"]*|"
    r"(?<=<script type=\"application/ld\+json\">).*?(?=</script>)"
)
PLAIN_TEXT = (
    r"(?:(?<=alt=\")[^\"]*(?=\"))|(?<=\n)(?![ ]*<)[^\n]*?(?=\]\(|\n)|(?<=\))[^\n]*?(?=\]\(|\n)"
)


@pytest.mark.parametrize(
    "kind",
    ["a day with moves", "one chain missing", "two chains missing, held", "a late run"],
)
def test_no_number_can_change_unseen(tmp_path: Path, script: ModuleType, kind: str) -> None:
    """Every number of the page, the README, the card and the pictures, one by one."""
    publish(tmp_path, DAYS[kind])
    raw = script.Raw(tmp_path / "data")
    texts = {
        name: (tmp_path / name).read_text(encoding="utf-8")
        for name in ("site/index.html", "README.md", "card.md")
    }

    def off(name: str, text: str) -> bool:
        got = script.Report()
        now = {**texts, name: text}
        try:
            if name == "site/index.html":
                script.check_page(got, raw, now[name], tmp_path / "site")
            else:
                script.check_readme(got, raw, now["README.md"], now["card.md"])
        except (LookupError, TypeError, ValueError):
            return True  # the text no longer has its own form: the script stops with an error
        return any(not line[5] for line in got.lines)

    unseen = []
    for name, seen in (
        ("site/index.html", PAGE_TEXT),
        ("README.md", PLAIN_TEXT),
        ("card.md", PLAIN_TEXT),
    ):
        assert not off(name, texts[name])
        body = texts[name].partition("## What broke")[0]
        tried = 0
        for text, around in changed(body, seen):
            tried += 1
            if not off(name, text + texts[name][len(body) :]):
                unseen.append(f"{name}: {around}")
        assert tried > 20
    assert not unseen, "\n".join(unseen)


def test_no_number_of_a_picture_can_change_unseen(tmp_path: Path, script: ModuleType) -> None:
    publish(tmp_path, DAYS["a day with moves"])
    raw, assets = script.Raw(tmp_path / "data"), tmp_path / "assets"
    unseen = []
    for path in sorted(assets.glob("*.svg")):
        good = path.read_text(encoding="utf-8")
        for text, around in changed(re.sub(r"<style.*?</style>", "", good, flags=re.S), PAGE_TEXT):
            path.write_text(text, encoding="utf-8")
            got = script.Report()
            try:
                script.check_pictures(got, raw, assets)
            except (LookupError, TypeError, ValueError):
                continue
            if all(line[5] for line in got.lines):
                unseen.append(f"{path.name}: {around}")
        path.write_text(good, encoding="utf-8")
    assert not unseen, "\n".join(unseen)


@pytest.mark.parametrize("fault", ["emptied", "doubled"])
def test_a_list_that_lost_or_doubled_a_row_is_found(tmp_path: Path, fault: str) -> None:
    publish(tmp_path, DAYS["a day with moves"])
    path = tmp_path / "site" / "index.html"
    html = path.read_text(encoding="utf-8")
    start = html.index('<ul class="list">') + len('<ul class="list">')
    end = html.index("</ul>", start)
    assert "<li" in html[start:end]
    now = "" if fault == "emptied" else html[start:end] * 2
    path.write_text(html[:start] + now + html[end:], encoding="utf-8")
    result = recount(tmp_path)
    assert result.returncode == 1
    assert "the others" in result.stdout


def test_the_recount_uses_none_of_the_pages_code() -> None:
    text = (ROOT / "scripts" / "recount.py").read_text(encoding="utf-8")
    assert "from crossprice" not in text
    assert "import crossprice" not in text
