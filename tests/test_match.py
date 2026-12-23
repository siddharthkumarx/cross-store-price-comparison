from __future__ import annotations

from datetime import UTC, datetime
from itertools import product
from typing import Any

from crossprice.match import (
    Thresholds,
    brand_key,
    candidate_pairs,
    match,
    name_check,
    names_agree,
    price_gap,
    proposals,
    sku_key,
    to_offer,
    tokens,
)
from crossprice.models import OfferRow
from crossprice.precision import MIN_THRESHOLD, choose_threshold, evaluate, manual_sample

T0 = datetime(2026, 11, 20, 7, 41, tzinfo=UTC)


def row(retailer: str, vid: int, title: str, **kw: Any) -> OfferRow:
    data: dict[str, Any] = {
        "retailer_id": retailer,
        "product_id": vid // 10 or 1,
        "variant_id": vid,
        "handle": title.lower().replace(" ", "-"),
        "brand": "Baratza",
        "product_type": "Grinder",
        "product_title": title,
        "variant_title": "Default Title",
        "options": (),
        "sku": "",
        "gtin14": None,
        "price_cents": 17000,
        "compare_at_cents": None,
        "availability": "in_stock",
        "observed_at": T0,
    }
    data.update(kw)
    return OfferRow.model_validate(data)


def test_brand_key_ignores_case_punctuation_and_legal_suffixes() -> None:
    assert brand_key("Baratza, Inc.") == brand_key("BARATZA") == "baratza"
    assert brand_key("Fellow Industries USA", {"fellowindustries": "fellow"}) == "fellow"
    assert brand_key("Café & Co") == "cafeand"


def test_tokens_join_numbers_and_units() -> None:
    assert tokens("Hario V60 Kettle 1.2 L") == ["hario", "v60", "kettle", "1", "2l"]
    assert "250ml" in tokens("Carafe 250 ml")


def test_sku_key_rejects_internal_or_gtin_skus() -> None:
    assert sku_key("ESP-120-BLK", 1) == "ESP120BLK"
    assert sku_key("abc", 1) is None
    assert sku_key("ABCD", 1) is None  # no digit
    assert sku_key("4006381333931", 1) is None  # a GTIN, not a part number
    assert sku_key("123456", 123456) is None  # the variant id itself


def test_barcode_pairs_make_one_product_with_one_offer_per_retailer() -> None:
    g = "04006381333931"
    rows = [
        row("a", 10, "Encore ESP", gtin14=g),
        row("b", 20, "Encore ESP Grinder", gtin14=g),
        row("c", 30, "Baratza Encore ESP", gtin14=g),
        row("c", 31, "Encore ESP - New", gtin14=g),
    ]
    res = match([to_offer(r) for r in rows], Thresholds())
    assert len(res.products) == 1
    assert set(res.products[0].members) == {"a", "b", "c"}
    assert res.products[0].key == g
    assert res.gtin_duplicates == 1
    assert res.held == []


def test_a_shared_barcode_with_another_name_is_held() -> None:
    g = "04006381333931"
    rows = [
        row("a", 10, "Encore ESP Grinder", gtin14=g),
        row("b", 20, "Encore ESP Grinder", gtin14=g),
        row("c", 30, "Something else entirely", gtin14=g),
    ]
    res = match([to_offer(r) for r in rows], Thresholds())
    assert [set(p.members) for p in res.products] == [{"a", "b"}]
    assert {h.status for h in res.held} == {"conflict"}
    assert {k for h in res.held for k in h.pair.ordered} == {("a", 10), ("b", 20), ("c", 30)}


def test_fuzzy_needs_numbers_and_options_to_agree() -> None:
    rows = [
        row("a", 10, "Encore ESP Coffee Grinder"),
        row("b", 20, "Baratza Encore ESP Grinder"),
        row("a", 11, "Sette 270Wi Grinder"),
        row("b", 21, "Sette 270 Grinder"),
        row("a", 12, "Virtuoso+ Grinder", options=("White",)),
        row("b", 22, "Virtuoso+ Grinder", options=("Black",)),
    ]
    pairs = {(p.a[1], p.b[1]): p for p in candidate_pairs([to_offer(r) for r in rows])}
    assert pairs[(10, 20)].score >= 0.6
    assert pairs[(10, 20)].reason == "mutual best"
    assert (11, 21) not in pairs  # 270wi vs 270: conflicting model numbers
    assert (12, 22) not in pairs  # white vs black


def test_fuzzy_rejects_far_apart_prices() -> None:
    rows = [row("a", 10, "Encore ESP"), row("b", 20, "Encore ESP", price_cents=50000)]
    assert candidate_pairs([to_offer(r) for r in rows]) == []


def test_mpn_tier_matches_brand_scoped_skus() -> None:
    rows = [
        row("a", 10, "Encore ESP Grinder", sku="1ZB-ESP-120"),
        row("b", 20, "Encore Espresso grinder (120V)", sku="1zb esp 120"),
    ]
    (pair,) = candidate_pairs([to_offer(r) for r in rows])
    assert pair.tier == "mpn"
    assert pair.score >= 0.85


def test_shared_sku_within_a_retailer_is_not_a_part_number() -> None:
    rows = [
        row("a", 10, "Encore ESP", sku="GRIND01"),
        row("a", 30, "Sette 30", sku="GRIND01"),
        row("b", 20, "Burr set", sku="GRIND01"),
    ]
    assert all(p.tier != "mpn" for p in candidate_pairs([to_offer(r) for r in rows]))


def test_thresholds_gate_what_is_compared_and_gtins_veto() -> None:
    rows = [
        row("a", 10, "Encore ESP Coffee Grinder", gtin14="00012345678905"),
        row("b", 20, "Baratza Encore ESP Grinder", gtin14="04006381333931"),
        row("a", 11, "Virtuoso Plus Grinder"),
        row("b", 21, "Virtuoso Plus Grinder"),
    ]
    offers = [to_offer(r) for r in rows]
    assert match(offers, Thresholds()).products == []  # no threshold yet: GTIN only
    res = match(offers, Thresholds(mpn=0.6, fuzzy=0.6))
    assert [sorted(p.members.values()) for p in res.products] == [[("a", 11), ("b", 21)]]
    assert res.products[0].tier == "fuzzy"
    assert res.products[0].key.startswith("M")
    assert any(p.a == ("a", 10) for p in res.possible)  # GTINs disagree: never compared


def test_one_offer_per_retailer_per_product() -> None:
    g = "04006381333931"
    rows = [
        row("a", 10, "Encore ESP", gtin14=g),
        row("b", 20, "Encore ESP", gtin14=g),
        row("b", 21, "Encore ESP"),
    ]
    res = match([to_offer(r) for r in rows], Thresholds(fuzzy=0.5, mpn=0.5))
    assert all(len(set(p.members)) == len(p.members) for p in res.products)
    assert len(res.products) == 1


def test_evaluation_scores_blind_pairs_against_gtins() -> None:
    g1, g2 = "04006381333931", "00012345678905"
    rows = [
        row("a", 10, "Encore ESP Grinder", gtin14=g1),
        row("b", 20, "Encore ESP Grinder", gtin14=g1),
        row("a", 11, "Virtuoso Plus", gtin14=g2),
        row("b", 21, "Virtuoso Plus", gtin14="00000096385074"),
    ]
    offers = [to_offer(r) for r in rows]
    ev = evaluate(offers, candidate_pairs(offers), Thresholds(fuzzy=0.5))
    fz = ev.tiers["fuzzy"]
    assert (fz.evaluated, fz.true_matches, fz.false_matches) == (2, 1, 1)
    assert fz.precision == 0.5
    assert ev.gtin_pairs == 1
    assert ev.combined_recall == 1.0


def test_threshold_needs_enough_cases_at_target_precision() -> None:
    good = [(0.9, True)] * 150
    assert choose_threshold(good, "fuzzy") == 0.9
    assert choose_threshold([(0.9, True)] * 50, "fuzzy") is None
    mixed = [(0.95, True)] * 120 + [(0.75, False)] * 10 + [(0.75, True)] * 10
    assert choose_threshold(mixed, "fuzzy") == 0.95


def test_manual_sample_prefers_non_gtin_pairs() -> None:
    from crossprice.match import Pair

    pairs = [Pair(("a", i), ("b", i), "gtin", 1.0, "x") for i in range(5)]
    pairs += [Pair(("a", 100 + i), ("b", 100 + i), "fuzzy", 0.9, "x") for i in range(3)]
    sample = manual_sample(pairs, n=4)
    assert [p.tier for p in sample[:3]] == ["fuzzy"] * 3
    assert sample == manual_sample(list(reversed(pairs)), n=4)


def test_option_values_compare_on_their_main_part() -> None:
    from crossprice.match import option_value

    assert option_value("Lady (cranberry with neutral undertones)") == "lady"
    assert option_value("Truffle - deep-dark warm") == "truffle"
    assert option_value("One Size") == option_value("Default Title") == ""


def test_trade_marks_and_brand_suffixes_do_not_split_names() -> None:
    assert tokens("SuperSuede™ Baked Eyeshadow") == ["supersuede", "baked", "eyeshadow"]
    assert brand_key("ILIA Beauty") == brand_key("Ilia") == "ilia"
    assert brand_key("Skin") == "skin"  # a one-word brand keeps its name


def test_shorter_name_for_the_same_model_still_matches() -> None:
    rows = [
        row("a", 10, "UnCoverup", brand="RMS Beauty", options=("000",), price_cents=4200),
        row("b", 20, "UnCoverup Concealer", brand="RMS", options=("000",), price_cents=4200),
        row("a", 11, "UnCoverup", brand="RMS Beauty", options=("11",), price_cents=4200),
    ]
    pairs = candidate_pairs([to_offer(r) for r in rows])
    best = max(pairs, key=lambda p: p.score)
    assert (best.a, best.b) == (("a", 10), ("b", 20))
    assert best.score >= 0.7


def test_strip_brand_for_display() -> None:
    from crossprice.match import strip_brand

    assert strip_brand("Augustinus Bader", "Augustinus Bader The Cream - 1.7 oz") == (
        "The Cream - 1.7 oz"
    )
    assert strip_brand("MD SolarSciences", "MDSolarSciences Quick Dry Body Spray") == (
        "Quick Dry Body Spray"
    )
    assert strip_brand("Tata Harper", "Tata Harper: Clarifying Mask") == "Clarifying Mask"
    assert strip_brand("WESTMAN ATELIER", "Lip Suede") == "Lip Suede"
    assert strip_brand("Purito", "Purito") == "Purito"


def held(*rows: OfferRow) -> tuple[int, dict[tuple[str, str], str]]:
    """Products compared, and the held pairs by store with their status."""
    res = match([to_offer(r) for r in rows], Thresholds())
    return len(res.products), {
        (h.pair.ordered[0][0], h.pair.ordered[1][0]): h.status for h in res.held
    }


G = "04006381333931"


def test_a_vague_third_name_is_not_compared_with_either_of_two_products() -> None:
    milky = row("a", 10, "Liposome Repair Milky Cream", gtin14=G)
    intensive = row("b", 20, "Liposome Repair Intensive Cream", gtin14=G)
    vague = row("c", 30, "Liposome Repair Cream Moisturizer", gtin14=G)
    n, pairs = held(milky, intensive, vague)
    assert n == 0
    assert pairs == dict.fromkeys((("a", "b"), ("a", "c"), ("b", "c")), "conflict")


def test_a_barcode_that_carries_two_products_compares_only_names_that_agree_in_full() -> None:
    plain = row("a", 10, "Radiance Elixir", gtin14=G)
    longer = row("b", 20, "Radiance Brightening Elixir", gtin14=G)
    assert held(plain, longer) == (1, {})
    other = row("c", 30, "Radiance Repair Elixir", gtin14=G)
    n, pairs = held(plain, longer, other)
    assert n == 0
    assert pairs == dict.fromkeys((("a", "b"), ("a", "c"), ("b", "c")), "conflict")


def test_a_store_that_prints_a_barcode_on_two_products_is_not_compared_by_it() -> None:
    plain = row("a", 10, "Radiance Elixir", gtin14=G)
    longer = row("b", 20, "Radiance Brightening Elixir", gtin14=G)
    assert held(plain, longer, row("b", 21, "Radiance Repair Elixir", gtin14=G)) == (
        0,
        {("a", "b"): "conflict"},
    )
    # The same product listed twice is no second product.
    assert held(plain, longer, row("b", 21, "Radiance Brightening Elixir", gtin14=G)) == (1, {})


def test_a_product_that_comes_in_several_is_not_compared_with_a_name_without_the_option() -> None:
    silent = row("a", 10, "Wet Lip Oil Gloss", gtin14=G)
    cherry = row("b", 20, "Wet Lip Oil Gloss", options=("Cherry",), gtin14=G, product_id=7)
    assert held(silent, cherry) == (1, {})
    peach = row("b", 21, "Wet Lip Oil Gloss", options=("Peach",), product_id=7)
    assert held(silent, cherry, peach) == (0, {("a", "b"): "conflict"})


def test_the_part_number_matcher_asks_the_shelf_too() -> None:
    def said(*rows: OfferRow) -> set[str]:
        res = match([to_offer(r) for r in rows], Thresholds())
        return {p.reason for p in res.possible if p.tier == "mpn"}

    plain = row("a", 10, "The Body Cream", sku="BC-10200")
    other = row("b", 20, "The Nourishing Body Cream", sku="BC-10200")
    assert said(plain, other) == {"mutual best"}
    (reason,) = said(plain, other, row("b", 40, "The Body Cream", sku="BC-10900"))
    assert reason.endswith("a store sells the two names as two products")


def test_a_word_one_store_uses_to_tell_two_products_apart_is_a_conflict() -> None:
    plain = row("a", 10, "The Body Cream", gtin14=G)
    other = row("b", 20, "The Nourishing Body Cream", gtin14=G)
    assert held(plain, other) == (1, {})  # one barcode, and nothing speaks against it
    sold_too = row("b", 40, "The Body Cream")
    assert held(plain, other, sold_too) == (0, {("a", "b"): "conflict"})


def test_a_size_only_one_store_states_is_held_apart() -> None:
    sized = row("a", 10, "Soothing Gel", options=("4 fl oz",), gtin14=G)
    silent = row("b", 20, "Soothing Gel", gtin14=G)
    same = row("c", 30, "Soothing Gel 120 ml", gtin14=G)
    n, pairs = held(sized, silent, same)
    assert n == 1  # the two stores that state the size are still compared
    assert pairs == {("a", "b"): "size not stated", ("b", "c"): "size not stated"}


def test_a_group_never_joins_two_listings_that_are_held_apart() -> None:
    # The chain a - c - b would put a and b in one product, though their names conflict.
    rows = [
        row("a", 10, "Encore ESP Grinder Black", gtin14=G),
        row("b", 20, "Encore ESP Grinder White", gtin14=G),
        row("c", 30, "Encore ESP Grinder", gtin14=G),
    ]
    for order in (rows, rows[::-1]):
        res = match([to_offer(r) for r in order], Thresholds())
        assert all(not {"a", "b"} <= set(p.members) for p in res.products)


def test_a_name_or_part_number_match_needs_names_that_agree() -> None:
    rows = [
        row("a", 10, "Classic Evo Pro Machine", sku="RI9380-46"),
        row("b", 20, "Classic Evo Pro Machine Refurbished", sku="RI9380-46"),
        row("a", 11, "Impress Tamper", sku="IMP-54"),
        row("b", 21, "Touch Impress Tamper", sku="IMP-54"),
    ]
    res = match([to_offer(r) for r in rows], Thresholds(mpn=0.0, fuzzy=0.0))
    assert res.products == []
    assert all(p.reason != "mutual best" for p in res.possible)


def test_a_held_barcode_pair_is_no_truth_for_the_blind_test() -> None:
    rows = [
        row("a", 10, "Repair Milky Cream", gtin14=G),
        row("b", 20, "Repair Intensive Cream", gtin14=G),
    ]
    offers = [to_offer(r) for r in rows]
    res = match(offers, Thresholds())
    assert evaluate(offers, res.candidates, Thresholds()).gtin_pairs == 1
    assert evaluate(offers, res.candidates, Thresholds(), res.held).gtin_pairs == 0


def test_equal_names_at_far_apart_prices_are_held() -> None:
    """What tells the two apart stands in neither name (D-023)."""

    def offer(cents: int, title: str = "Night Serum", listed: int | None = None) -> Any:
        return to_offer(row("a", 10, title, price_cents=cents, compare_at_cents=listed))

    def held(cents: int, tier: str, title: str = "Night Serum") -> bool:
        c = name_check(offer(10_000, title), offer(cents, title), tier)
        assert c.ok or "times apart" in c.reason
        return not c.ok

    # The less there is besides the name, the closer the prices must be.
    assert [held(10_900, t) for t in ("fuzzy", "mpn", "gtin")] == [False, False, False]
    assert [held(11_500, t) for t in ("fuzzy", "mpn", "gtin")] == [True, False, False]
    assert [held(13_000, t) for t in ("fuzzy", "mpn", "gtin")] == [True, True, False]
    assert [held(16_000, t) for t in ("fuzzy", "mpn", "gtin")] == [True, True, True]
    # A size in both names explains nothing away, but leaves more room.
    assert not held(11_500, "fuzzy", "Night Serum 30 ml")
    assert held(12_500, "fuzzy", "Night Serum 30 ml")
    # A plug is no size: "4.4mm" does not say how long the cable is.
    assert held(11_500, "fuzzy", "Heron Cable 4.4mm")


def test_a_sale_is_measured_by_the_closest_of_price_and_list_price() -> None:
    def offer(cents: int, listed: int | None) -> Any:
        return to_offer(row("a", 10, "Night Serum", price_cents=cents, compare_at_cents=listed))

    assert price_gap(offer(5_000, 10_000), offer(10_000, None)) == 1.0
    assert price_gap(offer(5_000, None), offer(10_000, None)) == 2.0
    assert price_gap(offer(8_000, 10_000), offer(6_000, 9_000)) == 10_000 / 9_000
    # One store's old price is the other's price today: only when it is the very same.
    assert price_gap(offer(9_000, 12_000), offer(12_000, 14_500)) == 1.0
    assert price_gap(offer(18_000, 24_000), offer(22_500, 30_000)) == 1.25


def test_asking_the_prices_first_changes_no_answer() -> None:
    names = ("Night Serum", "Night Serum 50 ml", "Night Serum 1.7 fl oz", "Day Serum")
    for tier in ("gtin", "mpn", "fuzzy"):
        said = set()
        for title_a, title_b in product(names, repeat=2):
            for cents in (10000, 10200, 10900, 11100, 11900, 12100, 12600, 14900, 15100, 21000):
                a = to_offer(row("a", 10, title_a, price_cents=10000))
                b = to_offer(row("b", 20, title_b, price_cents=cents))
                said.add(names_agree(a, b, tier))
                assert names_agree(a, b, tier) == name_check(a, b, tier).ok
        assert said == {True, False}


def test_what_only_a_page_address_says_counts_when_the_prices_differ() -> None:
    def bag(address: str, cents: int = 10_000) -> Any:
        return to_offer(row("a", 10, "Leather Bag", handle=address, price_cents=cents))

    here = bag("leather-bag")
    for tier in ("fuzzy", "mpn", "gtin"):
        for more in ("leather-bag-black", "leather-bag-kit", "leather-bag-40cm"):
            colour = tier == "fuzzy" and more == "leather-bag-black"  # at one price too
            assert name_check(here, bag(more), tier).ok != colour
            assert name_check(here, bag(more, 10_100), tier).ok != colour  # rounding
            assert not name_check(here, bag(more, 10_500), tier).ok
        assert name_check(here, bag("leather-bag-1", 10_500), tier).ok
    assert not name_check(bag("leather-bag-mens"), bag("leather-bag-womens"), "fuzzy").ok


def proposed(*rows: OfferRow) -> tuple[list[tuple[int, int]], set[str]]:
    """The pairs called the same, by variant, and why the others are not."""
    said = proposals([to_offer(r) for r in rows], Thresholds(**MIN_THRESHOLD))
    return [(p.a[1], p.b[1]) for p in said.same], {p.reason for p in said.refused}


def test_names_that_agree_are_found_whatever_words_they_share() -> None:
    """The score counts words as they stand; these two share too few (D-024)."""
    for a, b in (
        ("Night Serum 50 ml", "Night Serum 1.7 fl oz"),
        ("KR 800S Headphones", "KR 800 S Headphones"),
        ("Leave-In Mist", "Leavein Mist"),
    ):
        rows = [row("a", 10, a), row("b", 20, b)]
        assert proposed(*rows) == ([(10, 20)], set())
        # The plan of the pages read each day is made from the score alone, as before.
        assert candidate_pairs([to_offer(r) for r in rows]) == []


def test_names_that_agree_come_before_a_higher_score() -> None:
    here = row("a", 10, "Night Serum 50 ml")
    same = row("b", 20, "Night Serum 1.7 fl oz")
    neighbour = row("b", 30, "Night Serum 50 ml Refill")
    (best,) = candidate_pairs([to_offer(r) for r in (here, same, neighbour)])
    assert best.b == ("b", 30)  # by its words the refill is closer
    assert proposed(here, same, neighbour)[0] == [(10, 20)]


def test_a_store_that_lists_one_product_twice_is_no_tie() -> None:
    here, first = row("a", 10, "Night Serum"), row("b", 20, "Night Serum")
    assert proposed(here, first, row("b", 30, "Night Serum")) == ([(10, 20)], {"not mutual"})
    # Two barcodes are two products, whatever the names say: nobody knows which one it is.
    coded = [
        row("b", 20, "Night Serum", gtin14="04006381333931"),
        row("b", 30, "Night Serum", gtin14="00012345678905"),
    ]
    assert proposed(here, *coded) == ([], {"tied candidates"})


def test_a_name_that_a_store_sells_at_two_prices_is_held() -> None:
    """One of the two is another product, and nothing says which (D-024)."""
    here, there = row("a", 10, "Night Serum"), row("b", 20, "Night Serum")
    why = {"names: a store sells this name at two prices"}
    for second in (
        row("b", 30, "Night Serum", price_cents=19000),
        row("b", 30, "Serum, Night", price_cents=19000),
        # What tells the two apart in the one store, the other store need not have.
        row("b", 30, "Night Serum", price_cents=19000, sku="NS-OPEN"),
        row("b", 30, "Night Serum", price_cents=19000, handle="mens-night-serum"),
        row("a", 30, "Night Serum", price_cents=19000),
    ):
        said, refused = proposed(here, there, second)
        assert (said, refused & why) == ([], why)
    sized = row("b", 30, "Night Serum 100 ml", price_cents=19000)  # that is another name
    assert proposed(here, there, sized)[0] == [(10, 20)]
    # A part number says which one it is.
    coded = [row(s, v, "Night Serum", sku="NS-100") for s, v in (("a", 10), ("b", 20))]
    assert proposed(*coded, row("b", 30, "Night Serum", price_cents=19000))[0] == [(10, 20)]


def test_two_letters_mean_a_colour_when_the_shelf_says_so() -> None:
    """The store writes "Silver" on its other product with "-SL" (D-026)."""
    here = row("a", 10, "Axon Headphones", sku="AXON-NEW-SL")
    there = row("b", 20, "Axon Headphones", sku="1000-AXN")
    silver = row("a", 30, "Zephyr Headphones", options=("Silver",), sku="ZPH-SL")
    satin = row("a", 30, "Zephyr Headphones", options=("Satin Black",), sku="ZPH-SB")
    why = {'names: only one part number says "sl", a colour there'}
    assert proposed(here, there)[0] == [(10, 20)]  # nothing says what the letters mean
    said, refused = proposed(here, there, silver)
    assert (said, refused & why) == ([], why)
    black = here.model_copy(update={"sku": "AXON-NEW-SB"})
    assert proposed(black, there, satin)[0] == []
    # Another meaning on the same shelf, another store's shelf, or a name that explains them.
    low = row("a", 40, "Zephyr Cartridge", options=("Slim",), sku="ZPC-SL")
    assert proposed(here, there, silver, low)[0] == [(10, 20)]
    assert proposed(here, there, silver.model_copy(update={"retailer_id": "c"}))[0] == [(10, 20)]
    slim = [
        row(s, v, "Axon Slim Headphones", sku=c)
        for s, v, c in (("a", 10, "AXS-SL"), ("b", 20, "77-A"))
    ]
    assert proposed(*slim, silver)[0] == [(10, 20)]
    # Both part numbers say it, or both names state the colour.
    both = there.model_copy(update={"sku": "1000-AXN-SL"})
    assert proposed(here, both, silver)[0] == [(10, 20)]
    knob = {"options": ("Black with Silver Knob",)}
    assert proposed(*(r.model_copy(update=knob) for r in (black, there)), satin)[0] == [(10, 20)]


def by_part_number(*rows: OfferRow) -> list[tuple[int, int]]:
    said = proposals([to_offer(r) for r in rows], Thresholds(**MIN_THRESHOLD))
    return [(p.a[1], p.b[1]) for p in said.same if p.tier == "mpn"]


def test_a_part_number_without_a_digit_counts_when_the_name_does_not_say_it() -> None:
    def pads(retailer: str, vid: int, code: str, title: str = "Ear Pads for the Axon") -> OfferRow:
        return row(retailer, vid, title, sku=code)

    here = pads("a", 10, "QPZ-AXON-SK")
    assert by_part_number(here, pads("b", 20, "qpz axon sk")) == [(10, 20)]
    # One title prints the number: that is no other name.
    printed = pads("b", 20, "QPZ-AXON-SK", "QPZ-AXON-SK Replacement Ear Pads for the Axon")
    assert by_part_number(here, printed) == [(10, 20)]
    # "EAR-PADS" only repeats the name: every store may come to that by itself.
    assert by_part_number(pads("a", 10, "EAR-PADS"), pads("b", 20, "EAR-PADS")) == []
    # A store that prints it on two products uses it for something else.
    assert by_part_number(here, pads("b", 20, "QPZ-AXON-SK"), pads("b", 30, "QPZ-AXON-SK")) == []
    # And the names still have to agree.
    assert by_part_number(here, pads("b", 20, "QPZ-AXON-SK", "Ear Pads for the Bexon")) == []


def test_what_kind_of_device_it_is_may_stand_in_one_name_only() -> None:
    """At one price, and while no store sells both names (``Check.only``)."""
    here = row("a", 10, "QP-1 Flagship Preamplifier")
    there = row("b", 20, "QP-1 Preamplifier")
    assert proposed(here, there)[0] == [(10, 20)]
    assert proposed(here, row("b", 20, "QP-1 Preamplifier", price_cents=17900))[0] == []
    names = {30: "QP-1 Flagship Preamplifier", 40: "QP-1 Preamplifier"}
    for codes in ({}, {30: "300-AX-4016-00", 40: "300-AX-4017-00"}):  # two products, two numbers
        both = [row("c", vid, name, sku=codes.get(vid, "")) for vid, name in names.items()]
        a, b = (
            r.model_copy(update={"sku": "300-AX-4018-00"}) if codes else r for r in (here, there)
        )
        assert (10, 20) not in proposed(a, b, *both)[0]
    # Any other word may name another product, and so may a word that an option picks.
    for title, more in (
        ("QP-1 Pro Preamplifier", {}),
        ("QP-1 Preamplifier with Balanced Cable", {}),
        ("QP-1 Preamplifier", {"variant_title": "Balanced", "options": ("Balanced",)}),
    ):
        assert proposed(row("a", 10, title, **more), there)[0] == [], title
    # Two espresso machines of one name, and one store says how the boiler works.
    plain, dual = "Lucia X Espresso Machine", "Lucia X Dual Boiler Espresso Machine"
    assert proposed(row("a", 10, plain), row("b", 20, dual))[0] == [(10, 20)]


def test_a_word_on_how_a_thing_is_built_needs_one_price() -> None:
    """Under one code a name may leave out "Wireless", a colour or the model, as long as the
    other store asks the same price (D-027)."""
    names = ("Zephyr II Wireless", "Zephyr II Black", "Zephyr II ZP1000 Reference")
    for name in names:
        for code in ({"gtin14": G}, {"sku": "300-ZP-4018-00"}):
            here = row("a", 10, "Zephyr II", price_cents=6000, **code)
            same = row("b", 20, name, price_cents=6100, **code)
            assert proposed(here, same)[0] == [(10, 20)], name
            assert proposed(here, same.model_copy(update={"price_cents": 9000}))[0] == [], name
    # What a cream does for the skin says nothing about its price.
    plain, praised = row("a", 10, "Body Cream", gtin14=G), row("b", 20, "Smoothing Body Cream")
    dear = praised.model_copy(update={"gtin14": G, "price_cents": 19000})
    assert proposed(plain, dear)[0] == [(10, 20)]


def test_a_spelling_mistake_needs_one_price_and_no_shelf_with_both_names() -> None:
    here = row("a", 10, "Saemori Matcha", gtin14=G)
    there = row("b", 20, "Samori Matcha", gtin14=G)
    assert proposed(here, there)[0] == [(10, 20)]
    assert proposed(here, there.model_copy(update={"price_cents": 14000}))[0] == []
    both = row("c", 30, "Saemori Matcha"), row("c", 40, "Samori Matcha")
    assert (10, 20) not in proposed(here, there, *both)[0]


def test_a_note_on_one_option_only_tells_it_from_the_others() -> None:
    """A store that describes its shades describes them all (D-027)."""

    def powder(retailer: str, vid: int, *options: str, **kw: Any) -> list[OfferRow]:
        kw = {"product_id": vid, "gtin14": G, **kw}
        first = [row(retailer, vid, "Setting Powder", options=(options[0],), **kw)]
        kw["gtin14"] = None
        rest = enumerate(options[1:], start=vid + 1)
        return first + [row(retailer, n, "Setting Powder", options=(o,), **kw) for n, o in rest]

    here = powder("a", 10, "Translucent")
    for more in ((), ("Honey",), ("Honey", "Deep (Warm)", "Rose")):
        said, _ = proposed(*here, *powder("b", 20, "Translucent (Luminous)", *more))
        assert (10, 20) not in said, more
    shades = ("Translucent (Luminous)", "Honey (Warm)", "Rose (Cool)", "Deep")
    assert (10, 20) in proposed(*here, *powder("b", 20, *shades))[0]
    # A phrase on the shade tells nothing apart, and neither does a badge.
    for note in ("Translucent (a warm, sheer champagne glow)", "Translucent (New)"):
        assert (10, 20) in proposed(*here, *powder("b", 20, note))[0], note


def test_a_name_that_a_store_gives_to_two_things_is_held() -> None:
    """One name and one price, but its pages or part numbers tell two products (D-027)."""
    first = row("b", 20, "Leather Case", handle="leather-case")
    why = "names: a store sells two things under this name"
    for more, two in (
        ({"handle": "leather-case-1"}, False),  # the same page twice
        ({"handle": "leather-case-corporate"}, False),
        ({"handle": "leather-case-black"}, True),
        ({"handle": "leather-case-lens-kit"}, True),
        ({"handle": "leather-case", "sku": "LEATHER-CASE-BLACK"}, True),
    ):
        # The other store has the one, or the other, and its page may say which or not.
        for address in ("case", "leather-case", more["handle"]):
            here = row("a", 10, "Leather Case", handle=address)
            said, refused = proposed(here, first, row("b", 30, "Leather Case", **more))
            assert bool(said) != two, (more, address)
            assert bool(refused & {why, "tied candidates"}) == two, (more, address)
    # Two dollars more, and the two are no tie, but they are still two things.
    here = row("a", 10, "Leather Case", handle="case")
    kit = row("b", 30, "Leather Case", handle="leather-case-lens-kit", price_cents=17200)
    said, refused = proposed(here, first, kit)
    assert (said, why in refused) == ([], True)
    # A part number says which one it is.
    coded = [row(s, v, "Leather Case", sku="LC-100") for s, v in (("a", 10), ("b", 20))]
    other = row("b", 30, "Leather Case", handle="leather-case-black")
    assert proposed(*coded, other)[0] == [(10, 20)]


def test_a_part_number_of_the_maker_lets_one_name_say_more() -> None:
    code = "300-AX-4018-00"
    here = row("a", 10, "Axon Headphones 2024 Revision", sku=code)
    there = row("b", 20, "Axon Headphones", sku=code)
    assert by_part_number(here, there) == [(10, 20)]
    anc = row("a", 10, "Axon Noise-Cancelling Headphones", sku=code)
    assert by_part_number(anc, there) == [(10, 20)]
    # Not at another price, not when a store sells both, not with another year.
    assert by_part_number(here, row("b", 20, "Axon Headphones", sku=code, price_cents=17900)) == []
    both = row("b", 30, "Axon Headphones 2024 Revision", sku="300-AX-4019-00")
    assert by_part_number(here, there, both) == []
    assert by_part_number(here, row("b", 20, "Axon Headphones 2021", sku=code)) == []
    # A number that only repeats the name may be each store's own.
    own = [
        row("a", 10, "Axon 24 Headphones 2024 Revision", sku="Axon 24"),
        row("b", 20, "Axon 24 Headphones", sku="Axon 24"),
    ]
    assert by_part_number(*own) == []
    # Words that name another member of a line are never a description.
    assert by_part_number(row("a", 10, "Axon Pro Headphones", sku=code), there) == []
    # The same words under a barcode stay held: 1.0 is the price, not the proof.
    gtin = "00012345678905"
    coded = [
        row("a", 10, "Zephyr Body Lotion", gtin14=gtin),
        row("b", 20, "Body Lotion", gtin14=gtin),
    ]
    assert proposed(*coded)[0] == []
