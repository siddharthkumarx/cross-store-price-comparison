"""The name check (D-022): the live-check cases, 40 attacks and 10 controls.

``fixtures/name-check.csv`` holds real product names. "live" are the 7 pairs that the check
of 17 December found wrong or unsure; "attack" are different products (or unstated sizes)
offered under one barcode; "control" are one product written two ways.
"""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

import pytest

from crossprice.identity import CONFLICT, NO_SIZE, SAME, Listing, check, same_size
from crossprice.identity import read as read_name

FIXTURE = Path(__file__).parent / "fixtures" / "name-check.csv"
CASES = list(csv.DictReader(FIXTURE.open(encoding="utf-8", newline="")))


def listing(case: dict[str, str], side: str) -> Listing:
    options = tuple(o for o in case[f"options_{side}"].split(" / ") if o)
    return Listing(case["brand"], case[f"title_{side}"], options)


def test_the_fixture_covers_every_kind_of_difference() -> None:
    assert Counter(c["group"] for c in CASES) == {"live": 7, "attack": 40, "control": 10}
    kinds = {c["differs"] for c in CASES if c["group"] == "attack"}
    assert kinds == {"type words", "strength", "size", "pack", "shade"}
    live = Counter(c["expected"] for c in CASES if c["group"] == "live")
    assert live == {CONFLICT: 1, NO_SIZE: 6}


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_names_under_one_barcode(case: dict[str, str]) -> None:
    a, b = listing(case, "a"), listing(case, "b")
    for x, y in ((a, b), (b, a)):  # the order of the two stores never matters
        assert check(x, y).verdict == case["expected"], check(x, y).reason


@pytest.mark.parametrize(
    "case", [c for c in CASES if c["group"] != "control"], ids=lambda c: c["id"]
)
def test_names_alone_never_accept_an_attack(case: dict[str, str]) -> None:
    assert not check(listing(case, "a"), listing(case, "b"), "name").ok


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("K11 R2R Balanced Desktop DAC/Amp", "K11 Balanced Desktop DAC/Amp"),
        ("Hugo TT 2 DAC Headphone Amp", "Hugo 2 DAC Headphone Amp"),
        ("Mojo 2 and Poly Leather Case", "Mojo 2 Leather Case"),
        ("HD800 Headphones", "HD800S Headphones"),
        ("CP100 Eartips", "CP100+ Eartips"),
        ("Vitamin C Serum", "Vitamin E Serum"),
        ("Cable USB-C to USB-A", "Cable USB-A to USB-C"),
        ("Hugo M Scaler", "Hugo M Scaler (Open Box)"),
        ("Hugo M Scaler", "Hugo M Scaler Protection Plan"),
        ("HF3 Headphones", "HF3 Headphones with Mic"),
    ],
)
def test_names_alone_refuse_a_difference_in_one_word(a: str, b: str) -> None:
    assert not check(Listing("Acme", a), Listing("Acme", b), "name").ok
    assert not check(Listing("Acme", b), Listing("Acme", a), "name").ok


def test_a_part_number_in_one_name_only_is_no_difference_under_equal_identifiers() -> None:
    a = Listing("Audio-Technica", "Premium Disc Stabilizer AT628A", sku="AT628A")
    b = Listing("Audio-Technica", "Premium Disc Stabilizer", sku="AT628A")
    assert check(a, b).ok
    other = Listing("Audio-Technica", "Premium Disc Stabilizer", sku="AT618A")
    assert not check(a, other, "name").ok


def test_other_brands_never_agree() -> None:
    assert check(Listing("Kosas", "Lip Oil"), Listing("Ilia", "Lip Oil")).verdict == CONFLICT
    assert check(Listing("RMS", "Lip Oil"), Listing("RMS Beauty", "Lip Oil")).verdict == SAME


def test_sizes_are_equal_up_to_rounding() -> None:
    def size(text: str) -> object:
        (one,) = read_name(f"Cream {text}", (), ("Acme",)).sizes
        return one

    def same(a: str, b: str) -> bool | None:
        return same_size(size(a), size(b))  # type: ignore[arg-type]

    assert same("1.7 oz", "50 ml")
    assert same("4 fl oz", "118 ml")
    assert same("1 L", "1000ml")
    assert not same("1.7 oz", "30 ml")
    assert not same("9.6 oz", "9.2 oz")
    assert same("30 ml", "2 cups") is None
