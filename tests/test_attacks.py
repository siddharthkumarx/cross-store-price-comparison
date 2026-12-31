"""Rows made up to fool the matcher, from the raw price file to the published page."""

from __future__ import annotations

import html
import re
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from crossprice.chains import Chain
from crossprice.compare import Comparison
from crossprice.compare import build as build_comparison
from crossprice.pricelists import ZAGREB, PriceFile, parse
from crossprice.reading import ChainRead
from crossprice.run import EXIT_OK, run
from crossprice.site import build
from tests.lists import CHAINS, GOODS, PUBLIC, T0, A, B, C, D, gtin, reader
from tests.test_run import cfg

HEAD = "naziv proizvoda;šifra;marka;neto količina;jedinica mjere;MPC;poseban oblik prodaje;barkod"
DAY = timedelta(days=1)


def chain_read(chain: str, rows: Sequence[str], head: str = HEAD) -> ChainRead:
    body = "\n".join([head, *rows]).encode()
    offers, stats, _ = parse(body)
    stamp = T0.astimezone(ZAGREB) - timedelta(hours=2)
    file = PriceFile(f"{chain}_{stamp:%Y%m%d_%H%M}.csv", stamp, f"https://x.example/{chain}.csv")
    return ChainRead(chain, file, offers, stats, len(body))


def compare(reads: Sequence[ChainRead]) -> Comparison:
    return build_comparison({r.chain: r.rows for r in reads}, [A, B, C, D])


def row(name: str, price: str, sale: str = "NE", net: str = "", unit: str = "kom") -> str:
    return f"{name};1;Marka;{net};{unit};{price};{sale};{gtin(1)}"


def words(root: Path) -> str:
    return html.unescape((root / "site" / "index.html").read_text(encoding="utf-8"))


def two(a: str, b: str) -> Comparison:
    return compare([chain_read(A, [a]), chain_read(B, [b])])


SHAMPOO = "MARKA ŠAMPON KOPRIVA 400ML"


@pytest.mark.parametrize(
    ("a", "b"),
    [
        # a barcode used again for another thing
        (row(SHAMPOO, "3,00"), row("MARKA RUŽ ZA USNE 12", "3,00")),
        (row(SHAMPOO, "3,00"), row("MARKA REGENERATOR KOPRIVA 400ML", "3,10")),
        (row(SHAMPOO, "3,00"), row("MARKA ŠAMPON KOPRIVA 250ML", "2,00")),
        (row("MARKA BOJA ZA KOSU 5", "5,00"), row("MARKA BOJA ZA KOSU 7", "5,00")),
        # more than one piece against one
        (row("MARKA SAPUN 4X90G", "4,00"), row("MARKA SAPUN 90G", "1,00")),
        (row("MARKA TOALETNI PAPIR 8/1", "3,00"), row("MARKA TOALETNI PAPIR 16/1", "6,00")),
        (row("MARKA PELENE 44/1", "12,00"), row("MARKA PELENE 88/1", "22,00")),
        (row(SHAMPOO, "3,00"), row("MARKA ŠAMPON KOPRIVA 2X400ML", "5,80")),
        (row(SHAMPOO, "3,00"), row("MARKA ŠAMPON 400ML+REGENERATOR 200ML", "5,80")),
        # one price ten times the other: a case and a piece, or a price for a kilo
        (row(SHAMPOO, "0,30"), row(SHAMPOO, "3,00")),
        # a price that is none
        (row(SHAMPOO, "0"), row(SHAMPOO, "3,00")),
        (row(SHAMPOO, "0,00"), row(SHAMPOO, "3,00")),
        (row(SHAMPOO, "0,01"), row(SHAMPOO, "3,00")),
        (row(SHAMPOO, "-3,00"), row(SHAMPOO, "3,00")),
        (row(SHAMPOO, ""), row(SHAMPOO, "3,00")),
        (row(SHAMPOO, "na upit"), row(SHAMPOO, "3,00")),
    ],
)
def test_two_things_never_stand_in_one_line(a: str, b: str) -> None:
    assert two(a, b).products == []


def test_the_same_thing_in_other_words_still_stands_in_one_line() -> None:
    got = two(row(SHAMPOO, "3,00"), row("ŠAMP MARKA KOPR 400 ml *INT", "3,30"))
    assert [(p.title, p.gap_pct) for p in got.products] == [("Shampoo, 400 ml", 10.0)]


def test_a_price_for_a_kilo_never_meets_a_price_for_a_piece() -> None:
    loose = row("MARKA DETERDŽENT ZA RUBLJE RINFUZA", "2,20", unit="kg", net="1")
    piece = row("MARKA DETERDŽENT ZA RUBLJE 3KG", "6,60")
    assert two(loose, piece).products == []
    # The unit price beside the price is never taken for the price.
    head = HEAD.replace("MPC", "cijena za jedinicu mjere;MPC")
    line = row("MARKA DETERDŽENT ZA RUBLJE 3KG", "2,20;6,60", unit="kg", net="3")
    got = compare([chain_read(A, [line], head), chain_read(B, [piece])])
    assert [p.gap_pct for p in got.products] == [0.0]


@pytest.mark.parametrize(
    "column", ["cijena uz karticu vjernosti", "cijena s kuponom", "app cijena"]
)
def test_a_members_price_is_never_shown(column: str) -> None:
    head = HEAD.replace("MPC", f"{column};MPC")
    got = compare(
        [chain_read(A, [row(SHAMPOO, "1,99;3,00")], head), chain_read(B, [row(SHAMPOO, "3,00")])]
    )
    assert [p.low for p in got.products] == [300]
    assert not any(o.on_sale for o in got.products[0].offers)


def test_a_barcode_that_stands_twice_in_one_file() -> None:
    """Two prices for one barcode: nobody can say which one is right."""
    twice = chain_read(A, [row(SHAMPOO, "3,00"), row(SHAMPOO, "5,00")])
    got = compare([twice, chain_read(B, [row(SHAMPOO, "3,00")])])
    assert got.products == []


def test_a_changed_name_is_no_price_move(tmp_path: Path) -> None:
    run(cfg(tmp_path), T0, reader(GOODS))
    other = {A: ("MARKA MASKARA CRNA", "9,00"), B: ("MARKA MASKARA CRNA", "9,50")}
    assert run(cfg(tmp_path), T0 + DAY, reader({**GOODS, 2: other})) == EXIT_OK
    build(tmp_path / "data", CHAINS, PUBLIC, tmp_path / "site")
    page = words(tmp_path)
    assert "Mascara" in page
    assert '<div class="label">Price moves</div><div class="value">0</div>' in page


def test_the_file_of_yesterday_served_again(tmp_path: Path) -> None:
    """Every chain serves the files it served the day before: the page says so."""
    first = reader(GOODS)

    def again(chains: Sequence[Chain], _: datetime) -> list[ChainRead]:
        return first(chains, T0)

    run(cfg(tmp_path), T0, first)
    run(cfg(tmp_path), T0 + DAY, again)
    build(tmp_path / "data", CHAINS, PUBLIC, tmp_path / "site")
    page = words(tmp_path)
    top, below = page.split('id="h-changes"')
    names = ("Drugstore A", "Drugstore B", "Supermarket C", "Hypermarket D")
    old = re.search(r"Not every price file was of that day: ([^.]+)\.", top)
    assert old
    assert all(f"{name}'s of 28 Dec 2026" in old[1] for name in names)
    listed = ", ".join(names[:3]) + " and " + names[3]
    assert f"{listed} had published no new price files since then" in below


def test_one_chain_serves_the_file_of_yesterday(tmp_path: Path) -> None:
    first = reader(GOODS)

    def mixed(chains: Sequence[Chain], now: datetime) -> list[ChainRead]:
        old = {r.chain: r for r in first(chains, T0)}
        return [old[r.chain] if r.chain == D else r for r in reader(GOODS)(chains, now)]

    run(cfg(tmp_path), T0, first)
    run(cfg(tmp_path), T0 + DAY, mixed)
    build(tmp_path / "data", CHAINS, PUBLIC, tmp_path / "site")
    page = words(tmp_path)
    assert "Not every price file was of that day: Hypermarket D's of 28 Dec 2026." in page
    assert "Hypermarket D had published no new price file since then, so no move can show." in page


def test_a_file_that_is_days_old_leaves_its_chain_out(tmp_path: Path) -> None:
    first = reader(GOODS)

    def stuck(chains: Sequence[Chain], now: datetime) -> list[ChainRead]:
        old = {r.chain: r for r in first(chains, T0)}
        return [old[r.chain] if r.chain == D else r for r in reader(GOODS)(chains, now)]

    run(cfg(tmp_path), T0, first)
    run(cfg(tmp_path), T0 + 4 * DAY, stuck)
    build(tmp_path / "data", CHAINS, PUBLIC, tmp_path / "site")
    page = words(tmp_path)
    assert "Hypermarket D is not in this comparison: its newest price file was" in page
