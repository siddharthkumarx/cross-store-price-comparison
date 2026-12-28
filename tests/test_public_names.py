"""No chain's or brand's own name on a public surface (owner decision, 9 Dec 2026).

The README, the dataset card, the docs, the templates, CITATION, the page, and the text
and alt text of every SVG show chains by alias and products by kind. This test fails if a
chain's name or host, or a well-known brand of the price files, appears in them. The data
files keep the names as published, and config/chains.yml the addresses.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from crossprice.chains import load_chains
from crossprice.run import run
from crossprice.site import build
from tests.lists import CHAINS, GOODS, PUBLIC, ROOT, T0, reader
from tests.test_run import cfg

NAMES = ("Bipa", "Müller", "Mueller", "Konzum", "Kaufland", "dm")
BRANDS = (
    "Nivea", "Essence", "Catrice", "Maybelline", "L'Oreal", "Loreal", "Garnier", "Dove", "Persil",
    "Ariel", "Lenor", "Bref", "Somat", "Finish", "Afrodita", "Bourjois", "Rimmel", "Pupa",
    "Labello", "Gillette", "Colgate", "Sensodyne", "Pampers", "Violeta", "Ornel", "Palette",
)  # fmt: skip


def _pattern(terms: tuple[str, ...]) -> re.Pattern[str]:
    return re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, terms)) + r")(?![\w-])")


def _svg_text(svg: str) -> str:
    """The text a person reads in an SVG: its text, title and desc (alt text)."""
    return " ".join(
        re.findall(r"<(?:text|title|desc)\b[^>]*>(.*?)</(?:text|title|desc)>", svg, re.S)
    )


@pytest.fixture(scope="module")
def surfaces(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    files = [
        ROOT / "README.md",
        ROOT / "data" / "README.md",
        ROOT / "CITATION.cff",
        *sorted((ROOT / "docs").rglob("*.md")),
        *sorted((ROOT / "templates").glob("*.j2")),
    ]
    out = {str(p.relative_to(ROOT)): p.read_text(encoding="utf-8") for p in files if p.exists()}
    for svg in sorted((ROOT / "assets").glob("*.svg")):
        out[str(svg.relative_to(ROOT))] = _svg_text(svg.read_text(encoding="utf-8"))
    tmp = tmp_path_factory.mktemp("names")
    data = ROOT / "data"
    if not (data / "runs.jsonl").exists():
        run(cfg(tmp), T0, reader(GOODS))
        data = tmp / "data"
    build(data, CHAINS, PUBLIC, tmp / "site")
    for name in ("index.html", "data/products.json"):
        out[f"site/{name}"] = (tmp / "site" / name).read_text(encoding="utf-8")
    return out


def test_no_chain_name_host_or_brand_on_a_public_surface(surfaces: dict[str, str]) -> None:
    hosts = tuple(urlsplit(c.page).netloc.removeprefix("www.") for c in load_chains(CHAINS))
    assert len(hosts) == 4
    pattern = _pattern(NAMES + hosts + BRANDS)
    hits = {n: sorted({m.group(0) for m in pattern.finditer(t)}) for n, t in surfaces.items()}
    assert {k: v for k, v in hits.items() if v} == {}


def test_the_check_finds_a_name_in_prose_and_in_svg_alt_text() -> None:
    pattern = _pattern((*NAMES, "konzum.hr"))
    assert pattern.search("Read at Konzum today.")
    assert pattern.search("see https://www.konzum.hr/cjenici")
    assert pattern.search(_svg_text('<svg><desc id="d">Bipa, 50 ml</desc></svg>'))
    assert not pattern.search("Drugstore A and a cream, 50 ml")


def test_the_page_files_exist() -> None:
    assets = Path(ROOT / "src" / "crossprice" / "site_assets")
    assert {"page.html.j2", "style.css", "app.js"} <= {p.name for p in assets.iterdir()}
