"""What the chains' names say (crossprice.products). Names as the price files write them."""

from __future__ import annotations

import pytest

from crossprice.products import (
    BEAUTY,
    CARE,
    HOME,
    contradiction,
    kind,
    left_out,
    one_kind,
    outside_brands,
    read,
    shown_name,
)


@pytest.mark.parametrize(
    ("name", "expected", "group"),
    [
        ("ELSEVE ŠAMPON COLOR VIVE UV-FILTER250ML", "Shampoo", CARE),
        ("Head&Shoulders šam.za kosu menth. 250ml", "Shampoo", CARE),
        ("GOT2B SUHI ŠAMPON EXTRA VOLUME 200ML", "Dry shampoo", CARE),
        ("OM ORNEL YELLOW 4 L", "Fabric softener", HOME),
        ("DET ARIEL MSPRING 4.4kg=80PR", "Laundry detergent", HOME),
        ("Jar deterdžent za suđe,limun 450 ml", "Dish soap", HOME),
        ("JAR TABL.STR.PR. PLATINUM 96KOM", "Dishwasher tablets", HOME),
        ("Finish sol za perilicu posuđa 1,5 kg", "Dishwasher salt", HOME),
        ("RIMMEL LASTING FINISH OLOVKA ZA USNE 705", "Lip liner", BEAUTY),
        ("CATRICE IT'S EASY BLACK TUŠ 010", "Eyeliner", BEAUTY),
        ("GEL TUŠ NIVEA BC ENERGY M 250ML", "Shower gel", CARE),
        ("MAYBELLINE LASTING D.OLOVKA ZA OČI BROWN", "Eyeliner", BEAUTY),
        ("ESSENCE MICRO PRECISE OLOV.OBRV01", "Eyebrow product", BEAUTY),
        ("Garnier micelarna voda s.ruž.vodom 400ml", "Make-up remover", BEAUTY),
        ("BOURJOIS VELVET RUŽ ZA USNE INK 17", "Lipstick", BEAUTY),
        ("Nivea Losion posl.brij. Sens.m. 100ml", "After-shave", CARE),
        ("ZP COLG MAX WHITE CHARCOAL 75ml", "Toothpaste", CARE),
        ("TP VIOLETA KAMILICA 16/1 3SL", "Toilet paper", HOME),
        ("Violeta vlažni toal.papir s nevenom 60/1", "Wet toilet paper", CARE),
        ("GUCCI BLOOM EDP 30ML", "Perfume", BEAUTY),
        ("LA RIVE BODY MIST CRAZY IN LOVE 200ML", "Body mist", BEAUTY),
        ("KEUNE HIDROGEN 6%", "Hair developer", CARE),
        ("TETA VIOLETA PAP.RUČNICI U KUTIJI 80 KOM", "Kitchen roll", HOME),
    ],
)
def test_the_kind_of_product(name: str, expected: str, group: str) -> None:
    found = kind(name)
    assert found is not None
    assert (found.name, found.group) == (expected, group)


@pytest.mark.parametrize("name", ["LEGO 60491 CITY", "BUBAMARA", "OLIVAL AMINO PJENA 100ML", ""])
def test_a_name_that_no_rule_knows_is_never_guessed(name: str) -> None:
    assert kind(name) is None


@pytest.mark.parametrize(
    "name",
    [
        "Šimić viljamovka LIKER 38% 0,7 l",
        "DUREX EXTRA SAFE 3 KOM",
        "WHISKAS SM PILET 1.4KG",
        "BILJEŽNICA A5 CRTE 52L LAK",
        "LOPTA FI 220 FIFA WC 2026",
        "AUTAN SPREJ KRPELJ REPELENT 100ml",
        "OLIVAL GWP PROFESSIONAL AMINO GEL 50 ml",
        "Dove Men Poklon paket Extra Fresh",
        "NESTLE NAN COMFORTIS 1 800G",
    ],
)
def test_what_is_left_out(name: str) -> None:
    assert left_out([name])


def test_the_category_of_a_chain_decides() -> None:
    assert not left_out(["Nivea krema 150 ml"], ["KOZMETIKA"])
    assert left_out(["Nivea krema 150 ml"], ["HRANA"])
    assert left_out(["Nivea krema 150 ml"], [""])  # its file has categories, this one has none


def test_a_brand_sold_mostly_outside_our_groups() -> None:
    rows = [("Podravka", "HRANA")] * 9 + [("Podravka", "KOZMETIKA")] + [("Nivea", "KOZMETIKA")] * 9
    assert outside_brands(rows) == {"podravka"}
    assert outside_brands([("Rare", "HRANA")] * 4) == frozenset()  # too few to say


def test_amounts_packs_and_washes() -> None:
    assert read("Violeta omekšivač paradise 0,9 l").amounts == {"ml": {900.0}}
    assert read("COLGATE 2X75ML").amounts == {"ml": {150.0}}
    assert read("GILLETTE PJENA ZA BRIJ.SENSIT.250+50ML").amounts == {"ml": {300.0}}
    assert read("Nivea Gel za tuš.cool kick m.250ml_OC").amounts == {"ml": {250.0}}
    assert read("PAMPERS VLAŽNE MARAMICE 4X80").pieces == {320}
    assert read("Gillette Patrone jednokratne Mach 3 12/1").pieces == {12}
    assert read("DET PERSIL GEL COLOR 5.85 L=130PR").washes == {130}
    assert read("SENSODYNE PRONAMEL KIDS 2 - 6 g. 2 x 50 ml").amounts == {"ml": {100.0}}


@pytest.mark.parametrize(
    ("names", "reason"),
    [
        (["BOURJOIS MIX PUDER U KAM.01", "BOURJOIS HEALTHY MIX PUDER U KAMENU 002"], "shade"),
        (["WEISSER RIESE GEL 2.25L", "WEISSER RIESE GEL ZA RUBLJE 2,5 L"], "size"),
        (["LIKVI KAPSULE ZA SUĐE 22/1", "LIKVI KAPSULE ZA SUĐE 67 KOM"], "pack"),
        (["LABELLO SUN PROTECT SPF50 4,8G", "LABELLO SUN PROTECT SF30 4.8g"], "strength"),
        (["CHANEL CHANCE EDT 50ML", "CHANEL CHANCE EDP 50 ml"], "strength"),
        (["KEUNE HIDROGEN 6%", "KEUNE HIDROGEN 9%"], "strength"),
        (["CATRICE GEL AFFAIR LAK ZA NOKTE 048", "CATRICE LAK ZA NOKTE 48 *BD"], ""),
        (["Violeta omekšivač 0,9 l", "VIOLETA OMEKŠIVAČ 900ML", "OMEKŠIVAČ VIOLETA"], ""),
        (["COSRX KREMA 100ML", "COSRX CREAM 100 g"], ""),  # ml and g are not compared
        (["GARNIER OLIA BOJA ZA KOSU 7.40", "GARNIER OLIA 7,40"], ""),
    ],
)  # fmt: skip
def test_names_that_contradict_each_other(names: list[str], reason: str) -> None:
    said = [read(n) for n in names]
    found, apart = one_kind(said)
    assert not apart
    assert found is not None
    assert contradiction(said, found) == reason


def test_two_exact_kinds_are_a_contradiction_and_a_wide_word_gives_way() -> None:
    eyes_and_lips = [read("EVELINE GEL OLOVKA ZA USNE 01"), read("Eveline Gel olovka za oči 01")]
    assert one_kind(eyes_and_lips) == (None, True)
    found, apart = one_kind([read("ATRIX ZAŠTITNA KREMA 100 ml"), read("KREMA ZA RUKE 100ML")])
    assert (found and found.name, apart) == ("Hand cream", False)
    assert one_kind([read("NEKA KREMA"), read("NEKA KREMA")]) == (None, False)  # says too little


@pytest.mark.parametrize(
    ("names", "shown"),
    [
        (["ESSENCE JUICY BOMB SJAJILO ZA USNE 102", "Essence Sjaj.za usne 102 14ml"],
         "Lip gloss, 14 ml, shade 102"),
        (["MAX FACTOR 2000 CALORIE SJAJILO 105", "MAX FACTOR 2000 CAL SJAJILO 105"],
         "Lip gloss, shade 105"),
        (["PREFERENCE BOJA ZA KOSU 9L ULTRA", "Loreal Boja za kosu Prefer. Bl."], "Hair dye"),
        (["PALETTE ICC 7-1 HLADNA", "Palette Boja za kosu ICC 7-1"], "Hair dye, shade 7.1"),
        (["Bref Osvjež.za WC Pa Pine 4x50g", "WC BREF PINE 4X50g"], "Toilet cleaner, 4 x 50 g"),
        (["SOMAT GOLD TABLETE 120/1", "SOMAT GOLD 120TAB"], "Dishwasher tablets, 120 pieces"),
    ],
)  # fmt: skip
def test_the_name_on_the_page_has_no_brand(names: list[str], shown: str) -> None:
    said = [read(n) for n in names]
    found, _ = one_kind(said)
    assert found is not None
    assert shown_name(said, found) == shown
