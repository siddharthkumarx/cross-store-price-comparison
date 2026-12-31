"""The README and dataset card render from run files, with no template leftovers."""

from __future__ import annotations

import re
import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from crossprice.readme import (
    banned_words,
    check_rendered,
    context,
    incidents,
    render,
    template_words,
)
from crossprice.readme import main as readme_main
from crossprice.run import run
from tests.lists import GOODS, ROOT, T0, B, C, D, dyes, reader
from tests.test_run import cfg

DAY = timedelta(days=1)
TEMPLATES = ("README.md.j2", "DATASET_CARD.md.j2")


@pytest.fixture
def data(tmp_path: Path) -> Path:
    run(cfg(tmp_path), T0, reader(GOODS))
    goods = {
        **GOODS,
        1: {**GOODS[1], D: (GOODS[1][D][0], "5,99")},
        2: {**GOODS[2], B: ("MARKA LIPSTICK RUŽ 30", "8,00")},
    }
    run(cfg(tmp_path), T0 + timedelta(days=1), reader(goods))
    return tmp_path / "data"


@pytest.fixture
def rendered(data: Path) -> dict[str, str]:
    ctx = context(data, ROOT)
    return {name: render(ROOT / "templates" / name, ctx) for name in TEMPLATES}


def test_renders_are_clean(rendered: dict[str, str]) -> None:
    for name, text in rendered.items():
        assert check_rendered(text) == [], name
        assert not re.search(r"\b(TODO|TBD)\b", text)


def test_readme_client_part_comes_first(rendered: dict[str, str]) -> None:
    text = rendered["README.md.j2"]
    order = [
        "assets/hero.svg",
        "# Cross-store price comparison",
        "last-run.json",
        "Open the live page",
        "Your own report would use your products and your competitors",
        "## What does a daily cross-store price comparison give you?",
        "### What moved between 2026-12-28 and 2026-12-29",
        "## How do you know it is the same product?",
        "## Why can you trust these numbers?",
        "## How does it work?",
        "## What broke, and how was it fixed?",
        "## Want this for your own store?",
        "## FAQ",
        "## Data dictionary",
        "<summary><b>For engineers</b></summary>",
        "## License",
        "Built and maintained by Siddharth Kumar, Founder of SteadyData",
    ]
    positions = [text.index(s) for s in order]
    assert positions == sorted(positions)
    assert "https://steadydata.co/contact/" in text


def test_license_terms_are_the_current_ones(rendered: dict[str, str]) -> None:
    readme, card = rendered["README.md.j2"], rendered["DATASET_CARD.md.j2"]
    assert "Code: [PolyForm Noncommercial 1.0.0](LICENSE)" in readme
    assert "[CC BY-NC 4.0](LICENSE-DATA.md)" in readme
    assert "[license history](LICENSE-HISTORY.md)" in readme
    assert card.startswith("---\nlicense: cc-by-nc-4.0\n")
    assert "Code PolyForm Noncommercial 1.0.0, data CC BY-NC 4.0" in card


def test_numbers_come_from_the_run(rendered: dict[str, str]) -> None:
    text = rendered["README.md.j2"]
    assert "| Shampoo, 950 ml | €5.50 | **€4.70** | €5.29 | €5.99 | 27.4% |" in text
    assert "MARKA" not in text
    assert "1 price went down, 1 price went up, 1 product has a new cheapest chain" in text
    assert "| Lipstick, shade 30 | Drugstore B | 1 | €10.00 to €8.00, down 20.0% |" in text
    assert "2026-12-29" in text
    assert "$" not in re.sub(r"\{.*?\}", "", text)


def told(tmp_path: Path) -> dict[str, str]:
    ctx = context(tmp_path / "data", ROOT)
    return {name: render(ROOT / "templates" / name, ctx) for name in TEMPLATES}


def test_long_lists_of_moves_are_told_by_kind(tmp_path: Path) -> None:
    run(cfg(tmp_path), T0, reader({**GOODS, **dyes(14, "5,00")}))
    run(cfg(tmp_path), T0 + DAY, reader({**GOODS, **dyes(14, "7,00")}))
    text = told(tmp_path)["README.md.j2"]
    moved = text[text.index("### What moved") : text.index("## How do you know")]
    assert moved.count("Hair dye") == 1
    assert "| Hair dye | Drugstore A | 14 | up 40.0% |" in moved
    # A blank line would end the table: every row follows the one before.
    assert re.search(r"\| products \| price \|\n\|[-|: ]+\|\n\| Hair dye [^\n]+\n", moved)
    for name, whole in told(tmp_path).items():
        lines = whole.splitlines()
        for i, line in enumerate(lines[:-2]):
            broken = line.startswith("|") and not lines[i + 1] and lines[i + 2].startswith("|")
            assert not broken, (name, line)
        assert "\n\n\n" not in whole


def test_a_still_file_never_says_today(tmp_path: Path) -> None:
    """The README is rendered by a run. On a day without one, "today" is untrue (INC-012)."""
    for number, problems in enumerate([{}, {C: "http 403"}, {B: "x", C: "y"}]):
        run(cfg(tmp_path), T0 + number * DAY, reader(GOODS, problems))
        for name, text in told(tmp_path).items():
            own = text.split("## What broke")[0] + text.partition("## Want this")[2]
            assert not re.search(r"\b(today|yesterday|newest run)\b", own, re.I), name


def test_the_readme_names_a_missing_chain(tmp_path: Path) -> None:
    run(cfg(tmp_path), T0, reader(GOODS))
    run(cfg(tmp_path), T0 + DAY, reader(GOODS, {C: "http 403"}))
    files = told(tmp_path)
    missing = (
        "Supermarket C is not in this comparison: its price file could not be read on 29 Dec 2026."
    )
    text = files["README.md.j2"]
    assert missing in text[: text.index("## What does")]
    assert "three store chains" in text[: text.index("## What does")]
    assert "four store chains" not in text[: text.index("## What does")].lower()
    assert "4 store chains" not in text[: text.index("## What does")]
    assert "| Shampoo, 950 ml | €5.50 | €4.70 | not used | **€1.99** (sale) | 176.4% |" in text
    assert "so its price moves are not known." in text
    card = files["DATASET_CARD.md.j2"]
    assert missing in card
    assert "| Supermarket C | not used | none |" in card


def test_the_readme_of_a_held_day_dates_its_numbers(tmp_path: Path) -> None:
    run(cfg(tmp_path), T0, reader(GOODS))
    run(cfg(tmp_path), T0 + DAY, reader(GOODS, {B: "x", C: "y"}))
    for name, text in told(tmp_path).items():
        assert (
            "The run of 29 Dec 2026, 08:00 UTC was held by our own checks (2 of 4 chains read), "
            "so nothing new was published. These are still the numbers of 28 Dec 2026."
        ) in text, name


def test_the_readme_of_a_day_without_a_change(tmp_path: Path) -> None:
    run(cfg(tmp_path), T0, reader(GOODS))
    run(cfg(tmp_path), T0 + DAY, reader(GOODS))
    text = told(tmp_path)["README.md.j2"]
    assert "### What moved between 2026-12-28 and 2026-12-29" in text
    assert (
        "No chain changed a price of a compared product between 28 Dec 2026 and 29 Dec 2026."
    ) in text


def test_the_readme_says_that_a_run_came_late(tmp_path: Path) -> None:
    run(cfg(tmp_path), T0, reader(GOODS))
    run(cfg(tmp_path), T0 + DAY + timedelta(hours=6), reader(GOODS))
    for name, text in told(tmp_path).items():
        assert (
            "The run of 29 Dec 2026 came late: it was planned for 29 Dec 2026, 07:43 UTC "
            "and started 29 Dec 2026, 14:00 UTC."
        ) in text, name


def test_the_readme_of_a_day_with_the_old_files(tmp_path: Path) -> None:
    first = reader(GOODS)
    run(cfg(tmp_path), T0, first)
    run(cfg(tmp_path), T0 + DAY, lambda chains, _: first(chains, T0))
    files = told(tmp_path)
    assert "changed a price" not in files["README.md.j2"]
    assert "had published no new price files since then" in files["README.md.j2"]
    for name, text in files.items():
        assert "No price file was of that day: " in text, name


def test_a_second_run_of_a_day_tells_its_own_moves(tmp_path: Path) -> None:
    run(cfg(tmp_path), T0, reader(GOODS))
    lower = {**GOODS, 2: {**GOODS[2], B: (GOODS[2][B][0], "8,00")}}
    run(cfg(tmp_path), T0 + DAY, reader(lower))
    run(cfg(tmp_path), T0 + DAY + timedelta(hours=3), reader(GOODS))
    files = told(tmp_path)
    text = files["README.md.j2"]
    assert "1 price went up." in text
    assert "went down" not in text
    assert "Every move of 2026-12-29, one per row: " in text  # of both runs
    assert "| 2 on 2026-12-29 |" in files["DATASET_CARD.md.j2"]  # the day's file holds both runs


def test_every_column_of_the_file_is_in_the_dictionary(
    rendered: dict[str, str], data: Path
) -> None:
    header = (data / "latest" / "comparison.csv").read_text(encoding="utf-8").splitlines()[0]
    text = rendered["README.md.j2"]
    for column in header.split(","):
        name = re.sub(r"^(drugstore|supermarket|hypermarket)-[a-z]_", "<chain>_", column)
        assert f"| `{name}` |" in text, column


def test_only_incidents_of_this_version_are_told() -> None:
    told = incidents(ROOT / "docs" / "incidents.md", first=11)
    assert told
    assert told[0]["id"] == "INC-011"
    assert all(i["what"] and i["fix"] for i in told)


# -- the owner's wording rule ---------------------------------------------------------
@pytest.mark.parametrize(
    "word",
    ["Example", "example values", "for example", "The first sample", "sampled",
     "illustrative", "synthetic", "invented", "dummy", "placeholder", "mock data",
     "demo data", "fake", "Lorem"],
)  # fmt: skip
def test_a_banned_word_fails_the_guard(word: str) -> None:
    assert any("banned word" in p for p in check_rendered(f"Rows: {word}."))


def test_free_sample_passes() -> None:
    assert check_rendered("**[Ask for a free sample](https://steadydata.co/contact/)**") == []


def test_templates_and_the_page_pass_the_wording_rule() -> None:
    for name in TEMPLATES:
        assert template_words((ROOT / "templates" / name).read_text()) == [], name
    page = ROOT / "src" / "crossprice" / "site_assets" / "page.html.j2"
    # "placeholder" is also the name of an HTML attribute.
    assert template_words(page.read_text().replace(" placeholder=", " hint=")) == []
    assert template_words("{% if no %}An example.{% endif %}{{ row.x }}") == ["example"]


def test_a_banned_word_fails_the_render_and_writes_nothing(tmp_path: Path, data: Path) -> None:
    root = tmp_path / "root"
    for part in ("config", "docs", "templates"):
        shutil.copytree(ROOT / part, root / part)
    card = root / "templates" / "DATASET_CARD.md.j2"
    card.write_text(card.read_text() + "\nExample values follow.\n")
    with pytest.raises(SystemExit, match=r"DATASET_CARD\.md\.j2: banned word 'Example'"):
        readme_main(["--data", str(data), "--root", str(root)])
    assert not (root / "README.md").exists()


def test_workflow_step_names_pass_the_wording_rule() -> None:
    for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        names = re.findall(r"^\s*-?\s*name:\s*(.+)$", wf.read_text(), re.M)
        assert banned_words("\n".join(names)) == [], wf.name


def test_nobody_is_told_that_every_chain_sells_every_product(tmp_path: Path) -> None:
    run(cfg(tmp_path), T0, reader(GOODS))
    for name, text in told(tmp_path).items():
        assert "each sold by at least two of them" in text, name
