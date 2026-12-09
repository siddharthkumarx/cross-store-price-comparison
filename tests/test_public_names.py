"""No store's or brand's own name on a public surface (owner decision, 9 Dec 2026).

The README, the dataset card, the docs, the templates, CITATION, the built dashboard
HTML and the text and alt text of every SVG show stores by alias and products by a
generic name. This test fails if any store name or host from config/retailers.yml, or
any brand from the latest offers, appears in them. The data files keep the store ids.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from crossprice.naming import brands
from crossprice.retailers import load_retailers
from crossprice.site import build

ROOT = Path(__file__).resolve().parents[1]


def _terms() -> list[str]:
    stores = load_retailers(ROOT / "config" / "retailers.yml")
    names = {r.name for r in stores}
    hosts = {r.host for r in stores} | {r.host.removeprefix("www.") for r in stores}
    # A brand of digits only ("107") is a number in prose, not a name.
    found = {b for b in brands(ROOT / "data") if len(b) >= 2 and not b.isdigit()}
    return sorted(names | hosts | found, key=len, reverse=True)


def _pattern(terms: list[str]) -> re.Pattern[str]:
    return re.compile(
        r"(?<![\w-])(?:" + "|".join(re.escape(t) for t in terms) + r")(?![\w-]|\.\w)",
        re.IGNORECASE,
    )


def _svg_text(svg: str) -> str:
    """The text a person reads in an SVG: its text, title and desc (alt text)."""
    return " ".join(
        re.findall(r"<(?:text|title|desc)\b[^>]*>(.*?)</(?:text|title|desc)>", svg, re.S)
    )


def _surfaces(site: Path) -> dict[str, str]:
    files = [
        ROOT / "README.md",
        ROOT / "data" / "README.md",
        ROOT / "CITATION.cff",
        *sorted((ROOT / "docs").rglob("*.md")),
        *sorted((ROOT / "templates").glob("*.j2")),
    ]
    out = {str(p.relative_to(ROOT)): p.read_text(encoding="utf-8") for p in files}
    for svg in sorted((ROOT / "assets").glob("*.svg")):
        out[str(svg.relative_to(ROOT))] = _svg_text(svg.read_text(encoding="utf-8"))
    out["site/index.html"] = site.read_text(encoding="utf-8")
    return out


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("site")
    return build(
        ROOT / "data", ROOT / "config" / "retailers.yml", ROOT / "config" / "public.yml", out / "s"
    )


def test_no_store_name_host_or_brand_on_a_public_surface(site: Path) -> None:
    terms = _terms()
    assert len(terms) > 20  # the config and the latest offers were read
    pattern = _pattern(terms)
    hits = {
        name: sorted({m.group(0) for m in pattern.finditer(text)})
        for name, text in _surfaces(site).items()
    }
    assert {k: v for k, v in hits.items() if v} == {}


def test_the_check_finds_a_name_in_prose_and_in_svg_alt_text() -> None:
    pattern = _pattern(["Cos Bar", "cosbar.com", "Augustinus Bader"])
    assert pattern.search("Read at Cos Bar today.")
    assert pattern.search("see https://cosbar.com/products/x")
    svg = '<svg><desc id="d">AUGUSTINUS BADER The Cream</desc><style>x{}</style></svg>'
    assert pattern.search(_svg_text(svg))
    assert not pattern.search("Beauty store B and a cream, 50 ml")
