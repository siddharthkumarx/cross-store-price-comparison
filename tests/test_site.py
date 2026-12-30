"""The public page (crossprice.site)."""

from __future__ import annotations

import json
import re
from datetime import timedelta
from pathlib import Path

import pytest

from crossprice.run import run
from crossprice.site import apart, build
from tests.lists import CHAINS, GOODS, PUBLIC, T0, B, C, D, reader
from tests.test_run import cfg

DAY = timedelta(days=1)


def page(tmp_path: Path) -> str:
    out = build(tmp_path / "data", CHAINS, PUBLIC, tmp_path / "site")
    return out.read_text(encoding="utf-8")


def words(html: str) -> str:
    body = re.sub(r"<(script|style|svg)\b.*?</\1>", " ", html, flags=re.S)
    return " ".join(re.sub(r"<[^>]+>", " ", body).split())


@pytest.fixture
def published(tmp_path: Path) -> Path:
    run(cfg(tmp_path), T0, reader(GOODS))
    return tmp_path


def test_the_first_lines_say_what_it_is_and_that_a_report_is_the_buyers_own(
    published: Path,
) -> None:
    text = words(page(published))
    first = text.index("The same barcode at two to four store chains")
    second = text.index("Your own report compares your products with your competitors")
    assert first < second < text.index("Last run ok")
    assert "Croatia" in text


def test_prices_are_in_euro_and_nothing_is_said_about_stock(published: Path) -> None:
    html = page(published)
    text = words(html)
    assert "€1.99" in text
    assert "$" not in text
    assert "USD" not in html
    assert not re.search(r"\b(in|out of|back in) stock\b", text)
    assert "no loyalty prices, no coupons and no stock" in text


def test_a_sale_and_the_lowest_price_are_marked(published: Path) -> None:
    html = page(published)
    assert '<span class="chip low">Hypermarket D <b>€1.99</b> <i>sale</i></span>' in html
    assert '<span class="chip">Drugstore A <b>€5.50</b></span>' in html


def test_the_free_check_finds_its_words(published: Path) -> None:
    # The daily check of our pages (F1, face.py) reads this number and this time.
    html = page(published)
    assert '<div class="label">Products compared</div><div class="value">3</div>' in html
    assert "2026-12-28 08:00 UTC" in html
    assert "Prices from " not in html


def test_the_first_day_promises_moves_and_the_second_shows_them(published: Path) -> None:
    assert "From the second run on" in words(page(published))
    goods = {
        **GOODS,
        1: {**GOODS[1], D: (GOODS[1][D][0], "5,99")},
        2: {**GOODS[2], B: ("MARKA LIPSTICK RUŽ 30", "8,00")},
    }
    run(cfg(published), T0 + DAY, reader(goods))
    text = words(page(published))
    assert "From the second run on" not in text
    assert "Lipstick, shade 30 down 20.0% Drugstore B €10.00 €8.00" in text
    assert "Shampoo, 950 ml new cheapest chain Drugstore B Hypermarket D Drugstore B" in text


def test_a_held_day_dates_its_prices(published: Path) -> None:
    run(cfg(published), T0 + DAY, reader(GOODS, {B: "x", C: "y"}))
    text = words(page(published))
    assert "Last run held" in text
    assert "Prices from 2026-12-28 08:00 UTC" in text
    assert "who is cheapest on 28 Dec 2026?" in text
    assert "not today's" in text.replace("&#39;", "'")


def test_a_missing_chain_is_named(published: Path) -> None:
    run(cfg(published), T0 + DAY, reader(GOODS, {C: "http 403"}))
    text = words(page(published))
    assert "3 of 4 chains read" in text
    assert "Supermarket C supermarket not used today" in text


def test_the_product_list_for_the_table(published: Path) -> None:
    page(published)
    data = json.loads((published / "site" / "data" / "products.json").read_text(encoding="utf-8"))
    assert data["chains"] == ["Drugstore A", "Drugstore B", "Supermarket C", "Hypermarket D"]
    assert data["rows"][0][:4] == ["Shampoo, 950 ml", 1, "Shampoo", 176.4]
    assert data["rows"][0][4] == [[0, 550, 0], [1, 470, 0], [2, 529, 0], [3, 199, 1]]
    assert len(data["rows"]) == 3
    assert (published / "site" / "data" / "comparison.csv").exists()


def test_structured_data_is_valid_json(published: Path) -> None:
    html = page(published)
    block = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    assert block is not None
    body = json.loads(block.group(1))
    assert body["@type"] == "Dataset"
    assert body["creator"]["name"] == "SteadyData"


def test_before_the_first_run(tmp_path: Path) -> None:
    assert "No run yet" in words(page(tmp_path))


def test_the_page_and_the_readme_promise_what_the_website_sells(published: Path) -> None:
    """Weekly Watch checks once a week, so "a short email every morning" was no true promise
    (until 30 Dec 2026). The plans: https://steadydata.co/pricing/"""
    readme = (Path(__file__).resolve().parents[1] / "templates" / "README.md.j2").read_text()
    for text in (words(page(published)), " ".join(readme.split())):
        assert "a change report comes every day or once a week, with your own Google Sheet" in text
        assert "every morning" not in text


def test_words_and_numbers_stand_apart_without_the_layout(published: Path) -> None:
    """Search engines read the text without the layout: "compared5,485" is no word."""
    html = page(published)
    body = re.sub(r"<(script|style|svg)\b.*?</\1>", "", html[html.index("<main") :], flags=re.S)
    block = r"</?(?:li|p|ul|ol|h\d|div|section|figure|figcaption|table|t[rdh]|br|dt|dd|dl)\b[^>]*>"
    text = re.sub(r"<[^>]+>", "", re.sub(block, "\n", body))
    assert re.findall(r"[a-z]{3}[€\d][\d,.]+|\d[A-Z][a-z]+|\d(?:sale|lowest)\b", text) == []
    assert "Drugstore A €5.50 " in text
    assert "€1.99 sale" in text
    assert apart("<b>10</b>% of <i>it</i>.") == "<b>10</b>% of <i>it</i>."
