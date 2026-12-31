"""The public page (crossprice.site)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Sequence
from datetime import datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from crossprice.chains import Chain
from crossprice.reading import ChainRead
from crossprice.run import Reader, run
from crossprice.site import apart, build
from tests.lists import CHAINS, GOODS, PUBLIC, ROOT, T0, A, B, C, D, Goods, dyes, read, reader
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


def test_the_first_screen_says_what_where_how_fresh_and_why(published: Path) -> None:
    text = words(page(published))
    text = text[text.index("Get this for your own competitors") :]
    order = [
        "The same product at four store chains: who is cheapest?",
        "Prices read on 28 Dec 2026, 08:00 UTC",
        "We compare the shelf prices of 3 beauty, personal care and household products",
        "in Croatia",
        "at least two of them",
        "Why it matters for your store",
        "where others are cheaper than you, and where you could ask more",
        "Your own report compares your products with your competitors",
        "Last run ok",
        "Products compared 3",
    ]
    places = [text.index(x) for x in order]
    assert places == sorted(places)


def test_a_still_page_never_says_today(tmp_path: Path) -> None:
    """Nobody rebuilds the page on a day without a run: "today" would then be untrue
    (INC-012). Every heading and number names the day of its prices."""
    for day_number, problems in enumerate([{}, {C: "http 403"}, {B: "x", C: "y"}]):
        run(cfg(tmp_path), T0 + day_number * DAY, reader(GOODS, problems))
        html = page(tmp_path)
        everything = html + json.dumps(re.findall(r'content="([^"]*)"', html))
        assert not re.search(r"\b(today|yesterday|tomorrow|this morning)\b", everything, re.I)
        assert "Where was each product cheapest on 28 Dec 2026?" in words(html) or day_number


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


def labelled(html: str) -> str:
    """The text with the labels that a phone shows before each cell."""
    return words(re.sub(r'<td([^>]*) data-label="([^"]+)"([^>]*)>', r"<td>\2 ", html))


def test_the_first_day_promises_moves_and_the_second_shows_them(published: Path) -> None:
    assert "From the next comparison on" in words(page(published))
    goods = {
        **GOODS,
        1: {**GOODS[1], D: (GOODS[1][D][0], "5,99")},
        2: {**GOODS[2], B: ("MARKA LIPSTICK RUŽ 30", "8,00")},
    }
    run(cfg(published), T0 + DAY, reader(goods))
    text = words(page(published))
    assert "From the next comparison on" not in text
    assert "Lipstick, shade 30 at Drugstore B €10.00 to €8.00 down 20.0%" in text
    assert "Hypermarket D was cheapest, now Drugstore B: Shampoo, 950 ml" in text
    assert "Price moves 2 1 up, 1 down since 28 Dec 2026" in text
    assert "New cheapest chain 1 product since 28 Dec 2026" in text


def test_a_held_day_dates_its_prices(published: Path) -> None:
    run(cfg(published), T0 + DAY, reader(GOODS, {B: "x", C: "y"}))
    text = words(page(published))
    assert "Last run held" in text
    assert "Prices read on 28 Dec 2026, 08:00 UTC" in text
    assert (
        "The run of 29 Dec 2026, 08:00 UTC was held by our own checks (2 of 4 chains read), "
        "so nothing new was published. These are still the prices of 28 Dec 2026."
    ) in text
    assert "at four store chains" in text  # the shown prices are of all four
    assert "published on 1 of 2 days since 28 Dec 2026" in text
    # The daily check of our pages looks for a held run and the time of the shown prices.
    assert "Prices from 2026-12-28 08:00 UTC" in text


def test_a_run_that_stopped_is_told(published: Path) -> None:
    def broken(*_: object) -> list[ChainRead]:
        raise RuntimeError("no network")

    run(cfg(published), T0 + DAY, broken)
    text = words(page(published))
    assert "The run of 29 Dec 2026, 08:00 UTC stopped with an error" in text
    assert "These are still the prices of 28 Dec 2026." in text


def test_a_missing_chain_is_named(published: Path) -> None:
    run(cfg(published), T0 + DAY, reader(GOODS, {C: "http 403"}))
    text = words(page(published))
    assert "3 of 4 chains read" in text
    assert "The same product at three store chains" in text
    assert "at three store chains in Croatia" in text
    assert (
        "Supermarket C is not in this comparison: its price file could not be read on 29 Dec 2026."
    ) in text
    assert "Supermarket C is not in this comparison, so its price moves are not known." in text
    row = "Supermarket C Kind supermarket Price file of not used Barcodes read none Compared none"
    assert row in labelled(page(published))
    assert "four" not in text[: text.index("Which chains")].lower()


def test_the_day_after_a_missing_chain_owns_up_to_the_gap(published: Path) -> None:
    run(cfg(published), T0 + DAY, reader(GOODS, {C: "http 403"}))
    goods = {**GOODS, 1: {**GOODS[1], C: (GOODS[1][C][0], "4,99")}}
    run(cfg(published), T0 + 2 * DAY, reader(goods))
    text = words(page(published)).replace("&#39;", "'")
    assert (
        "Supermarket C was not in the comparison of 29 Dec 2026, so its price moves are not known."
    ) in text


def test_a_day_without_a_price_change(published: Path) -> None:
    run(cfg(published), T0 + DAY, reader(GOODS))
    text = words(page(published))
    assert (
        "No chain changed a price of a compared product between 28 Dec 2026 and 29 Dec 2026."
    ) in text
    assert "Price moves 0" in text


def test_the_file_of_the_day_before_served_again_is_told(published: Path) -> None:
    """On a holiday a chain leaves its old file up. "No price moved" would be a guess."""

    def reads(chains: Sequence[Chain], now: datetime) -> list[ChainRead]:
        return [read(c.id, GOODS, T0 if c.id == A else now) for c in chains]

    run(cfg(published), T0 + DAY, reads)
    text = words(page(published)).replace("&#39;", "'")
    assert "Not every price file was of that day: Drugstore A's of 28 Dec 2026." in text
    assert "Drugstore A had published no new price file since then, so no move can show." in text


def test_a_late_run_says_so(published: Path) -> None:
    assert "came late" not in words(page(published))
    run(cfg(published), T0 + DAY + timedelta(hours=6), reader(GOODS))
    assert (
        "The run of 29 Dec 2026 came late: it was planned for 29 Dec 2026, 07:43 UTC "
        "and started 29 Dec 2026, 14:00 UTC."
    ) in words(page(published))


def served(**files: Any) -> Reader:
    """A reader whose chains serve the file of the day given (their own day otherwise):
    chain letter -> (day of the file, goods in it)."""
    by_id = {{"a": A, "b": B, "c": C, "d": D}[k]: v for k, v in files.items()}

    def reads(chains: Sequence[Chain], now: datetime) -> list[ChainRead]:
        return [
            read(c.id, by_id[c.id][1], T0 + by_id[c.id][0] * DAY)
            if c.id in by_id
            else read(c.id, GOODS, now)
            for c in chains
        ]

    return reads


CHEAPER: Goods = {**GOODS, 1: {**GOODS[1], D: (GOODS[1][D][0], "1,49")}}


def test_an_older_file_served_after_a_newer_one_moves_no_price(published: Path) -> None:
    """The chain put the file of two days before back: its prices did not go down."""
    run(cfg(published), T0 + DAY, reader(GOODS))
    run(cfg(published), T0 + 2 * DAY, served(d=(0, CHEAPER)))
    text = words(page(published)).replace("&#39;", "'")
    assert (
        "Hypermarket D's price file of 28 Dec 2026 is older than the one we read before, "
        "so its price moves are not known."
    ) in text
    assert "€1.99 to €1.49" not in text
    assert "Price moves 0" in text
    # The day after, the newest file is there again: that is no rise either.
    run(cfg(published), T0 + 3 * DAY, reader(GOODS))
    text = words(page(published))
    assert (
        "The comparison of 30 Dec 2026 held an older price file of Hypermarket D, "
        "so its price moves are not known."
    ) in text
    assert "€1.49 to €1.99" not in text


def test_nothing_moved_is_said_only_of_chains_that_we_know(published: Path) -> None:
    run(cfg(published), T0 + DAY, served(a=(0, GOODS), b=(0, GOODS)))
    text = words(page(published))
    assert "No chain changed a price" not in text
    assert (
        "Supermarket C and Hypermarket D changed no price of a compared product "
        "between 28 Dec 2026 and 29 Dec 2026."
    ) in text


def test_a_day_whose_files_are_all_the_old_ones(published: Path) -> None:
    run(cfg(published), T0 + DAY, reader_of(T0))
    text = words(page(published))
    assert "No price file was of that day: " in text
    assert "Not every price file" not in text
    assert "changed a price" not in text
    assert "changed no price" not in text
    assert "Price moves not known no new price file since 28 Dec 2026" in text
    assert "New cheapest chain not known no new price file since 28 Dec 2026" in text


def reader_of(day: datetime) -> Reader:
    first = reader(GOODS)
    return lambda chains, _: first(chains, day)


def test_a_sale_that_ended_is_told_beside_the_rises(published: Path) -> None:
    many = dyes(14, "4,00*")
    run(cfg(published), T0 + DAY, reader({**GOODS, **many}))
    run(cfg(published), T0 + 2 * DAY, reader({**GOODS, **dyes(14, "5,00")}))
    text = words(page(published))
    assert "14 prices went up" in text
    assert (
        "Drugstore A marked 14 products as a sale in its file of 29 Dec 2026 and none "
        "in that of 30 Dec 2026: when a sale ends, the price goes up again."
    ) in text
    run(cfg(published), T0 + 3 * DAY, reader({**GOODS, **dyes(14, "5,50")}))
    assert "when a sale ends" not in words(page(published))


def test_a_late_run_beside_a_held_one(published: Path) -> None:
    """The two sentences speak of two runs, and each one names its own."""
    run(cfg(published), T0 + DAY + timedelta(hours=6), reader(GOODS))
    run(cfg(published), T0 + 2 * DAY, reader(GOODS, {B: "x", C: "y"}))
    text = words(page(published))
    assert "The run of 29 Dec 2026 came late" in text
    assert "The run of 30 Dec 2026, 08:00 UTC was held" in text
    assert "This run" not in text


def test_a_chain_without_a_file_of_our_branch(published: Path) -> None:
    why = "no price file of our branch among 41 on the page"
    run(cfg(published), T0 + DAY, reader(GOODS, {C: why}))
    assert (
        "Supermarket C is not in this comparison: "
        "it had no price file of the branch that we follow on 29 Dec 2026."
    ) in words(page(published))


def test_a_day_without_a_run_is_counted(published: Path) -> None:
    assert "first published on 28 Dec 2026" in words(page(published))
    run(cfg(published), T0 + 2 * DAY, reader(GOODS))
    text = words(page(published))
    assert "published on 2 of 3 days since 28 Dec 2026" in text
    assert "next run planned for 31 Dec 2026, 07:43 UTC" in text
    assert "every day since" not in text


def test_a_second_run_of_a_day_shows_its_own_moves_only(published: Path) -> None:
    run(cfg(published), T0 + DAY, reader({**GOODS, 2: {**GOODS[2], B: (GOODS[2][B][0], "8,00")}}))
    run(cfg(published), T0 + DAY + timedelta(hours=3), reader({**GOODS, 2: GOODS[2]}))
    text = words(page(published))
    assert "Price moves 1 1 up, 0 down since 29 Dec 2026, 08:00 UTC" in text
    assert "€8.00 to €10.00 up 25.0%" in text
    assert "€10.00 to €8.00" not in text


# -- a long list is folded, and nothing of it is lost -------------------------------------
@pytest.fixture
def dyed(tmp_path: Path) -> Path:
    run(cfg(tmp_path), T0, reader({**GOODS, **dyes(14, "5,00")}))
    run(cfg(tmp_path), T0 + DAY, reader({**GOODS, **dyes(14, "7,00")}))
    return tmp_path


def test_fourteen_hair_dyes_are_one_line_and_all_in_the_text(dyed: Path) -> None:
    html = page(dyed)
    moved = html[html.index('id="h-changes"') : html.index('id="h-match"')]
    text = words(moved)
    assert "Hair dye at Drugstore A 14 products up 40.0%" in text
    assert "€5.00 to €7.00 up 40.0% shade 1; shade 2; shade 3;" in text
    assert all(re.search(rf"\bshade {i}\b", text) for i in range(1, 15))
    assert text.count("Hair dye") == 2  # its moves, and its new cheapest chain
    assert "Drugstore A was cheapest, now Drugstore B 14 products" in text


def test_every_fold_is_a_checkbox_with_its_label_and_needs_no_script(dyed: Path) -> None:
    html = page(dyed)
    boxes = re.findall(
        r'<input class="sr-only[^"]*" type="(?:checkbox|radio)"[^>]* id="([^"]+)"', html
    )
    labels = re.findall(r'<label[^>]* for="([^"]+)"', html)
    assert len(boxes) >= 6
    assert set(boxes) <= set(labels)
    ids = re.findall(r'\bid="([^"]+)"', html)
    assert len(ids) == len(set(ids))
    main = html[html.index("<main") : html.index("</main>")]
    # Only the search needs the script; it is hidden until the script is there.
    assert re.findall(r"<(\w+)[^>]* hidden[ >]", main) == ["div", "div"]
    assert '<select id="you"' not in html
    assert "<details" not in html


def test_the_four_stores_are_picked_without_a_script(published: Path) -> None:
    html = page(published)
    css = (published / "site" / "assets" / "style.css").read_text(encoding="utf-8")
    stores = re.findall(r'type="radio" name="you" id="(you-\d)"', html)
    assert len(stores) == 4
    for i, store in enumerate(stores, 1):
        assert f"#{store}:checked" in css
        assert f'class="demo s{i}"' in html
    assert "If Drugstore A were your store" in words(html)


def test_a_row_names_every_column_on_a_phone(dyed: Path) -> None:
    """On a phone the head of a table is gone and a row is a card: each cell says what it is."""
    html = page(dyed)
    tables = re.findall(r'<table class="stack.*?</table>', html, re.S)
    assert len(tables) == len(re.findall(r"<table", html)) == 2
    for table in tables:
        heads = len(re.findall(r"<th\b", table))
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", table.split("</thead>")[1], re.S):
            cells = re.findall(r"<td([^>]*)>", row)
            assert len(cells) == heads
            assert 'class="title"' in cells[0]
            assert all(re.search(r'data-label="[^"]+"', c) for c in cells[1:])


def test_one_line_per_kind_with_the_widest_gap_first(dyed: Path) -> None:
    html = page(dyed)
    table = html[html.index('id="cmp"') : html.index("</table>")]
    text = words(table)
    assert text.count("Hair dye") == 1
    assert "14 products" in text
    assert [k for k in ("Shampoo", "Dish soap", "Hair dye", "Lipstick") if k in text]
    assert text.index("Shampoo, 950 ml") < text.index("Hair dye, shade 1")


# -- the bare text, the head and the links ------------------------------------------------
def test_the_head_tells_a_search_engine_what_the_page_is(published: Path) -> None:
    html = page(published)

    def of(pattern: str) -> str:
        found = re.search(pattern, html)
        assert found is not None, pattern
        return found.group(1)

    title = of(r"<title>([^<]*)</title>")
    about = of(r'<meta name="description" content="([^"]*)"')
    assert title == "Cross-store price comparison: who is cheapest? | SteadyData"
    assert len(title) <= 60
    assert 70 <= len(about) <= 160
    assert "four store chains in Croatia" in about
    assert "each sold by at least two of them" in about
    assert "28 Dec 2026" in about
    assert of(r'<link rel="canonical" href="([^"]*)"') == "https://compare.steadydata.co/"
    assert of(r'<meta property="og:image:alt" content="([^"]*)"')
    assert len(re.findall(r"<h1\b", html)) == 1
    levels = [int(n) for n in re.findall(r"<h([1-6])\b", html)]
    assert all(b <= a + 1 for a, b in pairwise(levels))


def test_robots_and_the_sitemap_name_the_page(published: Path) -> None:
    page(published)
    site = published / "site"
    assert "Sitemap: https://compare.steadydata.co/sitemap.xml" in (site / "robots.txt").read_text()
    sitemap = (site / "sitemap.xml").read_text()
    assert "<loc>https://compare.steadydata.co/</loc>" in sitemap
    assert "<lastmod>2026-12-28</lastmod>" in sitemap


def test_every_link_leads_somewhere(published: Path) -> None:
    html = page(published)
    root = Path(__file__).resolve().parents[1]
    blob = "https://github.com/siddharthkumarx/cross-store-price-comparison/"
    for link in re.findall(r'(?:href|src)="([^"]+)"', html):
        if link.startswith("#"):
            assert f'id="{link[1:]}"' in html, link
        elif link.startswith(blob) and "/main/" in link:
            assert (root / link.split("/main/", 1)[1]).exists(), link
        elif not re.match(r"https://|mailto:", link):
            assert (published / "site" / link).exists(), link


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
    assert body["dateModified"] == "2026-12-28T08:00:00Z"
    assert body["temporalCoverage"] == "2026-12-28"
    assert body["spatialCoverage"] == {"@type": "Country", "name": "Croatia"}
    assert 50 <= len(body["description"]) <= 5000
    assert "3 beauty, personal care and household products" in body["description"]
    # Not every chain sells every product, and no description may sound as if.
    assert "each sold by at least two of them" in body["description"]
    assert [d["contentUrl"] for d in body["distribution"]] == [
        "https://compare.steadydata.co/data/comparison.csv",
        "https://compare.steadydata.co/data/feed.json",
    ]


def test_structured_data_of_a_day_without_one_chain(published: Path) -> None:
    run(cfg(published), T0 + DAY, reader(GOODS, {C: "http 403"}))
    html = page(published)
    head = html[: html.index("</head>")]
    assert "three store chains" in head
    assert "four" not in head.lower()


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


# -- the layout -----------------------------------------------------------------------------
STYLE = ROOT / "src" / "crossprice" / "site_assets" / "style.css"


def rules(css: str, media: str) -> str:
    """The rules inside every ``@media`` block that opens with ``media``."""
    out = []
    for m in re.finditer(re.escape(media) + r"\s*\{", css):
        depth, end = 1, m.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(css[end], 0)
            end += 1
        out.append(css[m.end() : end - 1])
    return "\n".join(out)


def test_paper_shows_every_row_in_its_own_layout() -> None:
    """Rows are hidden on a screen only. "display: revert" on paper broke the chart's grid."""
    css = STYLE.read_text(encoding="utf-8")
    screen = rules(css, "@media screen")
    for hides in (".foldbox:not(", ".fold:not(:checked)", ".yours:has("):
        assert css.count(hides) == screen.count(hides) > 0, hides
    paper = rules(css, "@media print")
    assert "revert" not in css
    assert "print-color-adjust: exact" in paper  # the bars and their legend are colours


def test_the_button_on_top_fits_the_smallest_phones() -> None:
    narrow = rules(STYLE.read_text(encoding="utf-8"), "@media (max-width: 350px)")
    assert re.search(r"\.topbar \.cta \{[^}]*white-space: normal", narrow)


@pytest.mark.skipif(not shutil.which("node"), reason="needs a JavaScript runtime")
def test_a_cleared_search_brings_the_first_list_back() -> None:
    script = ROOT / "tests" / "clear_search.js"
    app = STYLE.with_name("app.js")
    done = subprocess.run(
        [str(shutil.which("node")), str(script), str(app)],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    got = json.loads(done.stdout)
    assert got["found"]["count"] == "1 product"
    assert not got["found"]["bar"]
    assert got["after"] == got["before"]


def test_a_long_list_says_how_much_of_it_is_shown(tmp_path: Path) -> None:
    run(cfg(tmp_path), T0, reader({**GOODS, **dyes(3, "7,00")}))
    text = words(page(tmp_path))
    assert "You ask over 5% more than the middle of the others for" in text
    assert "You ask over 5% less than the middle of the others for" in text
    assert "cost more than 5% below" not in text
    assert re.search(r"The widest differences, \d+ lines?:", text)
    assert "run log" not in text
