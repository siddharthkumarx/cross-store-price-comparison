"""Reading a shop's published price list (crossprice.pricelists)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from crossprice.pricelists import (
    PriceListRow,
    columns,
    decode,
    files_on_page,
    overlap_report,
    parse,
    pick,
    price_cents,
    shared,
)

LAW = (
    "naziv;šifra;marka;neto količina;jedinica mjere;maloprodajna cijena;"
    "poseban oblik prodaje;cijena za jedinicu mjere;barkod;EAN barkod robe;bazna cijena\n"
    "Krema za lice 50 ml;11;Nivea;50;ml;5,95;;119,00;4005900000019;X(85;5,95\n"
    "Ruž 08;12;essence;1;kom;1,55;Rasprodaja;1,55;4059729585011;Y(0F;3,10\n"
    "Bez cijene;13;essence;1;kom;;;;4059729585011;;\n"
)
OTHER = (
    "Filijala;Šifra;Naziv;Marka;Jedinica mjere, ako je primjenjiva;Cijena za jedinicu mjere,"
    " ako je primjenjiva;Maloprodajne cijena;Posebi oblik prodaje u tijeku;Naziv posebnog"
    " oblika prodaje;Sidrena cijena;Datum sidrena cijena;Barkod artikla;Dostupno/Nedostupno\n"
    "7503;1;KREMA NIVEA;NIVEA;ML;119,8;5,99;NE;;5,99;02.05.2025;4005900000019;Dostupno\n"
)


@pytest.mark.parametrize(
    ("raw", "cents"),
    [
        ("1,85", 185),
        ("1.85", 185),
        ("0.8", 80),
        ("1.234,50", 123450),
        ("1,234.50", 123450),
        ("12", 1200),
        ("5,95 €", 595),
        ("", None),
        ("0,00", None),
        ("NE", None),
        ("-1,00", None),
        ("1,2,3", None),
    ],
)
def test_a_price_is_read_in_every_way_shops_write_it(raw: str, cents: int | None) -> None:
    assert price_cents(raw) == cents


def test_the_columns_of_the_law_and_of_an_older_export() -> None:
    law = columns(LAW.split("\n")[0].split(";"))
    assert (law["name"], law["brand"], law["price"], law["barcode"], law["ean"]) == (0, 2, 5, 8, 9)
    assert law["unit_price"] == 7
    assert law["base_price"] == 10
    other = columns(OTHER.split("\n")[0].split(";"))
    assert (other["name"], other["price"], other["barcode"]) == (2, 6, 11)
    assert other["unit_price"] == 5


def test_rows_without_a_price_are_left_out_and_counted() -> None:
    rows, stats, _ = parse(LAW.encode())
    assert [r.price_cents for r in rows] == [595, 155]
    assert [r.on_sale for r in rows] == [False, True]
    assert (stats.lines, stats.rows, stats.no_price) == (3, 2, 1)


def test_a_windows_file_reads_the_same() -> None:
    assert parse(LAW.encode("cp1250"))[0] == parse(LAW.encode())[0]
    assert parse(LAW.encode("iso8859_2"))[0] == parse(LAW.encode())[0]


def test_three_encodings_read_the_same() -> None:
    text = "ORBIT DRAŽEJA ŠAMPON ČĆĐ žšđ"
    for encoding in ("utf-8", "utf-8-sig", "cp1250", "iso8859_2"):
        assert decode(text.encode(encoding)) == text, encoding


def test_the_sale_price_wins_where_a_shop_writes_both() -> None:
    text = (
        "NAZIV PROIZVODA,ŠIFRA PROIZVODA,MARKA PROIZVODA,MALOPRODAJNA CIJENA,"
        "MPC ZA VRIJEME POSEBNOG OBLIKA PRODAJE,BARKOD\n"
        'Krema,1,Nivea,"5,95","4,49",4005900000019\nRuž,2,essence,"3,10",,4059729585011\n'
    )
    rows, _, _ = parse(text.encode())
    assert [(r.price_cents, r.on_sale) for r in rows] == [(449, True), (310, False)]


PAGE = (
    '<a href="/f/1_Split_roba_4_20261227_0602.csv">a</a>'
    '<a href="/f/1_Zagreb_roba_3_20261226_0603.csv">b</a>'
    "<a href='/f/1_Zagreb_roba_4_20261227_0603.csv?x=1&amp;y=2'>c</a>"
    '<a href="/f/1_Zagreb_roba_5_20261228_0603.csv">d</a>'
    '<a href="/f/terms.pdf">e</a><a href="/f/undated.csv">f</a>'
    '<a href="/f/1_Zagreb_roba_6_20269999_0603.csv">g</a>'
)
NOON = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)


def test_the_newest_file_of_our_branch_and_never_tomorrows() -> None:
    files = files_on_page(PAGE, "https://shop.example/lists")
    assert len(files) == 4  # dated files only
    found = pick(files, "zagreb", NOON)
    assert found is not None
    assert found.url == "https://shop.example/f/1_Zagreb_roba_4_20261227_0603.csv?x=1&y=2"
    assert found.stamp.isoformat() == "2026-12-27T06:03:00+01:00"  # the shop's own time


def test_another_branch_is_never_read_in_place_of_ours() -> None:
    assert pick(files_on_page(PAGE, "https://shop.example/"), "Osijek", NOON) is None
    assert files_on_page("<p>nothing</p>", "https://shop.example/") == []


def test_a_list_named_in_json_and_a_long_quoted_block() -> None:
    name = "1_Zagreb_5630_cjenik robe_1_20261227_0730.csv"
    page = f'[{{"label":"{name}","path":"\\/mpc\\/{name}","title":"x"}}]'
    found = pick(files_on_page(page, "https://shop.example/a.json"), "zagreb", NOON)
    assert found is not None
    assert found.url.startswith("https://shop.example/mpc/1_Zagreb")
    # A page can quote a block that holds every link: it is no address.
    block = "'" + "x" * 70_000 + "_20261227_0730.csv'"
    assert files_on_page(block, "https://shop.example/") == []


def test_a_sale_marked_with_a_letter() -> None:
    text = (
        "naziv proizvoda\tmarka proizvoda\tmaloprod.cijena(EUR)\takc.cijena, A=akcija\t"
        "cijena jed.mj.(EUR)\tMPC poseb.oblik prod\tSidrena cijena\tbarkod\n"
        "Gel 250ml\tPalmolive\t       1,39\tA\t5,56\t       1,39\tMPC 2.5.2025=2,69"
        "\t4005900000019\n"
        "Krpa\tVileda\t       9,39\t\t1,174\t\tMPC 2.5.2025=7,99\t3838447000195\n"
    )
    rows, _, _ = parse(text.encode())
    assert [(r.price_cents, r.on_sale) for r in rows] == [(139, True), (939, False)]


def test_a_sale_price_in_a_column_beside_the_mark() -> None:
    """The mark "A" and the price during the sale are two columns: a sale price that is
    lower than the shelf price must not be missed."""
    text = (
        "naziv\tmaloprod.cijena(EUR)\takc.cijena, A=akcija\tMPC poseb.oblik prod\tbarkod\n"
        "Gel 250ml\t2,69\tA\t1,39\t4005900000019\nKrpa\t9,39\t\t\t3838447000195\n"
    )
    rows, _, _ = parse(text.encode())
    assert [(r.price_cents, r.on_sale) for r in rows] == [(139, True), (939, False)]


@pytest.mark.parametrize(
    "header",
    [
        "Maloprodajna cijena za članove kluba",
        "Maloprodajna cijena uz karticu vjernosti",
        "Cijena u mobilnoj aplikaciji",
        "MPC s kuponom",
        "MPC app",
        "MPC online",
        "MPC web shop",
        "MPC bez PDV",
        "MPC (kn)",
        "Cijena s Club Card",
        "Cijena za kg",
        "Maloprodajna cijena po kg",
        "Cijena za jedinicu mjere",
    ],
)
def test_a_price_that_not_everybody_pays_for_one_piece_is_never_the_price(header: str) -> None:
    text = f"naziv;{header};Maloprodajna cijena;barkod\nGel 250ml;1,10;2,69;4005900000019\n"
    rows, _, _ = parse(text.encode())
    assert [(r.price_cents, r.on_sale) for r in rows] == [(269, False)]
    alone = f"naziv;{header};barkod\nGel 250ml;1,10;4005900000019\n"
    assert parse(alone.encode())[0] == []  # no price of one piece for everybody: no row


def test_a_sale_for_members_only_is_no_sale_price() -> None:
    text = (
        "naziv;maloprodajna cijena;MPC za vrijeme posebnog oblika prodaje;"
        "naziv posebnog oblika prodaje;barkod\n"
        "Gel 250ml;2,69;1,99;Klub cijena uz karticu;4005900000019\n"
        "Krpa;9,39;;Samo uz karticu;3838447000195\n"
        "Krema;5,95;4,49;Rasprodaja;4059729585011\n"
    )
    rows, stats, _ = parse(text.encode())
    # The shelf price where the file gives it; where one price stands alone, nobody can
    # tell whose it is, and the row is left out.
    assert [(r.price_cents, r.on_sale) for r in rows] == [(269, False), (449, True)]
    assert stats.no_price == 1


@pytest.mark.parametrize(
    "named",
    [
        "SuperCard",
        "Plus Card",
        "Samo u app",
        "samo online",
        "Newsletter popust",
        "Za umirovljenike",
    ],
)
def test_a_sale_that_is_not_for_everybody_is_never_the_price(named: str) -> None:
    head = "naziv;maloprodajna cijena;MPC za vrijeme posebnog oblika prodaje;"
    text = (
        f"{head}naziv posebnog oblika prodaje;barkod\nGel 250ml;2,69;1,99;{named};4005900000019\n"
    )
    rows, _, _ = parse(text.encode())
    assert [(r.price_cents, r.on_sale) for r in rows] == [(269, False)]


@pytest.mark.parametrize(
    "said", ["nema", "Nema posebnog oblika", "bez posebnog oblika prodaje", "nije na akciji", "NE"]
)
def test_the_words_for_no_sale_are_no_sale(said: str) -> None:
    text = (
        f"naziv;maloprodajna cijena;poseban oblik prodaje;barkod\nGel;2,69;{said};4005900000019\n"
    )
    assert [(r.price_cents, r.on_sale) for r in parse(text.encode())[0]] == [(269, False)]


def test_an_article_is_no_member() -> None:
    """ "Članak" is an article and "član" is a member: one letter apart."""
    text = "šifra članka;naziv članka;maloprodajna cijena;barkod\n7;Gel;2,69;4005900000019\n"
    assert [(r.name, r.price_cents) for r in parse(text.encode())[0]] == [("Gel", 269)]


def test_a_sale_price_above_the_shelf_price_is_no_sale() -> None:
    text = (
        "naziv;maloprodajna cijena;MPC za vrijeme posebnog oblika prodaje;barkod\n"
        "Gel 250ml;2,69;3,99;4005900000019\nKrpa;9,39;0,00;3838447000195\n"
    )
    rows, stats, _ = parse(text.encode())
    assert [(r.price_cents, r.on_sale) for r in rows] == [(939, False)]
    assert stats.no_price == 1


@pytest.mark.parametrize(
    ("header", "cells", "net"),
    [
        ("neto količina;jedinica mjere", "50;ML", "50 ml"),
        ("neto količina;jedinica mjere", "50 ml;l", "50 ml"),
        ("neto količina;jedinica mjere", "0,08 l;ko", "0,08 l"),
        ("neto količina;jedinica mjere", "1;ST", ""),
        ("neto količina(KG);jedinica mjere", "0,066;KOM", ""),  # a weight, with the packaging
        ("jedinica mjere", "ML", ""),
    ],
)
def test_the_net_content_column(header: str, cells: str, net: str) -> None:
    text = f"naziv;{header};maloprodajna cijena;barkod\nKrema;{cells};5,95;4005900000019\n"
    assert [r.net for r in parse(text.encode())[0]] == [net]


def test_a_row_sold_by_weight_is_marked() -> None:
    """Where the unit column says "piece" for nearly every row, "kg" is a price a kilo."""
    head = "naziv;jedinica mjere;maloprodajna cijena;barkod\n"
    pieces = "Krema;KOM;5,95;4005900000019\n" * 19
    sold = parse(f"{head}{pieces}Sapun rinfuza;KG;8,95;3838447000195\n".encode())[0]
    assert [r.by_weight for r in sold] == [False] * 19 + [True]
    # Another chain writes the unit of the unit price or of the content there.
    mixed = "Krema;KOM;5,95;4005900000019\n" * 5 + "Gel 1 kg;KG;8,95;3838447000195\n" * 5
    assert not any(r.by_weight for r in parse(f"{head}{mixed}".encode())[0])


def test_a_bare_number_beside_the_unit_of_the_unit_price() -> None:
    """One file writes "50 ml" and "l" (the unit of its price a litre): a cell of it that
    holds a number alone says nothing."""
    text = (
        "naziv;neto količina;jedinica mjere;maloprodajna cijena;barkod\n"
        "Krema;50 ml;l;5,95;4005900000019\nGel;50;l;5,95;3838447000195\n"
    )
    assert [r.net for r in parse(text.encode())[0]] == ["50 ml", ""]


def test_shared_products_and_the_gap_between_them() -> None:
    a = parse(LAW.encode())[0]
    b = parse(OTHER.encode())[0]
    common = shared({"a": a, "b": b})
    assert list(common) == ["04005900000019"]
    report = overlap_report({"a": a, "b": b})
    assert report["barcodes_in_2_or_more"] == 1
    assert report["pairs"] == {"a + b": 1}
    assert report["median_gap"] == pytest.approx(4 / 595, abs=1e-4)
    assert report["same_price"] == 0


def test_a_row_without_a_barcode_is_never_shared() -> None:
    row = PriceListRow("x", "", 100, None, False)
    assert shared({"a": [row], "b": [row]}) == {}
