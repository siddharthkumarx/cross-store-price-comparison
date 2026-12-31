"""The comparison of a day, its changes and the price index (crossprice.compare)."""

from __future__ import annotations

import copy
from dataclasses import replace
from pathlib import Path

import pytest

from crossprice import compare
from crossprice.chains import load_chains
from crossprice.compare import Comparison, Product
from tests.lists import CHAINS, GOODS, A, B, C, D, Goods, gtin, read

ORDER = [A, B, C, D]


def build(goods: Goods = GOODS) -> Comparison:
    return compare.build({c: read(c, goods).rows for c in ORDER}, ORDER)


def by_number(items: list[Product]) -> dict[str, Product]:
    return {p.gtin14: p for p in items}


def test_what_is_compared_and_what_is_set_aside() -> None:
    result = build()
    assert [p.title for p in result.products] == [
        "Shampoo, 950 ml",
        "Dish soap, 450 ml",
        "Lipstick, shade 30",
    ]
    assert {h.reason for h in result.held} == {"shade", "price"}
    assert (result.shared, result.out_of_scope, result.kind_unknown) == (7, 1, 1)


def test_the_gap_and_the_cheapest_chain() -> None:
    shampoo = by_number(build().products)["0" + gtin(1)]
    assert (shampoo.low, shampoo.high, shampoo.gap_pct) == (199, 550, 176.4)
    assert shampoo.lowest == (D,)
    assert [o.on_sale for o in shampoo.offers] == [False, False, False, True]
    lipstick = by_number(build().products)["0" + gtin(2)]
    assert (lipstick.gap_pct, lipstick.lowest) == (0.0, (A, B))


def test_a_barcode_at_two_prices_in_one_file_is_set_aside() -> None:
    catalogs = {c: list(read(c, GOODS).rows) for c in ORDER}
    row = next(r for r in catalogs[A] if r.name.startswith("MARKA RUŽ"))
    catalogs[A].append(row)
    assert len(compare.build(catalogs, ORDER).products) == 3  # the same price twice is fine
    catalogs[A].append(type(row)(row.name, row.brand, 1200, row.gtin14, False))
    held = compare.build(catalogs, ORDER).held
    assert [h.reason for h in held if h.gtin14 == row.gtin14] == ["twice"]


def test_a_gift_at_two_cents_is_no_price() -> None:
    goods = copy.deepcopy(GOODS)
    goods[2][B] = ("MARKA LIPSTICK RUŽ 30", "0,02")
    assert "0" + gtin(2) not in by_number(build(goods).products)


def test_one_file_with_a_barcode_under_two_names() -> None:
    """A barcode that one chain uses for two things, at one price: both names are read."""
    catalogs = {c: list(read(c, GOODS).rows) for c in ORDER}
    row = next(r for r in catalogs[A] if r.name.startswith("MARKA RUŽ"))
    catalogs[A].append(
        type(row)("MARKA RUŽ ZA USNE 045", row.brand, row.price_cents, row.gtin14, False)
    )
    result = compare.build(catalogs, ORDER)
    assert [h.reason for h in result.held if h.gtin14 == row.gtin14] == ["shade"]


def test_the_size_in_a_files_own_column_is_read() -> None:
    catalogs = {c: list(read(c, GOODS).rows) for c in ORDER}
    for chain, net in ((A, "950 ml"), (B, "475 ml")):
        name = "MARKA ŠAMPON KOPRIVA"
        old = next(r for r in catalogs[chain] if r.gtin14 == "0" + gtin(1))
        catalogs[chain].remove(old)
        catalogs[chain].append(
            type(old)(name, old.brand, old.price_cents, old.gtin14, False, "", net)
        )
    result = compare.build(catalogs, ORDER)
    assert [h.reason for h in result.held if h.gtin14 == "0" + gtin(1)] == ["size"]


@pytest.mark.parametrize("price", ["0,00", "0,01", "0,04"])
def test_a_price_of_nothing_is_no_price(price: str) -> None:
    goods = copy.deepcopy(GOODS)
    goods[1][D] = (goods[1][D][0], price)
    goods[2][A] = (goods[2][A][0], price)
    found = by_number(build(goods).products)
    assert {o.chain for o in found["0" + gtin(1)].offers} == {A, B, C}
    assert "0" + gtin(2) not in found


def test_a_price_a_kilo_is_never_compared() -> None:
    catalogs = {c: list(read(c, GOODS).rows) for c in ORDER}
    shampoo = "0" + gtin(1)
    catalogs[D] = [replace(r, by_weight=r.gtin14 == shampoo) for r in catalogs[D]]
    found = by_number(compare.build(catalogs, ORDER).products)
    assert {o.chain for o in found[shampoo].offers} == {A, B, C}


def test_a_multipack_and_a_single_piece_are_not_compared() -> None:
    goods: Goods = {
        1: {A: ("MARKA SAPUN 100G", "1,00"), D: ("Marka sapun 4x100g", "2,90")},
        2: {A: ("MARKA MARAMICE VLAŽNE 80 KOM", "2,00"), D: ("Marka vlažne maram. 3x80", "5,00")},
        3: {A: ("MARKA BRITVICE 6KOM", "4,00"), D: ("Marka britvice 6+2 kom", "4,50")},
        4: {
            A: ("MARKA DET. PRAŠAK ZA RUBLJE 1KG", "3,00"),
            D: ("Marka det.za rublje 500 g", "3,20"),
        },
        5: {A: ("MARKA SAPUN", "1,00"), D: ("Marka sapun", "3,10")},  # a price a kilo
    }
    result = build(goods)
    assert result.products == []
    assert [h.reason for h in sorted(result.held, key=lambda h: h.gtin14)] == [
        "size", "pack", "pack", "size", "price",
    ]  # fmt: skip


def test_the_file_reads_back_the_same(tmp_path: Path) -> None:
    chains = load_chains(CHAINS)
    items = build().products
    path = tmp_path / "latest" / "comparison.csv"
    compare.write_comparison(path, items, chains)
    assert compare.read_comparison(path, chains) == items
    header = path.read_text(encoding="utf-8").splitlines()[0]
    assert "url" not in header
    assert "stock" not in header


def test_price_moves_and_a_new_cheapest_chain() -> None:
    goods = copy.deepcopy(GOODS)
    goods[1][D] = ("Marka Šam.za kosu Kopriva 950ml", "5,99")
    goods[1][B] = (goods[1][B][0], "4,50")
    del goods[3][D]  # a chain that lists it no longer is no price move
    rows = compare.changes(build().products, build(goods).products)
    assert [(r["event"], r["chain"], r["before"], r["now"], r["change_pct"]) for r in rows] == [
        ("price_down", B, "4.70", "4.50", "-4.3"),
        ("price_up", D, "1.99", "5.99", "201.0"),
        ("new_lowest", B, D, B, ""),
    ]
    assert [r["event"] for r in compare.biggest(rows, 2)] == ["price_up", "price_down"]
    assert compare.changes(build().products, build().products) == []


def test_a_barcode_that_is_another_product_today_is_no_price_move() -> None:
    goods = copy.deepcopy(GOODS)
    for chain, (name, price) in goods[1].items():
        goods[1][chain] = (name.replace("950", "400"), "5,90" if chain == A else price)
    rows = compare.changes(build().products, build(goods).products)
    assert [r for r in rows if r["gtin"] == "0" + gtin(1)] == []


def test_the_price_index_of_a_chain() -> None:
    view = compare.index_view(build().products, A)
    assert view is not None
    # 5.50 to a middle of 4.70, 2.00 to 1.65, 10.00 to 10.00
    assert (view.shared, view.index, view.dearest) == (3, 117.0, 2)
    assert [a.title for a in view.above] == ["Dish soap, 450 ml", "Shampoo, 950 ml"]
    assert view.below == ()
    assert compare.index_view([], A) is None


def test_rows_that_are_alike_are_one_line() -> None:
    rows = [compare.Against("Foundation", f"Foundation, shade {n}", 200, 400, False) for n in "123"]
    rows.append(compare.Against("Mascara", "Mascara", 200, 400, False))
    assert [(a.title, more) for a, more in compare.alike(rows, 5)] == [
        ("Foundation, shade 1", 2),
        ("Mascara", 0),
    ]


def test_the_summary_counts_what_it_says() -> None:
    s = compare.summary(build(), load_chains(CHAINS))
    assert s["products_matched"] == 3
    assert s["by_chain"] == {A: 3, B: 2, C: 2, D: 2}
    assert s["by_chains"] == {"2": 1, "3": 1, "4": 1}
    assert s["gap_worth_a_look"] == 2
    assert s["lowest_is_a_sale"] == 2
    assert s["same_price"] == 1
    assert s["median_spread_pct"] == pytest.approx(33.3)
    assert s["held"] == {"shade": 1, "price": 1}
    assert s["held_total"] == 2


def test_counts_are_made_from_cents_not_from_rounded_gaps() -> None:
    """A gap of 0.04% shows as 0.0% and one of 9.96% as 10.0%: neither may be counted as
    what it is not (INC-012)."""

    def product(n: int, *offers: tuple[int, bool]) -> Product:
        chains = (
            compare.Offer(c, "x", e, sale) for c, (e, sale) in zip(ORDER, offers, strict=False)
        )
        return Product(str(n), "Household", "Dish soap", "Dish soap", tuple(chains))

    items = [
        product(1, (3000, True), (3001, False)),  # 0.03% apart, cheapest through a sale
        product(2, (500, False), (500, False)),
        product(3, (1004, False), (1104, False)),  # 9.96%
        product(4, (1000, False), (1100, False)),  # exactly 10%
    ]
    s = compare.summary(Comparison(products=items), load_chains(CHAINS))
    assert (s["same_price"], s["lowest_is_a_sale"], s["gap_worth_a_look"]) == (1, 1, 1)


def test_the_price_index_counts_from_cents_and_leaves_own_sales_out() -> None:
    def product(n: int, mine: int, other: int, sale: bool = False) -> Product:
        offers = (compare.Offer(A, "x", mine, sale), compare.Offer(B, "x", other, False))
        return Product(str(n), "Household", "Dish soap", f"Dish soap {n}", offers)

    items = [product(1, 10504, 10000), product(2, 9000, 10000), product(3, 9000, 10000, sale=True)]
    view = compare.index_view(items, A)
    assert view is not None
    assert [a.title for a in view.above] == ["Dish soap 1"]  # 5.04% shows as 5.0%
    assert [a.title for a in view.below] == ["Dish soap 2"]  # the third is a sale of its own


def test_moves_are_told_by_kind_and_chain() -> None:
    def moved(product: str, chain: str, before: str, now: str) -> dict[str, str]:
        change = (float(now) - float(before)) / float(before) * 100
        event = "price_up" if change > 0 else "price_down"
        return {"gtin": product, "product": product, "event": event, "chain": chain,
                "before": before, "now": now, "change_pct": f"{change:.1f}"}  # fmt: skip

    rows = [moved(f"Hair dye, shade {n}", A, "5.00", "6.00") for n in range(14)]
    rows += [moved("Hair dye, shade 3", D, "5.00", "4.00"), moved("Soap", A, "1.00", "2.00")]
    groups = compare.moves(rows)
    assert [(g.kind, g.chain, g.up, len(g.rows)) for g in groups] == [
        ("Hair dye", A, True, 14),
        ("Hair dye", D, False, 1),
        ("Soap", A, True, 1),
    ]
    assert (groups[0].least, groups[0].most) == ("20.0", "20.0")
    assert sum(len(g.rows) for g in groups) == len(rows)
