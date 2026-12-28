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
from tests.lists import GOODS, ROOT, T0, B, D, reader
from tests.test_run import cfg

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
        "### What moved in the newest run",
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
    assert "| Lipstick, shade 30 | Drugstore B | €10.00 | €8.00 | -20.0% |" in text
    assert "2026-12-29" in text
    assert "$" not in re.sub(r"\{.*?\}", "", text)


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
