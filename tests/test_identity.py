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

from crossprice.identity import CONFLICT, NO_SIZE, SAME, Evidence, Listing, check, same_size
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


# What a fresh reviewer got past the first version of the check, under an equal barcode.
GOT_THROUGH = [
    # the state of the thing
    ("Hugo M Scaler", "", "Hugo M Scaler (Scratch & Dent)", ""),
    ("Hugo M Scaler", "", "Hugo M Scaler (Ex-Display)", ""),
    ("Hugo M Scaler", "", "Hugo M Scaler (Customer Return)", ""),
    ("Hugo M Scaler", "", "Hugo M Scaler (OB)", ""),
    ("Hugo M Scaler", "", "Hugo M Scaler - Grade B", ""),
    ("Hugo M Scaler", "", "Hugo M Scaler - Trade-In", ""),
    ("Hugo M Scaler", "", "Hugo M Scaler (As-Is)", ""),
    # properties that exclude each other
    ("QuietComfort Ultra Earbuds", "", "QuietComfort Ultra Headphones", ""),
    ("Momentum 2.0 On-Ear Headphones", "", "Momentum 2.0 Over-Ear Headphones", ""),
    ("AEON 2 Open Headphones", "", "AEON 2 Closed Headphones", ""),
    ("Neon 4 Universal In-Ear Monitor", "", "Neon 4 Custom In-Ear Monitor", ""),
    ("ATH-M50x Wired Headphones", "", "ATH-M50x Wireless Headphones", ""),
    ("Silver Dragon Headphone Adapter Cable", "", "Silver Dragon IEM Adapter Cable", ""),
    # roman numerals
    ("Sonetto III G2 Speakers", "", "Sonetto VIII G2 Speakers", ""),
    ("Vital Skin Foundation Stick", "Atelier II", "Vital Skin Foundation Stick", "Atelier VII"),
    # a shade, a size or a scent with one word more
    ("Cheek To Chic", "Pillow Talk", "Cheek To Chic", "Pillow Talk Deep"),
    ("Tinted Brow Gel", "Blonde", "Tinted Brow Gel", "Dark Blonde"),
    ("Merino 150 Tee", "Black (Large)", "Merino 150 Tee", "Black (Medium)"),
    ("Silk Pillowcase", "Full", "Silk Pillowcase", "Queen"),
    ("Special 20 Harmonica", "F", "Special 20 Harmonica", "F#"),
    ("Lip Suede Matte Lipstick", "Marina", "Lip Suede Matte Lipstick", "Marine"),
    # a part, an accessory or another model of the line
    ("Shower Filter", "", "Shower Filter Replacement", ""),
    ("Baies Hourglass Diffuser", "", "Baies Hourglass Diffuser with Stand", ""),
    ("Encore Grinder", "", "Encore ESP Grinder", ""),
    ("HE1000se Headphones", "", "Susvara Unveiled Headphones", ""),
    ("99 Classics Headphones", "Walnut", "99 Classics Headphones", "Walnut (with balanced cable)"),
    # plugs, lengths and the order of things
    ("4.4mm Male to 2.5mm Female Adapter", "", "2.5mm Male to 4.4mm Female Adapter", ""),
    ("Female RCA to Male XLR Adapters", "", "Male RCA to Female XLR Adapters", ""),
    ("Silver Upgrade Cable 1.3m", "4.4mm", "Silver Upgrade Cable 3m", "4.4mm"),
    ("Silver Upgrade Cable 10 ft", '1/4"', "Silver Upgrade Cable 25 ft", '1/4"'),
    ("ECO MKII Power Supply", "24V", "ECO MKII Power Supply", "24V (Clearaudio Ovation)"),
    (
        "Performance DC AiR Turntable",
        "Black/Silver",
        "Performance DC AiR Turntable",
        "Silver/Black",
    ),
    ("Stretch Zion Pant II", "34 / 32", "Stretch Zion Pant II", "32 / 34"),
]


@pytest.mark.parametrize(("title_a", "option_a", "title_b", "option_b"), GOT_THROUGH)
@pytest.mark.parametrize("evidence", ["identifier", "name"])
def test_what_the_first_version_let_through(
    title_a: str, option_a: str, title_b: str, option_b: str, evidence: Evidence
) -> None:
    a = Listing("Acme", title_a, (option_a,) if option_a else ())
    b = Listing("Acme", title_b, (option_b,) if option_b else ())
    assert check(a, b, evidence).verdict == CONFLICT
    assert check(b, a, evidence).verdict == CONFLICT


def test_a_part_number_can_state_the_condition() -> None:
    new = Listing("Focal", "Hadenys Headphones", sku="FOC-HADENYS")
    opened = Listing("Focal", "Hadenys Headphones", sku="FOC-HADENYS-OB")
    assert check(new, opened).verdict == CONFLICT


def test_only_known_describing_words_may_stand_in_one_name_alone() -> None:
    def said(other: str) -> str:
        return check(Listing("Acme", "Rice Barrier Cream"), Listing("Acme", other)).verdict

    assert said("Rice Barrier Hydrating Cream") == SAME
    assert said("Rice Barrier Zanzibar Cream") == CONFLICT  # nobody told us what it means


@pytest.mark.parametrize(("a", "b"), [("Dr. Jart+", "Dr. Barbara Sturm"), ("La Mer", "La Prairie")])
def test_brands_that_share_a_title_are_two_brands(a: str, b: str) -> None:
    assert check(Listing(a, "Hydrating Serum"), Listing(b, "Hydrating Serum")).verdict == CONFLICT


def test_a_listing_without_a_name_is_never_compared() -> None:
    assert check(Listing("", ""), Listing("Kosas", "Lip Oil")).verdict == CONFLICT


# Pairs that one store sells side by side as two products, met in F3's own catalogs.
@pytest.mark.parametrize(
    ("a", "option_a", "b", "option_b"),
    [
        ("GO blu Bluetooth DAC/Amp", "", "GO blu Air Bluetooth DAC/Amp", ""),
        ("EVO 300 Tube Integrated Amp", "Black", "EVO 300 Hybrid Tube Integrated Amp", "Black"),
        (
            "Envy Headphone Amplifier",
            "Walnut / Standard",
            "Envy Headphone Amplifier",
            "Walnut / Performance",
        ),
        ("JOAL Planar Headphone", "Standard", "JOAL Planar Headphone", "Complete"),
        (
            "Performance DC AiR Turntable",
            "Tracer (Black)",
            "Performance DC AiR Turntable",
            "Tracer (Silver)",
        ),
        ("Smart Phono V2 Phonostage", "", "Smart Phono V2 Phonostage with Headphone Amp", ""),
        ("Momentum 5 Wireless Over-Ear Headphones", "", "Momentum 5 True Wireless Earphones", ""),
        ("Cadmus Cable", "MMCX", "Cadmus Cable", "2-Pin"),
        ("ME600", "", "TINO", "Shanling TINO"),
        ("Reedle Shot 100", "", "Collagen Reedle Shot 100", ""),
        ("Nectifirm (1.7 oz)", "", "Nectifirm ADVANCED (1.7 oz)", ""),
        ("Baccarat Rouge 540", "", "Baccarat Rouge 540 Body Oil", ""),
    ],
)
def test_two_products_of_one_store_are_never_one(
    a: str, option_a: str, b: str, option_b: str
) -> None:
    x = Listing("Acme", a, tuple(o for o in option_a.split(" / ") if o))
    y = Listing("Acme", b, tuple(o for o in option_b.split(" / ") if o))
    assert check(x, y).verdict == CONFLICT
    assert check(y, x).verdict == CONFLICT
