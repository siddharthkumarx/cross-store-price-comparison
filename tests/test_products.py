"""What the chains' names say (crossprice.products). Names as the price files write them."""

from __future__ import annotations

import pytest

from crossprice.products import (
    BEAUTY,
    CARE,
    HOME,
    Kind,
    Said,
    contradiction,
    kind,
    left_out,
    net_agrees,
    one_kind,
    outside_brands,
    read,
    same_thing,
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
        # D-032: names whose first telling word is not the product.
        ("BECUTAN PUDER ZA DJECU 100 g", "Baby powder", CARE),
        ("PENATEN BABY PUDER 100G", "Baby powder", CARE),
        ("AZZURRA PUDER ZA TIJELO CLASSICO 200 g", "Body powder", CARE),
        ("BALI GENTS PUDER VOLUMIZING STYLING 10 g", "Hair styling", CARE),
        ("MIXA BABY BLAGI MICELARNI ŠAMP.300ML", "Shampoo", CARE),
        ("ŠAMPON MICELARNI SENSITIVE 250ML", "Shampoo", CARE),
        ("%VIOLETA VL.MAR.MAKE UP 60/1", "Make-up wipes", BEAUTY),
        ("Nivea Maramice micelarn.za čiš.lica 25/1", "Make-up wipes", BEAUTY),
        ("Holyplant maram.za skidanje šminke 25kom", "Make-up wipes", BEAUTY),
        ("REAL TECHNIQUES BLUSH BRUSH", "Make-up brush", BEAUTY),
        ("ESSENCE BLUSH & HIGHL. KIST Z.RUMEN.& HIGHL.01", "Make-up brush", BEAUTY),
        ("Neutrogena Krema bez ulja Clear&Def.50ml", "Cream", CARE),
        ("BB P.S.BUBBLE BABE WOMAN EDP 30 ml", "Perfume", BEAUTY),
        ("PAESE HYDROBASE PODLOGA ZA MAKE UP", "Make-up base", BEAUTY),
        ("BIOBAZA HIGH-PROTEIN OBN.MASK.ZA KOSU 150 ml", "Hair mask", CARE),
        ("SANYTOL ZA DEZINFEKCIJU RUBLJA 1L", "Laundry additive", HOME),
        ("DR.BECKMANN SR.ZA UKL.MIRISA RUB.500ML", "Laundry additive", HOME),
        ("NIVEA Q10 DNEV. FLUID PROTIV BORA SPF50", "Face cream", CARE),
        ("Garnier Serum krema SPF25 Vitamin C 50ml", "Serum", CARE),
        ("GARNIER VITAMIN C FLUID SPF 50 40ML", "Sun care", CARE),
        ("ESSENCE ČETKICA ZA KOREKTOR 01", "Make-up brush", BEAUTY),
        ("Afrodita maska za lice karotin reg.2x6ml", "Face mask", CARE),
        ("ESSENCE EYEBROW BRUSH KIST ZA OBRVE 01", "Make-up brush", BEAUTY),
        ("BOURJOIS TUŠ ZA OČI S KISTIĆEM 01", "Eyeliner", BEAUTY),
        ("ESSENCE BROW BRUSH LINER MICROBLADING 01 *BD", "Eyebrow product", BEAUTY),
        ("PAESE PROTECTIVE MIST OVER MAKE UP SPF50", "Sun care", CARE),
        ("DOMESTOS IZBJELJ RUBLJA 750ML 7575", "Laundry bleach", HOME),
        ("ORAL B ZAMJ.GLAVA X-FIL.3D WHITE 4KOM", "Toothbrush heads", CARE),
        ("GLAVA ZAMJ ORAL B ZA EL ČETK CROSS BL 4 KOM", "Toothbrush heads", CARE),
        ("BAD KREMA ZA UČVR.ZUB.PROTEZE REG.2X47G", "Denture care", CARE),
        ("KUPKA FA MYSTIC PASSFLOWER 750 ml", "Bath product", CARE),
        ("Fa Pjena za kupanje Cacao 750ml", "Bath product", CARE),
        ("CUPKO KREMA ZA IZBJELJ. DLAČICA 50+50 ml", "Hair bleach", CARE),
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
        "HH DAILY 15D V2-3 713 MAKEUP",  # tights in the colour "make-up"
        "JADRAN CLASSIC 40 DEN VEL 3",
        "SCHAUMA ŠAMPON 400ML+REGENERATOR 200ML",  # two products in one pack
        "GLISS ŠAMP.250ML + BALZAM 200ML",
        "A.BANDERAS SECRET ABSOL.EDP 100+DEO150ML",
        "LA RIVE HER CHOICE EDP 100ML+SG100ML",
        "GILLETTE FUSION BRIJAČ+FUSION GEL 200ML",
        "SRED SANYTOL VIŠENA 500ml+KUPA 500ml",
    ],
)
def test_what_is_left_out(name: str) -> None:
    assert left_out([name])


def test_more_of_the_same_and_a_plus_in_a_name_are_no_set() -> None:
    assert not left_out(["GILLETTE PJENA ZA BRIJ.SENSIT.250+50ML", "BIOBAZA KREMA 500ML+50ML GRAT"])
    assert not left_out(["ARIEL ZA MRLJE DIAMOND WHITE+COLOR 750ML", "NIVEA SPF50+ LOSION 200ML"])
    assert not left_out(["GILLETTE MACH 3 BRITVICA + 5 PATRONA", "KREMA AGE 45+ DNEVNA 50ML"])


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
    assert read("AFRODITA KAROTIN MASK+MASKA 2*6 ml").amounts == {"ml": {12.0}}
    assert read("Syoss color 4-8 čokol smeđa 50+50+15 ml").amounts == {"ml": {115.0}}


@pytest.mark.parametrize(
    ("name", "ml", "spf"),
    [
        ("NIVEA LOSION ZA SUN PROTECT SPF50+ 100ML", 100, {50}),
        ("AFRODITA SUN KREMA ZA LICE SPF 50+ 50ml", 50, {50}),
        ("LOSION NIV SUN DJ F50+ 200ml", 200, {50}),
        ("SUN KREMA ZA LICE 50+ 50 ML", 50, set()),
        ("LOREAL AGE SPECIALIST DNEV.KREMA 35+ 50  ml", 50, set()),
        ("AQUAFRESH JUNIOR PASTA ZA ZUBE 6+ 50 ml", 50, set()),
    ],
)
def test_a_factor_or_an_age_with_a_plus_is_no_part_of_the_size(
    name: str, ml: float, spf: set[int]
) -> None:
    """ "50+ 100ML" is factor 50 in a bottle of 100, not 150 ml (INC-012)."""
    assert read(name).amounts == {"ml": {float(ml)}}
    assert read(name).spf == spf


@pytest.mark.parametrize(
    ("name", "pieces"),
    [
        ("*GILLETTE JEDNOKR. BRITVICE BLUE3 6+2KOM", {8}),
        ("Gill. Blue2 Plus Jedn.brit.m.10+4kom", {14}),
        ("Wilkinson Britvice Hydro 5 4+1", {5}),
        ("Colgate četkica max white 1+1 econ. pack", {2}),
        ("ČETKICA SIGNAL ESSENTIAL DUOPACK", {2}),
        ("PEL VIOLETA AD MAXI 4+ 56KOM", {56}),  # a nappy of size 4+
        ("PAMPERS PELENE 4+56KOM", {56}),
        ("&VIOLETE PELENE MAXI BOX PRE.JUN.+6 64/1", {64}),
        ("VIOLETA VL.MARAMICE BADEM. MLIJEKOM 5*56/1", {280}),
        ("VL MAR VIOLETA SENS BAD 4+1X56/1", {280}),
        ("GEL TUŠ FA DUO MYPASSFLOW 2X750", {2}),  # two bottles, not 1500 pieces
        ("GILLETTE MACH 3 BRITVICA + 5 PATRONA", set()),
        ("BRIJAČ GILL MACH3+5PATRONA", set()),
    ],
)
def test_a_pack_with_pieces_on_top(name: str, pieces: set[int]) -> None:
    assert read(name).pieces == pieces


def test_three_in_one_is_no_shade() -> None:
    concealers = [read("MASK KOREKTOR 3U1 GLOW 30"), read("MASK KOREKTOR 3U1 GLOW 020")]
    found, _ = one_kind(concealers)
    assert found is not None
    assert contradiction(concealers, found) == "shade"
    same = [read("NYX PUDER 3 U 1 MAT"), read("NYX PUDER U KAMENU 3IN1")]
    assert shown_name(same, one_kind(same)[0] or found) == "Face powder"


def test_the_size_in_a_column_of_the_file() -> None:
    """A name without a size is read together with the file's own net content column."""
    assert contradiction([read("MARKA SERUM", "30 ml"), read("MARKA SERUM 5ML")], _serum()) == (
        "size"
    )
    assert contradiction([read("MARKA SERUM", "30 ml"), read("MARKA SERUM 30ML")], _serum()) == ""
    # The name wins: a column can be wrong ("20,00 l" for 20 ml).
    assert contradiction([read("MARKA SERUM 20ml", "20 l"), read("SERUM 20ML")], _serum()) == ""
    # "0,08 l" is rounded: it can be 75 ml or 80 ml, and it cannot be 100 ml.
    assert contradiction([read("MARKA SERUM", "0,08 l"), read("SERUM 75 ML")], _serum()) == ""
    assert contradiction([read("MARKA SERUM", "0,08 l"), read("SERUM 100 ML")], _serum()) == "size"
    # Two columns are read against each other too; millilitres and grams are not.
    assert contradiction([read("SERUM", "50 ml"), read("SERUM", "30 ml")], _serum()) == "size"
    assert contradiction([read("SERUM", "50 ml"), read("SERUM", "30 g")], _serum()) == ""
    # A size that only a column states is not shown: no name says it.
    assert shown_name([read("MARKA SERUM", "30 ml"), read("SERUM")], _serum()) == "Serum"


def _serum() -> Kind:
    found = kind("MARKA SERUM")
    assert found is not None
    return found


def test_a_size_column_counts_only_when_it_agrees_with_its_own_names() -> None:
    good = [("ŠAMPON 250ML", "250 ml")] * 19 + [("ŠAMPON 400ML", "40 ml")]
    assert net_agrees(good)
    gross = [("ŠAMPON 250ML", "310 ml")] * 10 + [("ŠAMPON 400ML", "400 ml")] * 10
    assert not net_agrees(gross)
    assert net_agrees([("ŠAMPON", "250 ml")])  # nothing speaks against it


def test_the_same_barcode_a_day_later() -> None:
    assert same_thing("MARKA ŠAMPON 250ML", "Marka šampon za kosu 250 ml NOVO")
    assert not same_thing("MARKA ŠAMPON 250ML", "MARKA ŠAMPON 400ML")
    assert not same_thing("MARKA RUŽ ZA USNE 030", "MARKA RUŽ ZA USNE 040")
    assert not same_thing("MARKA ŠAMPON 250ML", "MARKA LAK ZA NOKTE 12")
    assert same_thing("MARKA NEPOZNATO XQ", "MARKA NEPOZNATO")  # nothing speaks against it


def test_an_empty_reading_says_nothing() -> None:
    assert Said() == read("")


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


@pytest.mark.parametrize(
    "name",
    [
        "MADRAC NA NAPUHAVANJE LL 213x86 cm",
        "MARKA SLANI ŠTAPIĆI 95 g",
        "ŠTAPIĆI MARKA KIKIRIKI 110 g",
        "MARKA MESNI ŠTAPIĆ S PURETINOM 12 g",
        "MARKA RIBLJI ŠTAPIĆI 450G",
        "TIARA I ŠTAPIĆ 88528",
        "ČAROBNI ŠTAPIĆ 11X2X25cm",
        "KOSTIM PLAŠT I MASKA UNIV.",
        "PLAŠT I MASKA",
        "MARKA MAKEUP KOFER",
        "MARKA EPILATOR SE7-000",
        "MARKA MD20 TUŠ ZA ISPIRANJE",
        "Marka Oralni tuš 1/1",
        "MARKA TUŠ RUČICA 3 FUNKCIJE",
        "TAMJAN MIRISNI ŠTAPIĆI 20/1",
    ],
)
def test_goods_of_another_kind_are_never_taken_for_ours(name: str) -> None:
    """A snack is no cotton bud, a mattress no lip liner, a shower head no eyeliner."""
    found = kind(name)
    assert left_out([name]) or found is None or found.name == "Air freshener"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("ŠTAPIĆI BIORAZG MARKA NATURE 200/1", "Cotton pads or buds"),
        ("MARKA ŠTAPIĆI HIGIJENSKI PAPIRNATI 200/1", "Cotton pads or buds"),
        ("ŠTAPIĆI LO&LA BABY 200/1 PAP", "Cotton pads or buds"),
        ("MARKA MIRISNI ŠTAPIĆI COTTON F.100ML", "Air freshener"),
        ("PUPA LL VAMP 008 INTENSE RUBY", "Lip liner"),
        ("MARKA TUŠ BLACK 01", "Eyeliner"),
        ("MARKA BABY KR. ZA POD.PELENA NEVEN 75", "Baby care"),
        ("MARKA 75 ml KREMA ZA PELENSKO PODRUČ", "Baby care"),
        ("MARKA PELENE 5 JUNIOR 44/1", "Nappies"),
        ("MARKA LJ.BILJ. RUŽ.VO. SPR 59ML", None),
        ("MARKA SPREJ ZA LICE AL. RUŽ. V. 59 ml", "Face mist"),
        ("SILAN OMEKŠIVAČ SEL BLUE.JASM 540ML/30WL", "Fabric softener"),
    ],
)
def test_words_with_more_than_one_meaning(name: str, expected: str | None) -> None:
    found = kind(name)
    assert (found.name if found else None) == expected


@pytest.mark.parametrize(
    ("names", "reason"),
    [
        # A number that both names share is not the shade when each has another one too.
        (["MARKA 24H POM.OBRV OLO40", "MARKA 24H BOJA ZA OBRVE 20"], "shade"),
        (["MARKA 24H KOREKTOR 10", "MARKA 24H KOREKTOR 20"], "shade"),
        (["MARKA 2000 CALORIE MASKARA 01", "MARKA 2000 CALORIE MASKARA 02"], "shade"),
        (["MARKA LAK ZA NOKTE 7 DANA 101", "MARKA LAK ZA NOKTE 7 DANA 102"], "shade"),
        (["MARKA BOJA ZA KOSU 5.0", "MARKA BOJA ZA KOSU 5.3"], "shade"),
        (["MARKA BOJA ZA KOSU 6-0", "MARKA BOJA ZA KOSU 6-7"], "shade"),
        (["MARKA BOJA ZA KOSU 1-0", "MARKA BOJA ZA KOSU 10-1"], "shade"),
        (["MARKA BOJA ZA KOSU 8.0", "MARKA BOJA ZA KOSU 8"], ""),
        (["MARKA BOJA ZA KOSU 7-1", "Marka Boja za kosu ICC 7-1"], ""),
        (["MARKA PUDER 3U1 C.BEIGE 33", "MARKA PUDER 3U1 BEIGE"], ""),
        (["MARKA BOJA COLOR ZA KOSU 4-1", "BOJA MARKA ZA KOSU 4/1", "Boja za kosu 4_1"], ""),
        # A tone in words, where both names give one.
        (["MARKA GEL ZA OBRVE MED.BROWN", "MARKA GEL ZA OBRVE SV.SMEĐA"], "shade"),
        (["MARKA BOJA ZA KOSU TAMNO SMEĐA", "MARKA BOJA ZA KOSU SVIJETLO SMEĐA"], "shade"),
        (["MARKA BOJA ZA KOSU SVIJETLO SMEĐA", "MARKA BOJA ZA KOSU LIGHT BROWN"], ""),
        # More than one piece, in the other ways shops write it.
        (["MARKA ŠAMPON 400ML X2", "MARKA ŠAMPON 400ML"], "size"),
        (["MARKA ŠAMPON 400ML*2", "MARKA ŠAMPON 400ML"], "size"),
        (["MARKA SAPUN 90G X 4", "MARKA SAPUN 90G"], "size"),
        (["MARKA SAPUN 90G 3 ZA 2", "MARKA SAPUN 90G"], "pack"),
        (["MARKA ŠAMPON 400ML 1+1 GRATIS", "MARKA ŠAMPON 400ML"], "pack"),
        (["MARKA ŠAMPON 400ML DUO PACK", "MARKA ŠAMPON 400ML"], "pack"),
        (["MARKA ŠAMPON 400ML DUO PACK", "MARKA ŠAMPON 2X400ML"], ""),
        (["WC MARKA PINE DUOPACK 2X50G", "MARKA 2X50G WC PINE"], ""),
        (["MARKA BOJA ZA KOSU N2 TAMNO SMEĐA 3-0", "BOJA MARKA ZA KOSU N2 0057"], ""),
        (["MARKA PELENE JUN. PLUS 6,48KOM", "MARKA PELENE JUNIOR 6 16+kg 48/1"], ""),
        (["MARKA TOALETNI PAPIR 8 ROLA", "MARKA TOALETNI PAPIR 16 ROLA"], "pack"),
        (["MARKA PELENE 4 MAXI 44/1", "MARKA PELENE 5 JUNIOR 44/1"], "size"),
        (["MARKA PELENE 6 JUNIOR 44/1", "Marka Pelene v6 16kg+ 44/1"], ""),
        (["MARKA LOSION SUN FAKTOR 30 200ML", "MARKA LOSION SUN FAKTOR 50 200ML"], "strength"),
        (["MARKA ŠAMPON 1.500 ML", "MARKA ŠAMPON 1,5 L"], ""),
        # Grams and millilitres are near each other for what is sold here, never 3 to 1.
        (["MARKA ODSTRANJIVAČ KAMENCA 75G", "MARKA ODSTRANJIVAČ KAMENCA 250 ml"], "size"),
    ],
)  # fmt: skip
def test_names_that_hide_a_difference(names: list[str], reason: str) -> None:
    said = [read(n) for n in names]
    found, apart = one_kind(said)
    assert not apart
    assert found is not None
    assert contradiction(said, found) == reason


def _judged(pairs: list[tuple[str, str]]) -> tuple[str, str]:
    said = [read(n, net) for n, net in pairs]
    found, _ = one_kind(said)
    assert found is not None
    return contradiction(said, found), shown_name(said, found)


def test_a_size_column_never_throws_make_up_out() -> None:
    """One chain writes the weight with the packaging for make-up: 32 ml of mascara. The
    products are the same; the size that a column speaks against is not shown."""
    pairs = [("MARKA MASKARA 01", "12 ml"), ("Marka Maskara 01 32 ML", "")]
    assert _judged(pairs) == ("", "Mascara, shade 1")
    assert _judged([("MARKA SERUM30", "30 ml"), ("MARKA SERUM 50 ml", "")])[0] == "size"


@pytest.mark.parametrize(
    ("names", "shown"),
    [
        (["MARKA BOJA ZA KOSU 4-1", "BOJA MARKA ZA KOSU 4/1", "Marka Boja za kosu 4_1"],
         "Hair dye, shade 4.1"),
        (["RUČNIK MARKA PAP. MAXI ROLA 500L 2SL", "Marka Kuhinjski ručnici maxi rola"],
         "Kitchen roll"),
        (["MARKA 3/1 PAPIRNATI RUČNICI", "MARKA PAP. RUČNIK 3X55 l."], "Kitchen roll, 3 pieces"),
        (["MARKA BB KREMA HIDR.50ML 5/1", "Marka Krema BB za lice 50ml"], "Foundation, 50 ml"),
        (["MARKA TOALETNI PAPIR 8 ROLA", "TP MARKA 8/1"], "Toilet paper, 8 pieces"),
        (["MARKA BRITVICE 3+1", "B_Marka britvice 3+1"], "Razor or blades, 4 pieces"),
        (["MARKA BRITVICE SEN.3+1", "Marka britvice sensitive 3+1"], "Razor or blades, 4 pieces"),
        (["MARKA BOJA ZA KOSU 5.3 G VIRGINIE", "Marka Boja za kosu 5.3"], "Hair dye, shade 5.3"),
        (["MARKA ODSTRANJIVAČ KAMENCA", "ODSTR KAMENCA MARKA 250ml"], "Limescale remover, 250 ml"),
    ],
)  # fmt: skip
def test_a_title_says_what_the_names_say(names: list[str], shown: str) -> None:
    said = [read(n) for n in names]
    found, _ = one_kind(said)
    assert found is not None
    assert contradiction(said, found) == ""
    assert shown_name(said, found) == shown
