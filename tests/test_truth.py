"""The truth set: rewritten names, and wrong and missed pairs counted without a person."""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime
from pathlib import Path
from random import Random

import pytest

from crossprice import truth
from crossprice.match import name_check, to_offer
from crossprice.models import OfferRow
from crossprice.rewrite import as_store, changed, resize, restyled, sizes, style_of

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def offer_row(
    store: str,
    number: int,
    brand: str,
    title: str,
    options: tuple[str, ...] = (),
    sku: str = "",
    price_cents: int = 4000,
) -> OfferRow:
    return OfferRow(
        retailer_id=store,
        product_id=number,
        variant_id=number,
        handle="x",
        brand=brand,
        product_type="",
        product_title=title,
        variant_title=" / ".join(options),
        options=options,
        sku=sku,
        price_cents=price_cents,
        availability="in_stock",
        observed_at=NOW,
    )


# Every brand and product here is invented.
CREAM = offer_row("a", 1, "Quillon Bay", "Tidepool Night Cream 1.7 oz", sku="QB-1")


def _made(row: OfferRow, siblings: list[OfferRow] | None = None) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for seed in range(6):
        for r in changed(row, siblings or [], Random(seed)):
            name = " | ".join([r.row.product_title, *r.row.options, r.row.sku])
            out.setdefault(r.what, []).append(name)
    return out


def test_one_fact_changes_and_nothing_else() -> None:
    red = offer_row("a", 2, "Quillon Bay", "Tidepool Lip Stain SPF 30", options=("Red",), sku="L1")
    pink = offer_row(
        "a", 3, "Quillon Bay", "Tidepool Lip Stain SPF 30", options=("Pink",), sku="L2"
    )
    made = _made(red, [red, pink])
    assert "Tidepool Lip Stain SPF 50 | Red | L1" in made["strength"]
    assert "Tidepool Lip Stain SPF 30 | Pink | L2" in made["shade or option"]
    assert all("Red" not in name for name in made["shade or option"])
    assert all(name.endswith("| Red | L1") for name in made["generation"] + made["year"])
    assert {n.split(" | ")[0] for n in made["condition in the part number"]} == {red.product_title}

    machine = offer_row("a", 4, "Quillon Bay", "Harbor 20 Women's Shaver Mk II 2024 3.5mm Left")
    made = _made(machine)
    assert "Harbor 20 Women's Shaver Mk III 2024 3.5mm Left | " in made["generation"]
    assert "Harbor 20 Women's Shaver Mk II 2025 3.5mm Left | " in made["year"]
    assert "Harbor 20 Men's Shaver Mk II 2024 3.5mm Left | " in made["men or women"]
    assert "Harbor 20 Women's Shaver Mk II 2024 3.5mm Right | " in made["left or right"]
    assert any("4.4mm" in name for name in made["plug"])
    # Every changed name is another name.
    assert all(machine.product_title + " | " not in names for names in made.values())


def test_a_size_changes_in_every_unit_or_is_left_out() -> None:
    both = offer_row("a", 5, "Quillon Bay", "Reef Oil", options=("1.7 oz / 50 ml",))
    twice = resize(both, 2.0)
    assert twice
    assert twice.options == ("3.4 oz / 100 ml",)
    listed = offer_row("a", 6, "Quillon Bay", "Reef Oil 30 ml / 50 ml", options=("50 ml",))
    twice = resize(listed, 2.0)  # the option says which size of the title this is
    assert twice
    assert twice.options == ("100 ml",)
    assert "Reef Oil 30 ml" in twice.product_title
    assert "Tidepool Night Cream | QB-1" in _made(CREAM)["size left out"]
    assert [m[0] for m, _, _ in sizes('2-in-1 Stand 12" .5 oz 4 oz')] == ['12"', ".5 oz", "4 oz"]


def test_the_same_product_in_another_hand() -> None:
    made = {r.what: r.row for r in restyled(CREAM, lambda _: True, Random(1))}
    assert made["brand prefix"].product_title == "Quillon Bay Tidepool Night Cream 1.7 oz"
    assert made["capitals"].product_title == "TIDEPOOL NIGHT CREAM 1.7 OZ"
    assert made["units"].product_title == "Tidepool Night Cream 50 ml"
    assert made["two units"].product_title == "Tidepool Night Cream 1.7 oz / 50 ml"
    assert made["place of the size"].options == ("1.7 oz",)
    # An ounce of coffee is a weight.
    beans = offer_row("a", 8, "Quillon Bay", "Harbor Blend Beans 12 oz")
    made = {r.what: r.row for r in restyled(beans, lambda _: True, Random(1))}
    assert made["units"].product_title == "Harbor Blend Beans 340 g"
    # A short name that another product of the store has too is no name for this one.
    long = offer_row("a", 7, "Quillon Bay", "Quillon Bay Tidepool")
    assert "brand prefix" not in {r.what for r in restyled(long, lambda _: False, Random(1))}


def test_a_name_takes_over_the_style_of_a_store() -> None:
    rows = [
        offer_row("b", n, "Quillon Bay", f"QUILLON BAY REEF {n}", options=(f"{n}0 ml",))
        for n in range(1, 9)
    ]
    style = style_of("b", rows)
    assert (style.brand_first, style.capitals, style.metric, style.size_in_title) == (1, 1, 1, 0)
    written = as_store(CREAM, style, lambda _: True, Random(1))
    assert written.product_title == "QUILLON BAY TIDEPOOL NIGHT CREAM"
    assert written.options == ("50 ml",)


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        (("Reef Oil 50 ml", 20), ("REEF OIL - 1.7 oz", 20), True),
        (("Reef Oil 50 ml", 20), ("Reef Oil 50 ml", 30), False),  # another price
        (("Reef Oil 50 ml", 20), ("Reef Oil 30 ml", 20), False),
        (("Reef Oil", 20), ("Quillon Bay Reef Oil", 20), True),
        (("Reef Oil", 20), ("Reef Oil+", 20), False),
        (("Night Reef", 20), ("Reef, Night", 20), True),
        (("Reef Lamps for Night", 20), ("Night Reef Lamp", 20), True),
        (("Reef Black/Grey Sock", 20), ("Reef Black/Black/Grey Sock", 20), False),
    ],
)
def test_doubles_are_judged_by_plain_words(
    a: tuple[str, int], b: tuple[str, int], same: bool
) -> None:
    x, y = (
        offer_row("a", n, "Quillon Bay", t, price_cents=p * 100)
        for n, (t, p) in enumerate((a, b), 1)
    )
    assert truth.double(x, y) is same


def test_two_options_of_one_product_are_never_a_double() -> None:
    def variant(n: int, product: int, *options: str) -> OfferRow:
        row = offer_row("a", n, "Quillon Bay", "Reef Bundle", options=options)
        return row.model_copy(update={"product_id": product})

    one, other = variant(1, 7, "S", "XL", "S"), variant(2, 7, "S", "S", "XL")
    assert not truth.double(one, other)
    assert truth.double(one, variant(2, 8, "S", "S", "XL"))  # two pages: nobody can tell
    assert truth.double(one, variant(2, 7, "s", "xl", "s"))


def test_two_pages_whose_addresses_say_two_things_are_no_double() -> None:
    def page(product: int, handle: str) -> OfferRow:
        row = offer_row("a", product, "Quillon Bay", "Reef Wallet")
        return row.model_copy(update={"product_id": product, "handle": handle})

    black = page(7, "reef-wallet-black")
    assert not truth.double(black, page(8, "reef-wallet-natural"))
    assert truth.double(black, page(8, "reef-wallet"))  # an old address, or another product?
    assert truth.double(black, page(8, "quillon-bay-reef-wallet-1"))
    assert truth.double(black, page(8, "copy-of-reef-wallet-natural"))


def test_a_second_page_on_sale_is_no_proof_of_another_product() -> None:
    full = offer_row("a", 1, "Quillon Bay", "Reef Bag", price_cents=9000)
    sale = offer_row("a", 2, "Quillon Bay", "Reef Bag", price_cents=6000)
    assert not truth.double(full, sale)
    assert truth.double(full, sale.model_copy(update={"compare_at_cents": 9000}))


def _snapshots(folder: Path, stores: dict[str, list[tuple[str, str, float]]]) -> None:
    day = folder / "2026-01-01"
    day.mkdir(parents=True)
    for host, listings in stores.items():
        with (day / f"{host}.csv").open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["domain", "url", "brand", "title", "price", "stock", "checked_date"])
            for n, (brand, title, price) in enumerate(listings):
                w.writerow([host, f"https://{host}/p/{n}", brand, title, price, "in", "2026-01-01"])


@pytest.fixture
def sources(tmp_path: Path) -> Path:
    """Two stores that share products, and one that sells its own brand."""
    _snapshots(
        tmp_path / "days",
        {
            "one.example": [
                ("Quillon Bay", "Tidepool Night Cream", 40),
                ("Quillon Bay", "Tidepool Night Cream", 95),  # another size, never said
                ("Quillon Bay", "Harbor Grinder", 200),
                ("Quillon Bay", "Harbor Grinder", 200),  # listed twice
                ("Quillon Bay", "Reef 5 Headphones", 100),
                ("Quillon Bay", "Gull Balm", 12),
            ],
            "two.example": [
                ("Quillon Bay", "Quillon Bay Reef 5 Headphones", 100),
                ("Quillon Bay", "Quillon Bay Reef 5 Stereo Headphones", 101),
                ("Quillon Bay", "Quillon Bay Gull Balm", 12),
            ],
        },
    )
    (tmp_path / "own.csv").write_text(
        "store_id,product_id,variant_id,handle,product_title,variant_title,price_cents,"
        "compare_at_cents,available,valid_from\n"
        "own,1,11,sock,Marlow Sock,S,900,,true,2026-01-01T00:00:00Z\n"
        "own,1,12,sock,Marlow Sock,M,900,,true,2026-01-01T00:00:00Z\n"
        "own,2,21,hat,Marlow Hat,Default Title,1900,2500,true,2026-01-01T00:00:00Z\n"
    )
    (tmp_path / "stores.yml").write_text("stores:\n  - {id: own, name: Marlow, category: hats}\n")
    path = tmp_path / "sources.yml"
    path.write_text(
        "groups:\n"
        "  - category: things\n"
        "    sources:\n"
        "      - {kind: snapshots, path: days, hosts: [one.example, two.example]}\n"
        "one_store: {path: own.csv, stores: [stores.yml]}\n"
    )
    return path


@pytest.fixture(autouse=True)
def _fresh(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(truth, "_world", [])


def test_wrong_and_missed_are_counted_and_no_name_is_public(sources: Path, tmp_path: Path) -> None:
    out, pairs = tmp_path / "truth.json", tmp_path / "pairs.csv"
    args = ["--sources", str(sources), "--workers", "1", "--out", str(out), "--pairs", str(pairs)]
    assert truth.main(args) == 0
    numbers = json.loads(out.read_text())
    shelf = numbers[truth.SHELF]["name"]["things"]
    assert shelf["pairs"] == 15 + 3
    assert shelf["doubles"] == 1
    # Two pairs, each asked from both sides. Without the right headphones the other store's
    # neighbour is proposed: "stereo" is a word that a name may leave out, and the prices are
    # too close to tell the two apart.
    for part in (truth.GONE, truth.ALONE):
        assert numbers[part]["name"]["things"] == {"pairs": 4, "wrong": 1, "doubles": 0}
    assert numbers[truth.CHANGED]["name"]["hats (own brands)"]["pairs"] > 10
    assert numbers[truth.HAND]["name"]["by fact: capitals"]["pairs"] > 5
    assert set(numbers[truth.PATH]) == {"name"}  # no barcode and no part number here
    text = out.read_text().lower()
    assert not any(word in text for word in ("quillon", "marlow", "example", "tidepool"))
    with pairs.open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert {"double", "wrong"} <= {r["outcome"] for r in rows}


def test_the_index_finds_what_every_pair_finds(sources: Path, tmp_path: Path) -> None:
    names = [
        "Reef 650 Lamp", "Reef650 Lamp", "Lamp Reef 650", "Reef 660 Lamp", "Leave In Mist",
        "Leavein Mist", "Dual Use Balm", "DUB", "Gull Mk II", "Gull 2", "Gull II", "Gull",
        "Eau de Parfum Marsh", "Marsh EDP", "Espresso Machine Marsh", "Marsh",
    ]  # fmt: skip
    listings = [("Quillon Bay", n, 10.0 + i) for i, n in enumerate(names)]
    _snapshots(tmp_path / "more", {"one.example": listings})
    sources.write_text(sources.read_text().replace("path: days", "path: more"))
    found = []
    for every in (False, True):
        truth._world.clear()
        tally = truth.run(sources, 1, [truth.SHELF], every)
        found.append([p for p in tally.pairs if p["matcher"] == truth.NAME])
        assert tally.asked[(truth.SHELF, truth.NAME, "things", "")] == 16 * 15 // 2
    assert found[0] == found[1]
    assert len(found[0]) >= 4


def test_two_workers_count_the_same(sources: Path) -> None:
    alone = truth.counts(truth.run(sources, 1))
    truth._world.clear()
    assert truth.counts(truth.run(sources, 2)) == alone


def test_a_changed_name_is_checked_like_a_real_one() -> None:
    """The rewritten rows go through the same door as those of a store."""
    for r in changed(CREAM, [], Random(3)):
        if r.what in ("size", "count", "set or single", "men or women"):
            assert not name_check(to_offer(r.base or CREAM), to_offer(r.row), "fuzzy").ok, r.what


def test_the_page_shows_the_numbers_of_the_two_files() -> None:
    root = Path(__file__).parent.parent
    before, now = (
        json.loads((root / "data" / "precision" / name).read_text(encoding="utf-8"))
        for name in ("truth-2026-12-22.json", "truth.json")
    )
    assert truth.page(before, now) in (root / "docs" / "precision.md").read_text(encoding="utf-8")


def test_a_page_adds_the_shared_check_to_both_matchers() -> None:
    before = {
        truth.SHELF: {truth.CODE: {"tea": {"pairs": 100, "wrong": 4, "doubles": 1}}},
        truth.CHANGED: {
            truth.CODE: {
                "tea": {"pairs": 10, "wrong": 3},
                "by fact: size": {"pairs": 10, "wrong": 3},
            }
        },
        truth.PATH: {"barcode": {"tea": {"pairs": 5, "missed": 2}}},
    }
    now = json.loads(json.dumps(before))
    now[truth.SHELF][truth.CODE]["tea"]["wrong"] = 0
    page = truth.page(before, now)
    assert "| tea | 7 → **3** of 110 | 2 → **2** of 5 | 7 → **3** of 110 | - | - | - |" in page
    assert "| one shelf | barcode or part number | called the same | 4 → **0** of 100 |" in page
