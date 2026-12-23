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
EVIDENCE: tuple[Evidence, Evidence] = ("identifier", "name")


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


def test_praise_that_also_names_the_better_of_two_products() -> None:
    """One store sells a cable and its better sister, "Premium", under two numbers."""
    a, b = Listing("Acme", "Heron USB Cable"), Listing("Acme", "Heron Premium USB Cable")
    said = check(a, b)
    assert not said.ok
    assert not said.only  # not even one price answers it
    assert check(a, Listing("Acme", "Luxury Heron USB Cable")).ok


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


# Causes that the truth set found on 23 December 2026 (docs/precision.md): two listings of one
# store that the names called one product. Every name here is invented.
TOLD_APART = [
    # options are picked one by one: how often a word stands there, and in which order
    ("Fan Shirt Bundle", "S / XL / S", "Fan Shirt Bundle", "S / XL / XL"),
    ("Drinkware Set", "Dusty Fern / Pale Moss", "Drinkware Set", "Pale Moss / Dusty Fern"),
    ("Field Chino", '30" / 32"', "Field Chino", '32" / 32"'),
    ("Trail Clog", "Black / 38", "Trail Clog", "Black/Black / 38"),
    ("Duvet Set", "Navy / King / Standard", "Duvet Set", "Navy / King / King"),
    ("Step Ring", "72mm - 77mm", "Step Ring", "77mm - 82mm"),
    ("Cheek Baton", "Contour / Contour", "Cheek Baton", "Contour / Highlighter"),
    # a telling word that one title says once more
    ("Pro Glass for Fonix 17", "", "Pro Glass for Fonix 17 Pro", ""),
    ("Shield 2 for Pixo", "", "Shield 2 for Pixo 2", ""),
    ("Dora Set - Tan/Gold", "", "Dora Tan Set - Tan/Gold", ""),
    ("Filter Sets", "High", "Filter Sets Set", "High"),
    ("Cat and Dog Print - Ruffle Tee Cat", "", "Cat and Dog Print - Ruffle Tee Dog", ""),
    # small words and marks that are part of a name
    ("Breakfast Tea Gift Box", "", "New Breakfast Tea Gift Box", ""),
    ("CVX Aura", "CVX Aura", "CVX Aura", "CVX Aura New"),
    ("Cord Toggle", "Pre Loaded", "Cord Toggle", "Non Pre Loaded"),
    ("Tonearm Cable", "1 m", "Tonearm Cable +", "1 m"),
    ("Hydra Mist\u2122", "", "Hydra Mist\u2122+", ""),
    ("Dusk Sling 4", "Navy", "Dusk Sling 4+", "Navy"),
    ("Starter Case 5", "", "Starter Case 5+ - Pre-Order", ""),
    ("Cellular Mist (1 oz)", "", "Cellular + Mist (1 oz)", ""),
    ("Elk Ridge 20\u00b0 Quilt", "", "Elk Ridge -20\u00b0 Quilt", ""),
    ("2 Year Repair under $3,000", "", "3 Year Repair under $2,000", ""),
    ("Rose Necklace", "Silver", "Rose Necklace", "Silver Set 2"),
    ("Desk Top", '60" x 24"', "Desk Top", '60" x 30"'),
    ('Cloth Tape 0.25" x 36 Yards', "36 Yards", 'Cloth Tape 0.75" x 36 Yards', "36 Yards"),
    ("Interconnect for 5/16 in Lugs", "12In 4AWG", "Interconnect for 5/16 in Lugs", "16In 4AWG"),
    # what an option leaves out, adds or counts
    ("Solar Kit", "None", "Solar Kit", "Add Marlow Hub"),
    ("Robot Class Pack", "Class Pack (16 robots)", "Robot Class Pack", "Class Pack (12 robots)"),
    ("Fire Pit", "Fire Pit", "Fire Pit", "Fire Pit (+ Extra Mesh)"),
    ("Tank Shirt", "Large (Gold-Annual)", "Tank Shirt", "Large (Gold-Tetra)"),
    ("Toe Sock", "Small (4.5-7.5M, 6-9W)", "Toe Sock", "Small (4.5-9.5M, 6-9W)"),
    # custom fit, finish, and what an accessory fits
    ("Vesper II (Custom Design) IEM", "", "Vesper II (Default Design) IEM", ""),
    ("Indigo Backpack in Onyx", "", "Indigo Backpack in Onyx Satin", ""),
    ("Bronze Heron IEM Adapter Cable", "", "Bronze Heron Headphone Adapter Cable", ""),
    ("Eyemaxing Bundle, Universal", "", "Eyemaxing Bundle, Blue", ""),
    # the state of the thing
    ("Hadley Amp (Open Box)", "", "Hadley Amp (Open Box, Refurbished)", ""),
    ("Hadley Amp", "", "Hadley Amp - Display Unit", ""),
    ("Hadley Amp", "Black", "Hadley Amp (Brand New, box damaged)", "Black"),
    ("Hadley Amp", "Black", "Hadley Amp", "Black / Factory Defect"),
]


@pytest.mark.parametrize(("title_a", "option_a", "title_b", "option_b"), TOLD_APART)
def test_what_the_truth_set_found(title_a: str, option_a: str, title_b: str, option_b: str) -> None:
    a = Listing("Acme", title_a, tuple(o for o in option_a.split(" / ") if o))
    b = Listing("Acme", title_b, tuple(o for o in option_b.split(" / ") if o))
    assert not check(a, b, "name").ok, check(a, b, "name").reason
    assert not check(b, a, "name").ok, check(b, a, "name").reason


# Causes that a fresh reviewer found on 23 December 2026 (D-027): real names of one store, put
# into two stores that sell nothing else of the brand. Every name here is invented.
ATTACKED = [
    # a choice written at the end of a title is an option, whatever the title listed before
    ("20/40 A Charger - 20 A", "", "20/40 A Charger - 40 A", ""),
    ("P30/P30 R2R | Audio Player - P30", "", "P30/P30 R2R | Audio Player - P30 R2R", ""),
    ("Fan Shirt Bundle - S / S / M", "", "Fan Shirt Bundle", "S / M / M"),
    ("L/S Poplin Shirt - Gray (S)", "", "L/S Poplin Shirt - Gray (L)", ""),
    ("Mattress Pad - King", "", "Mattress Pad", "California King"),
    ("Name Train Letters", "A", "Name Train Letters - S", ""),
    ("Two Bags, Tavi - Fine Espresso", "", "Two Bags, Espresso + Tavi - Fine Espresso", ""),
    ("Fluted Pail - Matte White Fluted", "", "Pail - Matte White Fluted", ""),
    # "Standard" is a choice too
    ("T9 | Desktop Amp", "Standard", "T9 | Desktop Amp - Bluetooth", ""),
    ("AB-12 Headphones - Standard", "", "AB-12 Headphones", "Complete"),
    ("Shams Set", "Silver / Standard / King", "Shams Set - Silver / King / King", ""),
    # a word of the title that an option repeats
    ("Tavi - 12 oz / Fine Espresso", "", "Tavi Espresso", "12 oz / Fine Espresso"),
    # the order of words, and where one option ends
    ("Trail Sock (Gray/Black)", "Small", "Trail Sock (Black/Gray)", "Small"),
    ("Name Bundle", "Newborn / 0-3 Months", "Name Bundle", "0-3 Months / Newborn"),
    ("Dora Trio", "Chalk/Black / Chalk / Black", "Dora Trio", "Chalk / Black / Chalk/Black"),
    ("Cheek Baton", "Contour / Contour", "Cheek Baton", "Contour / Highlighter"),
    # marks: a "+" behind a number, or between two words; "also known as" up to the next one
    ("Vesta 16/15 Privacy Glass", "", "Vesta 16+/15+ Privacy Glass", ""),
    ("Cellular Mist - 1 oz", "", "Cellular + Mist (1 oz)", ""),
    ("Ulva (A.K.A. Bulbs) - Large Plant", "", "Ulva (A.K.A. Bulbs) - With Leaves", ""),
    # words that describe elsewhere, and here name another thing
    ("Rooibos", "1 Box", "Caramel Rooibos", "1 Box"),
    ("The Dora Duo", "", "The Dora Duo - Weightless", ""),
    ("Chew Sticks & Rings", "", "Chew Rings", ""),
    ("Magnetic Rower", "", "Water Rower", ""),
    ("Tessa Jr Headphones", "With Tessa Jr Amplifier", "Tessa Jr Headphone Amplifier", ""),
    # a colour in one name only, next to another word of the same choice
    ("Nova II | Zebu 18K", "", "Nova II | Moss Green + Zebu 18K", ""),
    ("Two and a Spare - Zebra", "", "Two and a Spare - Pink Zebra", ""),
    ("Sheet Set", "Charcoal / King", "Sheet Set", "Charcoal / California King"),
    # two conditions of which one is the same
    ("Bravo Subwoofer (Open Box)", "A-Stock", "Bravo Subwoofer (Open Box)", "B-Stock"),
]


@pytest.mark.parametrize(("title_a", "option_a", "title_b", "option_b"), ATTACKED)
@pytest.mark.parametrize("evidence", ["identifier", "name"])
def test_what_a_fresh_reviewer_found(
    title_a: str, option_a: str, title_b: str, option_b: str, evidence: Evidence
) -> None:
    a = Listing("Acme", title_a, tuple(o for o in option_a.split(" / ") if o))
    b = Listing("Acme", title_b, tuple(o for o in option_b.split(" / ") if o))
    for said in (check(a, b, evidence), check(b, a, evidence)):
        assert not said.ok, said.reason
        assert not said.only, said.reason  # and no price or shelf makes them one


@pytest.mark.parametrize(
    ("a", "b"),
    [
        (("Mattress Pad", "California King"), ("Mattress Pad - California King",)),
        (("Fan Shirt Bundle - S / M / M",), ("Fan Shirt Bundle", "S / M / M")),
        (("Tavi Espresso", "12 oz", "Whole Bean"), ("Tavi Espresso - 12 oz / Whole Bean",)),
        (("Vesta 16+/15+ Privacy Glass",), ("Vesta 16 Plus/15 Plus Privacy Glass",)),
        (("Sun Milk SPF 50+ Sunscreen",), ("Sun Milk SPF 50 Sunscreen",)),
        (("Ulva Plant (A.K.A. Magic Bulbs)",), ("Ulva Plant",)),
        (("Tessa Headphones with Amplifier",), ("Tessa Headphones", "With Amplifier")),
        (("Pilot Cap | Leather Cap - Brown",), ("Pilot Leather Cap", "Brown")),
        (("T9 | Desktop Amp", "Standard"), ("T9 | Desktop Amp",)),
    ],
)
@pytest.mark.parametrize("evidence", ["identifier", "name"])
def test_a_choice_in_the_title_is_the_choice_in_the_option(
    a: tuple[str, ...], b: tuple[str, ...], evidence: Evidence
) -> None:
    x, y = Listing("Acme", a[0], a[1:]), Listing("Acme", b[0], b[1:])
    assert check(x, y, evidence).ok, check(x, y, evidence).reason
    assert check(y, x, evidence).ok, check(y, x, evidence).reason


def test_the_brand_hides_no_word_of_the_name() -> None:
    """The maker's name also says "marine", and a size is no abbreviation of its words."""
    maker = "Marlow Marine"
    blue, marine = Listing(maker, "Rowing Cap - Blue"), Listing(maker, "Rowing Cap - Marine Blue")
    xl = Listing("Xavi Lund", "Team Hoodie", ("Moss", "XL"))
    xxl = Listing("Xavi Lund", "moss xxl Xavi Lund Team Hoodie")
    cherry = Listing("Maple Harbor", "Cherry Checkers")
    maple = Listing("Maple Harbor", "Maple Checkers")
    for a, b in ((blue, marine), (xl, xxl), (cherry, maple)):
        for evidence in EVIDENCE:
            assert check(a, b, evidence).verdict == CONFLICT
            assert check(b, a, evidence).verdict == CONFLICT


def test_a_word_of_the_trade_makes_no_two_makers_one() -> None:
    a = Listing("Linden Tea", "Masala Chai", ("4 oz",))
    assert check(a, Listing("Marlow Tea Company", "Masala Chai", ("4 oz",))).verdict == CONFLICT
    assert check(a, Listing("Linden", "Masala Chai", ("4 oz",))).ok


@pytest.mark.parametrize(
    ("title", "a", "b"),
    [
        ("Mounting Base", "mounting-base-round", "mounting-base-diamond-shaped"),
        ("Crunchy Clusters", "cat-clusters", "dog-clusters"),
        ("Logo Hat", "logo-hat-charcoal", "logo-hat-black"),
        ("Comet SSD", "comet-1342-ssd", "comet-2742-ssd"),
        ("Wireless Mouse", "wireless-mouse-pw", "wireless-mouse-bb"),
    ],
)
def test_two_page_addresses_that_each_say_something(title: str, a: str, b: str) -> None:
    x, y = Listing("Acme", title, address=a), Listing("Acme", title, address=b)
    for evidence in EVIDENCE:
        assert check(x, y, evidence).verdict == CONFLICT
        assert check(y, x, evidence).verdict == CONFLICT


def test_a_page_that_still_has_the_address_of_the_model_before() -> None:
    # "srx-750dj" on the page of the "SRX-550DJ": it counts when the prices differ.
    x, y = (
        Listing("Acme", "SRX-550DJ Headphones", address=f"{code}-headphones")
        for code in ("srx-750dj", "srx-550dj")
    )
    for evidence in EVIDENCE:
        said = check(x, y, evidence)
        assert said.ok
        assert "srx750dj" in said.doubt


@pytest.mark.parametrize(
    ("a", "b"),
    [
        # "(TM)" is "tm" in an address, and the other address has words of its own
        (
            Listing("Acme", "Ready Crew Sock", address="ready-crew-9999-cotton"),
            Listing("Acme", "Ready\u2122 Crew Sock", address="readytm-crew-sock"),
        ),
        # the size in two units beside another option
        (
            Listing("Acme", "Beard Wash", ("Warm Musk", "1 oz")),
            Listing("Acme", "Beard Wash", ("Warm Musk", "30 ml")),
        ),
        # what comes with it ends at the next mark
        (
            Listing("Acme", "Combo Cable - Balanced XLR with Single-ended Adapter"),
            Listing("Acme", "Balanced XLR with Single-ended Adapter - Combo Cable"),
        ),
        # brackets in brackets, and a dash in the option
        (
            Listing("Acme", "Filter Set", ("High (20dB)",)),
            Listing("Acme", "Filter Set (High (20dB))"),
        ),
        (
            Listing("Acme", "Shoe Inserts", ("Kit for 9 pairs - Mixed (S, M, L)",)),
            Listing("Acme", "Shoe Inserts (Kit for 9 pairs - Mixed (S, M, L))"),
        ),
        # a badge behind the option
        (Listing("Acme", "Cam Buckle", ('1"',)), Listing("Acme", 'Cam Buckle - 1" (New)')),
        # "(TM)" behind a count, and before a number
        (
            Listing("Acme", "3-Pair Crew Sock", address="teen-3-pair-crew-sock"),
            Listing("Acme", "3-Pair\u2122 Crew Sock", address="3-pairtm-crew-sock"),
        ),
        (
            Listing("Acme", "Tempo\u21222.0", address="tempo-armband"),
            Listing("Acme", "Acme Tempo\u21222.0", address="acme-tempo-tm2-0"),
        ),
        # "no lilac" is one word to the check, and both addresses have it
        (
            Listing("Acme", "Mist - No. Lilac", address="mist-no-lilac"),
            Listing("Acme", "No. Lilac - Mist", address="no-lilac-mist"),
        ),
        # the brand in one address, and before a name that goes on with "with"
        (
            Listing("Acme9", "Tuck Pack", address="1010cust-tuck-pack"),
            Listing("Acme9", "Acme9 Tuck Pack", address="acme9-tuck-pack"),
        ),
        (
            Listing("Rope & Reel", "Level Up with the Rope Reel Bundle"),
            Listing("Rope & Reel", "Rope & Reel Level Up with the Rope Reel Bundle"),
        ),
        # a choice with a dash in it
        (
            Listing("Acme", "Toddler Sling", ("XS - M",)),
            Listing("Acme", "Toddler Sling - XS - M"),
        ),
        # both names have the "+", and the two words side by side too
        (
            Listing("Acme", "Filter Adapter - 49mm", ("Day Filter + Adapter",)),
            Listing("Acme", "Acme Filter Adapter - 49mm", ("Day Filter + Adapter",)),
        ),
    ],
)
def test_one_product_that_two_stores_write_their_own_way(a: Listing, b: Listing) -> None:
    for evidence in EVIDENCE:
        assert check(a, b, evidence).ok, check(a, b, evidence).reason
        assert check(b, a, evidence).ok, check(b, a, evidence).reason


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("thing", "thing-1"),
        ("thing", "copy-of-other-thing-black"),
        ("acme-thing-headphones", "acme-thing-monitors"),
        ("the-thing-by-acme", "thing-in-ear-headphones"),
        ("h101", "p-4711"),  # each store's own number: nothing about the name
    ],
)
def test_two_page_addresses_of_one_thing(a: str, b: str) -> None:
    x, y = Listing("Acme", "Acme Thing", address=a), Listing("Acme", "Acme Thing", address=b)
    for evidence in EVIDENCE:
        assert check(x, y, evidence).ok, check(x, y, evidence).reason


@pytest.mark.parametrize(
    ("a", "b"),
    [
        # a badge, a part of the thing, a title that repeats itself, a rounded second unit
        (("Aura Lamp",), ("Aura Lamp (New)",)),
        (("Aura Lamp",), ("NEW! Aura Lamp",)),
        (("Aura Lamp with LCD Display",), ("Aura Lamp with LCD Display", "New")),
        (("Green Leather Case for QB6 | Green Case",), ("Green Leather Case for QB6",)),
        (("Heron Cable", "2 m (6 ft)"), ("Heron Cable", "2 m")),
        # stores order their options as they like, and write two as one
        (("Volta Amp", "RK27 Knob", "Satin Silver"), ("Volta Amp", "Satin Silver", "RK27 Knob")),
        (("Heron Cable", "2.5mm Plug", "2 m"), ("Heron Cable", "2 m 2.5mm Plug")),
        (("Glossy Balm", "145 Enchant"), ("Glossy Balm", "Enchant 145")),
        (("Trail Tee", "Black", "Large"), ("Trail Tee", "Large", "Black")),
        # a "+" between words is "and", and "SPF 50+" is written "SPF 50" as well
        (("Salt\u00ae + Pepper Hoodie", "Large"), ("Salt & Pepper Hoodie", "Large")),
        (("Sun Milk SPF 50+",), ("Sun Milk SPF 50",)),
        (("Men's Chukka Suede",), ("Mens Chukka Suede",)),
        # an option written into the title says its words once more, on both sides
        (("Axle Kit", "Kit w/ Large Spacers"), ("Axle Kit (Kit w/ Large Spacers)",)),
        (("003 - Hydrating 3-in-1 Balm",), ("Hydrating 3-in-1 Balm - 003",)),
        (("Leather Earpads for Elite", "Vegan Leather"), ("Elite Earpads", "Vegan Leather")),
        # stores put the brand where they like
        (("Harbor - Acme",), ("Acme Harbor",)),
        (("Harbor | Acme",), ("Harbor",)),
        (("Lid", "Acme Lid - Clear"), ("Lid", "Lid - Clear")),
        # the title names the line that the option belongs to
        (("Concealer Studio", "Studio T1"), ("Concealer", "Studio T1")),
    ],
)
def test_one_product_written_two_ways_is_still_one(a: tuple[str, ...], b: tuple[str, ...]) -> None:
    x, y = Listing("Acme", a[0], a[1:]), Listing("Acme", b[0], b[1:])
    assert check(x, y, "name").verdict == SAME, check(x, y, "name").reason
    assert check(y, x, "name").verdict == SAME, check(y, x, "name").reason


def test_a_brand_is_taken_off_only_in_its_own_word_order() -> None:
    plain, reserve = (
        Listing("Otto Black", "Reserve Balm"),
        Listing("Otto Black", "Black Reserve Balm"),
    )
    assert check(plain, reserve, "name").verdict == CONFLICT
    assert check(plain, Listing("Otto Black", "Otto Black Reserve Balm"), "name").ok
    assert check(
        Listing("Audio-Technica", "AudioTechnica X20"), Listing("Audio-Technica", "X20")
    ).ok
    # An option may be nothing but the brand: coffee ground for the brand's own press.
    ground = Listing("Acme", "Harbor Blend 12 oz", ("Acme",))
    assert not check(ground, Listing("Acme", "Harbor Blend 12 oz", ("Whole Bean",)), "name").ok
    # "HiFi" says nothing about an item, but it is half of this brand.
    rose = Listing("HiFi Coral", "HiFi Coral KC520", ("Black",))
    assert check(rose, Listing("HiFi Coral", "KC520", ("Black",)), "name").ok


def test_a_model_code_in_one_title_only() -> None:
    def says(a: str, b: str, *option: str) -> bool:
        return check(Listing("Acme", a), Listing("Acme", b, option)).ok

    assert says("Kettle", "Kettle DRG75X")  # a store may leave the code out
    assert not says("Pad for KR507", "Pad for KR507/KR707")  # it fits one model more
    assert not says("Hydro Monitor", "Hydro Monitor", "784Cable")  # an option is a choice
    assert not says("Service Fee", "Service Fee Fleet1")


def test_a_condition_can_stand_in_the_part_number_or_the_page_address() -> None:
    def lamp(title: str = "Aura Lamp", sku: str = "AL-20", address: str = "aura-lamp") -> Listing:
        return Listing("Acme", title, sku=sku, address=address)

    for used in (
        lamp(sku="AL-20-OB"),
        lamp(sku="AL-20 OPEN-BOX"),
        lamp(sku="AL-20-OPEN"),
        lamp(sku="OB-AL-20"),
        lamp(address="aura-lamp-open-box"),
        lamp(address="aura-lamp-refurbished-1"),
    ):
        assert check(lamp(), used).verdict == CONFLICT
    # The name wins: stores write "used" for whatever came back.
    boxed = lamp("Aura Lamp (Open Box)", sku="AL-20-USED")
    assert check(boxed, lamp("Aura Lamp - Open Box")).ok
    # An open-back headphone is no open box.
    back = Listing("Acme", "Aura Open Headphones", sku="AURA-OPEN")
    assert check(back, Listing("Acme", "Aura Open Headphones"), "name").ok


def test_the_page_address_speaks_where_both_names_are_silent() -> None:
    def oil(address: str, title: str = "Orange Perfume Oil") -> Listing:
        return Listing("Acme", title, address=address)

    small, large = oil("orange-perfume-oil-6ml"), oil("orange-perfume-oil-30ml")
    bare = oil("orange-perfume-oil")
    assert check(small, large, "name").verdict == CONFLICT
    # What only one address says is a doubt: it counts once the prices differ, or when one store
    # sells both pages (test_match.py).
    assert check(bare, large, "name").doubt == "only one page address states 30ml"
    assert check(bare, oil("orange-perfume-oil-kit"), "name").doubt.endswith('"kit"')
    # Two colours mostly have one price: between names alone that tells at any price.
    black = oil("black-orange-perfume-oil")
    assert check(bare, black, "name").verdict == CONFLICT
    assert check(bare, black).doubt.endswith('"black"')
    assert check(oil("ax-1010-black"), oil("4711-sand"), "name").verdict == CONFLICT
    assert check(bare, oil("orange-perfume-oil"), "name").doubt == ""
    assert check(oil("orange-candle-8-5-oz"), oil("orange-candle-8-oz"), "name").verdict == CONFLICT
    # The name wins over its address: a page keeps the address it was born with.
    stated = oil("orange-perfume-oil-6ml", "Orange Perfume Oil 30 ml")
    assert check(stated, oil("orange-oil", "Orange Perfume Oil 30 ml"), "name").ok
    # Whom it is made for tells at any price, but not on a page copied from another one.
    assert check(bare, oil("womens-orange-perfume-oil"), "name").verdict == CONFLICT
    assert check(bare, oil("copy-of-womens-orange-perfume-oil"), "name").ok


def test_two_page_addresses_can_state_two_models() -> None:
    def hub(address: str, title: str = "6 Port USB 3.0 Hub") -> Listing:
        return Listing("Acme", title, address=address)

    assert check(hub("hb-qd3g"), hub("hb-qad3"), "name").verdict == CONFLICT
    for other in ("6-port-usb-3-0-hub", "hb-qd3g-1", "usb3-hub-4x"):  # no other model there
        assert check(hub("hb-qd3g"), hub(other), "name").ok
    # A mark stands in the address as letters: "J7(TM)" is "j7tm".
    assert check(hub("hub-j7tm", "J7 Hub"), hub("hb-qd3g", "J7 Hub"), "name").ok


def test_two_notes_that_differ_count_under_one_barcode_too() -> None:
    def kit(option: str) -> Listing:
        return Listing("Acme", "Glow Kit", (option,))

    assert check(kit("Pearls (Classic)"), kit("Pearls (Bold)")).verdict == CONFLICT
    assert check(kit("Pearls (Classic)"), kit("Pearls")).ok  # a note may be left out


def test_a_spare_part_is_no_stylus() -> None:
    stylus = Listing("Acme", "Stylus 7QZ")
    assert check(stylus, Listing("Acme", "Replacement Stylus 7QZ")).ok
    assert not check(stylus, Listing("Acme", "Stylus 7QZ Spare Parts")).ok


def test_part_numbers_speak_where_the_names_are_silent() -> None:
    def says(name: str, code_a: str, code_b: str, evidence: Evidence = "name") -> bool:
        a, b = (Listing("Acme", name, sku=code) for code in (code_a, code_b))
        assert check(a, b, evidence).verdict == check(b, a, evidence).verdict
        return check(a, b, evidence).ok

    assert not says("R20 Headphones", "R20", "R20 Wireless")
    assert says("R20 Wireless Headphones", "R20W", "R20 Wireless")  # the names say it already
    # a plug, in one part number or another one in each
    assert not says("Bongo Cable", "BONGO", "BONGO (4.4mm)")
    assert not says("Bongo Cable", "BONGO-3.5", "BONGO (4.4mm)")
    assert not says("Bongo Cable", "BONGO-RCA", "BONGO-XLR")
    assert says("Bongo Cable 4.4mm", "BONGO", "BONGO (4.4mm)")
    # a generation, however it is written
    assert not says("Axon Dac", "AXN", "AXN-II")
    assert says("Axon Dac 2", "AXN", "AXN-II")
    assert says("Axon Dac", "AXN2", "AXN-II")
    # one part number is the other one and a word for the condition
    assert not says("Lander Amp", "Lander", "Lander-OPEN")
    assert not says("Lander Amp", "Lander", "Lander-OPEN", "identifier")
    assert says("Lander Amp (Open Box)", "Lander", "Lander-OPEN")
    assert says("Lander Amp", "LAN-1", "7001-22")  # each store has a number of its own


def _coded(
    name: str, code_a: str, code_b: str, evidence: Evidence = "name", option: str = ""
) -> bool:
    """One name, two part numbers: is it called the same, asked either way?"""
    a, b = (Listing("Acme", name, (option,) if option else (), sku=c) for c in (code_a, code_b))
    assert check(a, b, evidence).verdict == check(b, a, evidence).verdict
    return check(a, b, evidence).ok


@pytest.mark.parametrize(
    "code",
    [
        "AXON-SILVER",
        "Axon Slv",
        "AXON-BLK",
        "AXON (Black)",
        "Axon-MintGlow",
        "axon-padauk",
        "AXON-GRY-OB",
    ],
)
def test_a_finish_that_only_one_part_number_names(code: str) -> None:
    name = "Axon Dac (Open Box)" if code.endswith("OB") else "Axon Dac"
    assert not _coded(name, "AXON", code)
    assert _coded(name, "AXON", code, "identifier")  # one barcode is stronger than that


@pytest.mark.parametrize(
    ("name", "code_a", "code_b", "option"),
    [
        ("Axon Dac", "AXON-SLV", "Axon (Silver)", ""),  # both name it
        ("Axon Dac", "AXON", "AXON-SLV", "Silver"),  # the names name it
        ("Axon Dac", "AXON-SW", "AXON SWHT", "Satin White"),
        ("Axon Dac", "AXON-G", "Axon-BlackGrey", "Gray"),
        ("Axon Dac", "AXON", "AXON-SB", ""),  # two letters are a store's own
        ("Axon Dac", "AXON", "AXON-STANDARD", ""),
        ("Axon Phono Cartridge", "AXON", "axon-catridge", ""),  # a slip of the pen
        ("Axon Series QT Headphones", "AXON-15", "AXN-SEQT", ""),
        ("Axon Restorative Cream", "60401-01", "ACME-QSTC-50327", ""),
        ("Hard Shell Carrying Case", "HX-12", "ACME-FIRMCARRYINGCASE", ""),
    ],
)
def test_a_part_number_that_says_nothing_new(
    name: str, code_a: str, code_b: str, option: str
) -> None:
    assert _coded(name, code_a, code_b, option=option)


def test_two_part_numbers_of_one_maker() -> None:
    assert not _coded("Axon Classic Headphones", "300-AX-4016-00", "300-AX-4017-00")
    assert not _coded("Axon Phono 3", "0724051", "0724057")
    assert not _coded("Axon Player", "7KRT20-AXBL01", "7KRT20-AXBC01", option="Rich Gray")
    assert not _coded("Axon Serum", "5000000906811", "5000000906859")  # two barcodes
    # A shared barcode does not make them one either: one of the three numbers is wrong.
    assert not _coded("Axon Classic Headphones", "300-AX-4016-00", "300-AX-4017-00", "identifier")
    # The numbers of two stores: nothing in common, or only the till that made them.
    assert _coded("Axon Headphones", "508001", "700902")
    assert _coded("Axon Serum", "210000010001", "210000012345")
    # A word of the store, and a letter for a colour that both names state.
    assert _coded("Axon XS (Open Box)", "AXON-XS-USED", "AXON-XS-OPEN")
    assert _coded("Axon R2000 Amplifier", "AX-R2000-B", "AX-R2000-K", option="Black")


def test_two_part_numbers_that_name_two_products_under_one_barcode() -> None:
    """The barcode says one, the part numbers of both stores say two (D-027)."""

    def coded(code_a: str, code_b: str, other: str = "Axon Tote") -> bool:
        a, b = Listing("Acme", "Axon Tote", sku=code_a), Listing("Acme", other, sku=code_b)
        assert check(a, b).verdict == check(b, a).verdict
        return check(a, b).ok

    # each one states its own colour or finish
    assert not coded("AXON-GREEN", "AXON-SAND")
    assert not coded("AX100-GRY-OS", "AX100-PNK-OS")
    # one is the other and a word that only its own name says too
    assert not coded("AXON-TOTE", "AXON-TOTE-KT88", "Axon Tote KT88")
    # only one of them says more, or both say the same
    assert coded("AXON-TOTE", "AXON-TOTE-SAND")
    assert coded("AXON-GRY", "AXON-GREY")
    assert coded("AXON-TOTE", "7001-22")


def test_an_option_is_read_the_way_the_title_spells_it() -> None:
    both = "Y-T01/Y-T01PLUS Cable"
    small, plus = Listing("Acme", both, ("Y-T01",)), Listing("Acme", both, ("Y-T01 PLUS",))
    assert check(small, plus, "name").verdict == CONFLICT
    assert check(plus, Listing("Acme", both, ("Y-T01PLUS",)), "name").ok


def test_high_fidelity_may_be_a_model_of_its_own() -> None:
    a, b = Listing("Acme", "High Fidelity Speaker Stand"), Listing("Acme", "Speaker Stand")
    assert check(a, b, "name").verdict == CONFLICT
    assert check(a, b).ok  # an equal part number says that it is a description


def test_a_title_may_print_the_part_number_that_both_listings_carry() -> None:
    def pads(title: str, *options: str, sku: str = "QPZ-KT1-SK") -> Listing:
        return Listing("Acme", title, options, sku)

    printed = pads("QPZ-KT1-SK Replacement Ear Pads for KT1 Headphones Prime Sheepskin")
    assert check(printed, pads("Earpads for KT1 | Headphone Earpads", "Prime Sheepskin")).ok
    # Only when the other listing has that part number, and only what is no word by itself.
    assert not check(printed, pads("Earpads for KT1", "Prime Sheepskin", sku="QPZ-KT1-HYB")).ok
    black = pads("AX-BLACK Ear Pads for KT1", sku="AX-BLACK")
    assert not check(black, pads("Ear Pads for KT1", "Red", sku="AX-BLACK")).ok


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Earpads for the KR600 Series", "Earpads for the KR600"),
        ("Bathys Cushion Ear Pads", "Bathys Ear Cushions"),
        ("Otis DAC and Pre-Amp", "Otis DAC and Preamplifier"),
        ("BDX3000 Open-Air Headphones", "BDX3000 | Open-Back Dynamic Headphones"),
        ("Nilo 3 | Ultra-Res Desktop DAC", "Nilo 3 Desktop DAC"),
        ("Headphone Adapter | 2.5mm to 4.4mm Adapter", "2.5mm to 4.4mm Headphone Adapter"),
        ("Elisa Double Boiler Espresso Machine", "Elisa Dual-Boiler Espresso Machine"),
        ("Trail Knife w/o Sheath", "Trail Knife without Sheath"),
        ("Trail Knife w/ Sheath", "Trail Knife with Sheath"),
    ],
)
def test_two_spellings_of_one_thing(a: str, b: str) -> None:
    assert check(Listing("Acme", a), Listing("Acme", b), "name").ok


def test_with_and_without_are_two_things() -> None:
    a, b = Listing("Acme", "Trail Knife w/ Sheath"), Listing("Acme", "Trail Knife w/o Sheath")
    assert not check(a, b, "name").ok
    assert not check(a, b).ok


def test_a_direction_and_a_boiler_are_no_spelling() -> None:
    def ok(a: str, b: str, evidence: Evidence) -> bool:
        return check(Listing("Acme", a), Listing("Acme", b), evidence).ok

    assert not ok("Adapter 2.5mm to 4.4mm", "4.4mm to 2.5mm Adapter", "name")
    machines = [f"Nella {kind} Espresso Machine" for kind in ("Dual Boiler", "Heat Exchanger")]
    assert not ok(machines[0], machines[1], "identifier")
    assert ok(machines[1], "Nella Espresso Machine", "identifier")
    one_sided = check(Listing("Acme", machines[0]), Listing("Acme", "Nella Machine"), "name")
    assert one_sided.verdict == CONFLICT
    assert one_sided.only == {"dualboiler"}


def test_a_size_in_one_name_only_is_never_answered_by_the_shelf() -> None:
    a, b = Listing("Acme", "Flagship Night Serum 50 ml"), Listing("Acme", "Night Serum")
    assert check(a, b, "name").verdict == CONFLICT
    assert check(a, b, "name").only == frozenset()
