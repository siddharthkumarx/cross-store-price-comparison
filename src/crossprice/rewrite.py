"""Real names rewritten, so that the right answer is known (crossprice.truth, parts A3 and A4).

* :func:`changed`: one fact of the name is another one (size, count, strength, shade,
  generation, year, plug, condition, a set, a refill, left or right, men or women, model).
  Two listings that differ like this are two products, or cannot be told to be one.
* :func:`restyled`: the same product written the way another store writes its names (brand
  prefix, capitals, marks, units, where the size or the colour stands, word order, the
  words of the category).

The patterns here are deliberately not those of :mod:`crossprice.identity`: a way of writing
that the matcher does not know must still be tried, or the test would share its blind spots.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from functools import partial
from random import Random

from crossprice.models import OfferRow

_NUM = r"(?:\d+(?:[.,]\d+)?|\.\d+)"
# unit -> (dimension, how many base units one of it is)
_UNIT: dict[str, tuple[str, float]] = {}
for _names, _dim, _factor in (
    ("ml", "vol", 1.0),
    ("cl", "vol", 10.0),
    ("l|liter|liters|litre", "vol", 1000.0),
    ("fl oz|fl. oz.|fl. oz|fl.oz|floz|fluid ounces|fluid oz", "vol", 29.5735),
    ("oz|oz.|ounce|ounces", "vol", 29.5735),
    ("g|gr|gram|grams", "mass", 1.0),
    ("kg", "mass", 1000.0),
    ("lb|lbs|pound|pounds", "mass", 453.592),
    ("mm", "len", 1.0),
    ("cm", "len", 10.0),
    ("m|meter|meters", "len", 1000.0),
    ('in|inch|inches|"', "len", 25.4),
    ("ft|foot|feet|'", "len", 304.8),
    ("gb", "data", 1.0),
    ("mah", "charge", 1.0),
    ("w|watt", "power", 1.0),
    ("cup|cups", "cups", 1.0),
):
    for _name in _names.split("|"):
        _UNIT[_name] = (_dim, _factor)
_UNIT_WORDS = "|".join(re.escape(u) for u in sorted(_UNIT, key=len, reverse=True) if u not in "\"'")
SIZE = re.compile(
    rf"(?<![\w.,/])(?P<n>{_NUM})(?P<gap>[\s-]?)"
    rf"(?P<u>(?!in[\s-]*(?:1|one)\b)(?:{_UNIT_WORDS})(?![\w])|\"|'(?!\w))",  # never "2-in-1"
    re.IGNORECASE,
)
_SIZE_LEFT = re.compile(rf"\d[\s-]?(?:(?:{_UNIT_WORDS})\b|[\"'])", re.IGNORECASE)
_COUNTED = (
    "pack|packs|pk|ct|count|pcs|pieces|piece|sheets|pads|patches|capsules|tablets|softgels|"
    "gummies|sachets|packets|wipes|pairs|bars|pods|bags|rolls|bottles|refills|servings|cans"
)
COUNT = re.compile(
    rf"(?<![\w.,/$])(?P<n>\d+)(?=[\s-]?(?:{_COUNTED})\b)|"
    rf"(?<=pack of )(?P<n2>\d+)\b|(?<=set of )(?P<n3>\d+)\b|(?<=box of )(?P<n4>\d+)\b",
    re.IGNORECASE,
)
STRENGTH = re.compile(
    r"(?P<spf>(?<=\bspf )\d+|(?<=\bspf)\d+)|(?P<pct>(?<![\w.])\d+(?:\.\d+)?)(?=\s?%)|"
    r"(?P<dose>(?<![\w.,])\d+)(?=\s?(?:mg|mcg|iu)\b)",
    re.IGNORECASE,
)
YEAR = re.compile(r"\b20[12]\d\b")
_ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII")
GENERATION = re.compile(
    r"(?P<mk>\b(?:MK|Mk|mk|Mark|V|v|Gen|gen|Ver\.?|Version)[\s.-]?)(?P<n>\d|II|III|IV)\b(?![.%])|"
    r"(?<=[A-Za-z]\s)(?P<roman>II|III|IV)\b|"
    r"(?<=[A-Za-z]\s)(?P<plain>[2-7])(?=$|\s(?!(?:oz|ml|g|in|ft|m|mm|x|pack|pk|ct|pcs|piece|pieces|"
    r"pair|pairs|sheets|way|step|person|cup|cups|lb|lbs|tb|channel|layer|slice|quart|qt|l)\b))|"
    r"\b(?P<nth>\d)(?:st|nd|rd|th)\s[Gg]en"
)
CODE = re.compile(r"\b(?=[A-Za-z]*\d)(?=\d*[A-Za-z])[A-Za-z]{1,6}-?\d{2,5}(?=[A-Za-z]{0,3}\b)")

COLORS = (
    "Black", "White", "Silver", "Gold", "Red", "Blue", "Green", "Pink", "Purple", "Orange",
    "Yellow", "Brown", "Grey", "Navy", "Beige", "Bronze", "Copper", "Walnut", "Olive", "Ivory",
    "Teal", "Charcoal", "Coral", "Tan",
)  # fmt: skip
_COLOR = re.compile(rf"\b(?:{'|'.join(COLORS)}|Gray)\b", re.IGNORECASE)
_NOT_COLOR = re.compile(
    r"\b(?:cream|rose|gold|coral|black|green|white|red|orange|olive|tan)\s+(?:cream|serum|oil|tea|"
    r"water|clay|rice|mud|peel|balm|butter|seed|collagen|edition|dragon|label|snail|bean|clover)",
    re.IGNORECASE,
)
SCENTS = (
    "Vanilla", "Lavender", "Coconut", "Citrus", "Lemon", "Peppermint", "Eucalyptus", "Jasmine",
    "Sandalwood", "Grapefruit", "Chocolate", "Strawberry", "Cinnamon", "Chamomile", "Bergamot",
    "Peanut Butter", "Chicken", "Beef", "Salmon",
)  # fmt: skip
_SCENT = re.compile(rf"\b(?:{'|'.join(SCENTS)})\b", re.IGNORECASE)
MATERIALS = (
    "Cotton", "Linen", "Silk", "Wool", "Leather", "Canvas", "Oak", "Maple", "Titanium",
    "Aluminum", "Ceramic", "Glass", "Bamboo", "Suede",
)  # fmt: skip
_MATERIAL = re.compile(rf"\b(?:{'|'.join(MATERIALS)})\b", re.IGNORECASE)
PLUGS = (
    ("3.5mm", "4.4mm", "2.5mm", "6.3mm", "XLR"),
    ("MMCX", "2-Pin", "A2DC"),
    ("USB-C", "Lightning", "Micro USB", "USB-A"),
    ("RCA", "XLR"),
    ("US Plug", "EU Plug", "UK Plug"),
    ("Coax", "Optical"),
)
CONDITIONS = (
    " (Open Box)", " - Open Box", " - Open-Box", " | Open Box", " OPEN BOX", " (B-Stock)",
    " - B-Stock", " (B Stock)", " - Refurbished", " (Refurbished)", " (Certified Refurbished)",
    " - Factory Refurbished", " - Used", " (Used)", " (Pre-Owned)", " - Pre-Owned", " - Demo",
    " (Demo Unit)", " - Floor Model", " (Blemished)", " - Blem", " (Scratch & Dent)",
    " (Like New)", " - Factory Second", " (Damaged Box)", " - Display Model", " (Returned)",
    " - Factory Defect", " (Imperfect)", " - Second Quality", " (Reconditioned)", " (Renewed)",
)  # fmt: skip
_CONDITION = re.compile(
    r"open[\s-]?box|b[\s-]stock|refurb|\bused\b|owned|\bdemo\b|floor model|blem|dent\b|like new|"
    r"second|damaged|display|return|defect|imperfect|renewed|recondition|\(ob\)",
    re.IGNORECASE,
)
SKU_CONDITIONS = ("-OB", "-OPEN", " (OB)", "-OPENBOX", "-OPEN-BOX", "-USED", "-BSTOCK", "-B-STOCK",
                  "-REFURB", "-DEMO", "-RFB")  # fmt: skip
SETS = (" Set", " Kit", " Duo", " Trio", " Bundle", " Gift Set", " Value Set", " Starter Kit",
        " Collection", " + Travel Case", " Combo")  # fmt: skip
_SET = re.compile(r"\b(?:set|kit|duo|trio|bundle|collection|combo|pair|gift)\b", re.IGNORECASE)
REFILLS = (" Refill", " (Refill)", " - Refill", " Refill Pouch", " Refill Cartridge",
           " Replacement Filter", " Replacement Head", " Replacement Pads", " - Replacement Part",
           " Cover Only", " Lid Only", " Spare Parts", " Replacement Cable")  # fmt: skip
# A cable, strap or cushion is a spare part already.
_REFILL = re.compile(
    r"refill|replacement|spare|\bonly\b|filter|\bparts?\b|cable|strap|sleeve|pouch|"
    r"\b(?:ear)?(?:pads?|tips?|cushions?)\b|\bcases?\b",
    re.IGNORECASE,
)
COUNTS = (" (2 Pack)", " - Pack of 3", " 3-Pack", " (Set of 2)", " - 2 pk", " x 4", " (9 Pack)")
GENERATIONS = (" II", " 2", " MK2", " V2", " MKII", " (2nd Gen)", " Gen 2", " 2.0", " III", " VI")
_NUMBER_OF = {f: "2" for f in COUNTS + GENERATIONS if "2" in f} | {
    " II": "2", " MKII": "2", " III": "3", " - Pack of 3": "3", " 3-Pack": "3", " x 4": "4",
}  # fmt: skip
SIDES = ((" - Left", " - Right"), (" (Left)", " (Right)"), (" Left Side", " Right Side"),
         (" - Left Hand", " - Right Hand"), (" L", " R"))  # fmt: skip
_SIDE = re.compile(r"\b(?:left|right)\b", re.IGNORECASE)
_GENDER = re.compile(
    r"\b(?:women['\u2019]?s?|men['\u2019]?s?|ladies|w['\u2019]s|m['\u2019]s)(?!\w)", re.IGNORECASE
)
MODELS = (" Pro", " Plus", " Max", " Mini", " Lite", " Ultra", " SE", " Air", " S", " X", " Jr",
          " Deluxe", " Limited Edition", " Special Edition", "+", " Signature", " Premium",
          " Classic", " Elite", " Travel Size", " Sample")  # fmt: skip


@dataclass(frozen=True)
class Rewritten:
    """A listing as another store could have written it, and what was done to the name."""

    what: str
    row: OfferRow
    # What the changed name is compared with, when that is not the real one.
    base: OfferRow | None = None


def address(title: str) -> str:
    """The page address a store makes from a title: "Rice Cream, 50 ml" is "rice-cream-50-ml"."""
    return re.sub(r"[^a-z0-9]+", "-", plain(title)).strip("-")[:255] or "product"


def write(row: OfferRow, title: str | None = None, options: Sequence[str] | None = None,
          sku: str | None = None) -> OfferRow:  # fmt: skip
    """The listing with another title, options or part number.

    Another title is another page: its address says what the title says and nothing else.
    """
    new: dict[str, object] = {}
    if title is not None:
        new["product_title"] = " ".join(title.split())
        if new["product_title"] != row.product_title:
            new["handle"] = address(title)
    if options is not None:
        kept = tuple(o for o in options if o)
        new["options"] = kept
        new["variant_title"] = " / ".join(kept)
    if sku is not None:
        new["sku"] = sku
    return row.model_copy(update=new)


def _sub_everywhere(row: OfferRow, change: Callable[[str], str]) -> OfferRow | None:
    title = change(row.product_title)
    options = [change(o) for o in row.options]
    if title == row.product_title and options == list(row.options):
        return None
    return write(row, title, options)


def _value(text: str) -> float:
    if re.fullmatch(r"\d{1,3},\d{3}", text):
        return float(text.replace(",", ""))
    return float(text.replace(",", "."))


def _number(value: float, like: str) -> str:
    """``value`` written like the number it replaces."""
    if "." not in like and value >= 10:
        value = round(value)
    return f"{value:.2f}".rstrip("0").rstrip(".")


def sizes(text: str) -> list[tuple[re.Match[str], str, float]]:
    """Every size in a text: the match, its dimension and its value in base units."""
    out = []
    for m in SIZE.finditer(text):
        dim, factor = _UNIT[" ".join(m["u"].lower().split())]
        out.append((m, dim, _value(m["n"]) * factor))
    return out


def same_size(a: tuple[str, float], b: tuple[str, float]) -> bool:
    """One size in two units ("1.7 oz / 50 ml"), roughly; an ounce may also be a weight."""
    (da, va), (db, vb) = a, b
    if da == db:
        return abs(va - vb) <= 0.06 * max(va, vb)
    if {da, db} == {"vol", "mass"}:
        vol, mass = (va, vb) if da == "vol" else (vb, va)
        return abs(vol / 29.5735 * 28.3495 - mass) <= 0.06 * mass
    return False


def resize(row: OfferRow, factor: float) -> OfferRow | None:
    """The first size named, in every unit and place it stands in, times ``factor``."""
    pieces = [row.product_title, *row.options]
    found = [(m, (dim, value)) for p in pieces for m, dim, value in sizes(p)]
    if not found:
        return None
    picked = [(dim, value) for o in row.options for _, dim, value in sizes(o)]
    first = picked[0] if picked else found[0][1]

    def one(text: str) -> str:
        for m, dim, value in reversed(sizes(text)):
            if same_size(first, (dim, value)):
                new = _number(_value(m["n"]) * factor, m["n"])
                text = text[: m.start("n")] + new + text[m.end("n") :]
        return text

    return _sub_everywhere(row, one)


def _swap_word(
    row: OfferRow, pattern: re.Pattern[str], words: Sequence[str], rnd: Random
) -> OfferRow | None:
    """The first hit of ``pattern`` replaced by another word of the list wherever it stands."""
    whole = " \n ".join([*row.options, row.product_title])  # the option decides
    m = pattern.search(whole)
    if not m or _NOT_COLOR.search(whole):
        return None
    old = m[0]
    new = rnd.choice([w for w in words if w.lower() != old.lower()])

    def one(m: re.Match[str]) -> str:
        return new.upper() if m[0].isupper() else new.lower() if m[0].islower() else new

    same = re.compile(rf"\b{re.escape(old)}\b", re.IGNORECASE)
    return _sub_everywhere(row, lambda t: same.sub(one, t))


def _suffix(row: OfferRow, text: str) -> OfferRow:
    return write(row, row.product_title + text)


_SAID_TWICE = re.compile(r"\b(?:two|2|ii|2nd|pair|duo|twin)\b", re.IGNORECASE)


def _fresh(forms: Sequence[str], whole: str, rnd: Random) -> str:
    """A suffix whose number the name does not carry already."""
    said = {str(int(float(n))) for n in re.findall(r"\d+(?:\.\d+)?", whole)}
    said |= {"2"} if _SAID_TWICE.search(whole) else set()
    return rnd.choice([f for f in forms if _NUMBER_OF.get(f, "") not in said] or forms[-1:])


def changed(row: OfferRow, siblings: Sequence[OfferRow], rnd: Random) -> Iterator[Rewritten]:
    """``row`` with one fact changed, every kind of fact that its name allows, once each.

    ``siblings`` are the other variants of the same product: their options are real shades
    and sizes to change to.
    """
    whole = " ".join([row.product_title, *row.options])
    if new := resize(row, rnd.choice((2.0, 0.5, 1.5, 3.0))):
        yield Rewritten("size", new)
        if left_out := _sub_everywhere(row, lambda t: SIZE.sub("", t)):
            clean = re.sub(r"\(\s*[/,-]?\s*\)|[\s,/(-]+$", "", left_out.product_title)
            options = [o for o in left_out.options if re.search(r"[^\W_]", o)]
            if re.search(r"[^\W\d_]{3}", clean) and not any(
                map(_SIZE_LEFT.search, [clean, *options])
            ):
                yield Rewritten("size left out", write(row, clean, options))
    if COUNT.search(whole):
        times = rnd.choice((2, 3))
        new = _sub_everywhere(row, lambda t: COUNT.sub(lambda m: str(int(m[0]) * times), t))
        if new:
            yield Rewritten("count", new)
    else:
        yield Rewritten("count", _suffix(row, _fresh(COUNTS, whole, rnd)))
    if STRENGTH.search(whole):

        def stronger(m: re.Match[str]) -> str:
            if m["spf"]:
                return "50" if m["spf"] == "30" else "30"
            return _number(_value(m[0]) * 2, m[0])

        new = _sub_everywhere(row, lambda t: STRENGTH.sub(stronger, t))
        if new:
            yield Rewritten("strength", new)
    yield from _changed_options(row, siblings, rnd)
    yield from _changed_generation(row, whole, rnd)
    yield from _changed_plug(row, whole, rnd)
    if not _CONDITION.search(f"{whole} {row.sku}"):
        text = rnd.choice(CONDITIONS)
        yield Rewritten("condition", _suffix(row, text))
        if row.options:
            said = f"{row.options[-1]} / {text.strip(' ()-|')}"
            yield Rewritten("condition", write(row, options=[*row.options[:-1], said]))
        if row.sku:
            sku = row.sku + rnd.choice(SKU_CONDITIONS)
            yield Rewritten("condition in the part number", write(row, sku=sku))
    if not _SET.search(whole):
        yield Rewritten("set or single", _suffix(row, rnd.choice(SETS)))
    if not _REFILL.search(whole):
        yield Rewritten("refill or part", _suffix(row, rnd.choice(REFILLS)))
    if _SIDE.search(whole):
        turn = {"left": "right", "right": "left", "Left": "Right", "Right": "Left", "LEFT": "RIGHT",
                "RIGHT": "LEFT"}  # fmt: skip
        new = _sub_everywhere(row, lambda t: _SIDE.sub(lambda m: turn.get(m[0], m[0]), t))
        if new:
            yield Rewritten("left or right", new)
    else:
        left, right = rnd.choice(SIDES)
        yield Rewritten("left or right", _suffix(row, right), base=_suffix(row, left))
    if _GENDER.search(whole):

        def other(m: re.Match[str]) -> str:
            word = m[0]
            if re.match(r"m['\u2019]s", word, re.I):
                return "W" + word[1:]
            if re.match(r"w['\u2019]s", word, re.I):
                return "M" + word[1:]
            tail = re.search(r"['\u2019]?s?$", word)
            swap = "Men" if word.lower().startswith(("women", "lad")) else "Women"
            return (swap.upper() if word.isupper() else swap) + (tail[0] if tail else "")

        new = _sub_everywhere(row, lambda t: _GENDER.sub(other, t))
        if new:
            yield Rewritten("men or women", new)
    else:
        yield Rewritten("men or women", write(row, f"Women's {row.product_title}"),
                        base=write(row, f"Men's {row.product_title}"))  # fmt: skip
    model = rnd.choice(MODELS)
    if model.strip().lower() not in whole.lower():
        yield Rewritten("model", _suffix(row, model))
    if CODE.search(row.product_title):

        def next_code(m: re.Match[str]) -> str:
            return m[0][:-1] + str((int(m[0][-1]) + 1) % 10)

        yield Rewritten("model", write(row, CODE.sub(next_code, row.product_title, count=1)))


def _changed_plug(row: OfferRow, whole: str, rnd: Random) -> Iterator[Rewritten]:
    """The first plug named, changed to another one of its family that the name does not use."""
    for family in PLUGS:
        for plug in family:
            pattern = re.compile(rf"\b{re.escape(plug).replace('-', '[- ]?')}\b", re.IGNORECASE)
            others = [p for p in family if p.lower() not in whole.lower()]
            if pattern.search(whole) and others:
                turn = partial(pattern.sub, rnd.choice(others))
                if new := _sub_everywhere(row, turn):
                    yield Rewritten("plug", new)
                return


def _changed_options(
    row: OfferRow, siblings: Sequence[OfferRow], rnd: Random
) -> Iterator[Rewritten]:
    others = [s for s in siblings if s.options and s.options != row.options]
    if row.options and others:
        other = rnd.choice(others)
        yield Rewritten("shade or option", write(row, options=other.options, sku=other.sku))
    for kind, pattern, words in (
        ("shade or option", _COLOR, COLORS),
        ("scent or flavour", _SCENT, SCENTS),
        ("material", _MATERIAL, MATERIALS),
    ):
        if new := _swap_word(row, pattern, words, rnd):
            yield Rewritten(kind, new)


def _changed_generation(row: OfferRow, whole: str, rnd: Random) -> Iterator[Rewritten]:
    if YEAR.search(whole):
        new = _sub_everywhere(row, lambda t: YEAR.sub(lambda m: str(int(m[0]) + 1), t))
        if new:
            yield Rewritten("year", new)
    else:
        yield Rewritten("year", _suffix(row, rnd.choice((" (2024)", " 2025", " - 2023"))))

    def following(m: re.Match[str]) -> str:
        group = next(g for g in ("n", "roman", "plain", "nth") if m[g])
        old = m[group]
        new = str(int(old) + 1) if old.isdigit() else _ROMAN[_ROMAN.index(old) + 1]
        return m[0][: m.start(group) - m.start()] + new + m[0][m.end(group) - m.start() :]

    if GENERATION.search(row.product_title):
        yield Rewritten(
            "generation", write(row, GENERATION.sub(following, row.product_title, count=1))
        )
    else:
        yield Rewritten("generation", _suffix(row, _fresh(GENERATIONS, whole, rnd)))


# --- the same product, written by another store ---------------------------------------------


@dataclass(frozen=True)
class Style:
    """How one store writes its names: shares between 0 and 1."""

    store: str
    brand_first: float
    capitals: float
    size_in_title: float  # of the listings that state a size
    in_brackets: float  # of the sizes in titles
    metric: float  # of the sizes in one unit
    both_units: float  # of all sizes


def _starts_with_brand(row: OfferRow) -> bool:
    def flat(text: str) -> str:
        return "".join(re.findall(r"[a-z0-9]+", plain(text)))

    brand = flat(row.brand)
    return bool(brand) and flat(row.product_title).startswith(brand)


def plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def style_of(store: str, rows: Iterable[OfferRow]) -> Style:
    """Measured on the store's own listings."""
    n = brand = capitals = sized = titled = bracket = metric = single = both = 0
    for r in rows:
        n += 1
        brand += _starts_with_brand(r)
        capitals += r.product_title.isupper()
        in_title = [m for m, dim, _ in sizes(r.product_title) if dim in ("vol", "mass")]
        in_option = [m for o in r.options for m, dim, _ in sizes(o) if dim in ("vol", "mass")]
        if not in_title and not in_option:
            continue
        sized += 1
        titled += bool(in_title)
        bracket += bool(in_title) and "(" in r.product_title[: in_title[0].start()][-3:]
        units = {m["u"].lower() for m in in_title + in_option}
        if units & {"ml", "g"} and len(units) > 1:
            both += 1
        else:
            single += 1
            metric += bool(units & {"ml", "g"})
    return Style(
        store=store,
        brand_first=brand / max(1, n),
        capitals=capitals / max(1, n),
        size_in_title=titled / sized if sized else 0.5,
        in_brackets=bracket / titled if titled else 0.5,
        metric=metric / single if single else 0.5,
        both_units=both / sized if sized else 0.0,
    )


_SPELLINGS: tuple[tuple[str, str], ...] = (
    (r"\bGrey\b", "Gray"), (r"\bGray\b", "Grey"), (r"\bColou?r\b", "Colour"),
    (r"\bMoisturizer\b", "Moisturiser"), (r"\bMask\b", "Masque"), (r"\bMen's\b", "Mens"),
    (r"\bWomen's\b", "Womens"), (r"\bEau de Parfum\b", "EDP"), (r"\bEau de Toilette\b", "EDT"),
    (r"\bEDP\b", "Eau de Parfum"), (r"\bMK\s?II\b", "MK2"), (r"\bMk\s?2\b", "MkII"),
    (r"\bSPF (\d+)\b", r"SPF\1"), (r"\bSPF(\d+)\b", r"SPF \1"), (r"\bIEMs\b", "In-Ear Monitors"),
    (r"\bIn-Ear Monitors?\b", "IEM"), (r"\bIn-Ear Headphones?\b", "In-Ear Monitors"),
    (r"\bHeadphones\b", "Headphone"), (r"\bAmplifier\b", "Amp"), (r"\bAmp\b", "Amplifier"),
    (r"\bDAC/Amp\b", "DAC and Amp"), (r"\bDAC & Amp\b", "DAC/Amp"), (r"\bw/\s?", "with "),
    (r"\bUltrasonic\b", "Ultra Sonic"), (r"\bT-Shirt\b", "T Shirt"),
    (r"\bPack of (\d+)\b", r"\1-Pack"), (r"\b(\d+)[ -]Pack\b", r"Pack of \1"),
    (r"\bNo\. ?(\d+)\b", r"No \1"),
)  # fmt: skip
_CATEGORY_WORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (r"\b(?:(?:(?:Semi|Super|Fully)[ -])?Automatic )?(?:Espresso|Coffee) Machine\b",
     ("Espresso Machine", "Coffee Machine", "")),
    (r"\b(?:Coffee|Espresso) Grinder\b", ("Grinder",)),
    (r"\bOpen[ -]Back (?=(?:\w+[ -]?\w* ){0,2}Headphones?\b)", ("",)),
    (r"\bPlanar Magnetic (?=(?:\w+[ -]?\w* ){0,2}Headphones?\b)", ("Planar ", "")),
    (r"\bDynamic (?=(?:\w+[ -]?\w* ){0,2}Headphones?\b)", ("",)),
    (r"\bOver-Ear (?=(?:\w+[ -]?\w* ){0,2}Headphones?\b)", ("", "Over Ear ")),
    (r"\s(?:Universal )?(?:In-Ear Monitors?|IEMs?|In-Ear Headphones?)$",
     ("", " IEM", " Earphones")),
)  # fmt: skip
_STATUS = (" - New", " (New)", " - Discontinued", " - Pre-Order", " (Pre-Order)")


def _amounts(row: OfferRow) -> int:
    """How many volumes and weights the name states."""
    texts = (row.product_title, *row.options)
    return sum(dim in ("vol", "mass") for t in texts for _, dim, _ in sizes(t))


# An "oz" next to one of these is a volume; next to coffee or a dog chew it is a weight.
_FLUID = re.compile(
    r"\b(?:serum|cream|creme|lotion|oil|gel|shampoo|conditioner|cleanser|toner|tonic|mist|spray|"
    r"wash|moisturi[sz]er|sunscreen|spf|milk|essence|perfume|parfum|toilette|cologne|fragrance|"
    r"foundation|concealer|primer|elixir|emulsion|fluid|water|liquid|soap|remover|treatment|"
    r"syrup|juice|bottle|tumbler|mug|cup|flask)s?\b",
    re.IGNORECASE,
)


def _in_other_units(text: str, *, both: bool, fluid: bool) -> str:
    """Sizes in the other unit: ounces for millilitres and grams, and back."""
    for m, dim, value in reversed(sizes(text)):
        unit = m["u"].lower()
        if unit.rstrip(".") in ("oz", "ounce", "ounces") and not fluid:
            new = f"{round(value / 29.5735 * 28.3495)} g"
        elif dim == "vol" and "oz" in unit:
            even = round(value / 5) * 5  # stores round 50.3 ml to 50 ml
            new = f"{even if even and abs(even - value) <= 0.03 * value else round(value)} ml"
        elif unit == "ml" and value >= 5:
            new = f"{value / 29.5735:.{1 if value >= 20 else 2}f}".removesuffix(".0") + " fl oz"
        elif unit == "g" and value >= 20:
            new = f"{value / 28.3495:.1f}".removesuffix(".0") + " oz"
        else:
            continue
        text = text[: m.start()] + (f"{m[0]} / {new}" if both else new) + text[m.end() :]
    return text


def _units_of(row: OfferRow, *, both: bool) -> OfferRow | None:
    """The row with its one size in the other unit, or in two units."""
    fluid = bool(_FLUID.search(" ".join([row.product_title, *row.options])))
    return _sub_everywhere(row, partial(_in_other_units, both=both, fluid=fluid))


def restyled(row: OfferRow, unique: Callable[[OfferRow], bool], rnd: Random) -> Iterator[Rewritten]:
    """The same product with one thing written differently, every kind that applies, once each.

    ``unique`` says whether a shortened name still names only this product of its store.
    """
    title, options = row.product_title, list(row.options)
    if _starts_with_brand(row):
        short = _without_brand(row)
        if short and unique(write(row, short)):
            yield Rewritten("brand prefix", write(row, short))
    else:
        yield Rewritten("brand prefix", write(row, f"{row.brand} {title}"))
    if not title.isupper():
        yield Rewritten("capitals", write(row, title.upper()))
    head, _, tail = title.partition(" ")
    if not _CONDITION.search(title):
        mark = rnd.choice(("\u2122", "\u00ae"))
        yield Rewritten("marks", write(row, f"{head}{mark} {tail}".strip()))
    if "'" in title or "\u2019" in title:
        turn = str.maketrans({"'": "\u2019", "\u2019": "'"})
        yield Rewritten("marks", write(row, title.translate(turn)))
    if re.search(r"[A-Za-z]{2,}-[A-Za-z]{2,}", title):
        yield Rewritten(
            "hyphens", write(row, re.sub(r"(?<=[A-Za-z]{2})-(?=[A-Za-z]{2})", " ", title))
        )
    for a, b in ((r"\s?&\s?", " and "), (r"\sand\s", " & ")):
        if re.search(a, title):
            yield Rewritten("and", write(row, re.sub(a, b, title)))
            break
    if _amounts(row) == 1:  # more than one: both units stand there already
        for both in (False, True):
            if new := _units_of(row, both=both):
                yield Rewritten("two units" if both else "units", new)
    yield from _moved(row, title, options, unique)
    spelt = [(p, s) for p, s in _SPELLINGS if re.search(p, title)]
    if spelt:
        old, new_word = rnd.choice(spelt)
        yield Rewritten("spelling", write(row, re.sub(old, new_word, title)))
    words = [(p, s) for p, s in _CATEGORY_WORDS if re.search(p, title)]
    if words:
        old, choices = rnd.choice(words)
        new_row = write(row, re.sub(old, rnd.choice(choices), title))
        if re.search(r"[^\W\d_]{2}", _without_brand(new_row)) and unique(new_row):
            yield Rewritten("category words", new_row)
    if not options and not _CONDITION.search(title) and not re.search(r"\bnew\b", title, re.I):
        yield Rewritten("status", _suffix(row, rnd.choice(_STATUS)))


def _without_brand(row: OfferRow) -> str:
    brand = "".join(re.findall(r"[a-z0-9]+", plain(row.brand)))
    words = row.product_title.split()
    seen = ""
    for i, word in enumerate(words):
        seen += "".join(re.findall(r"[a-z0-9]+", plain(word)))
        if seen == brand:
            return " ".join(words[i + 1 :]).lstrip("-|: ")
        if len(seen) > len(brand):
            break
    return row.product_title


def _moved(
    row: OfferRow, title: str, options: list[str], unique: Callable[[OfferRow], bool]
) -> Iterator[Rewritten]:
    """A size or a colour that stands in the title of one store and the options of another."""
    found = [m for m, dim, _ in sizes(title) if dim in ("vol", "mass")]
    if len(found) == 1 and not options:
        m = found[0]
        rest = (title[: m.start()] + title[m.end() :]).replace("()", " ")
        rest = re.sub(r"[\s,/-]+$", "", rest)
        if re.search(r"[^\W\d_]{3}", rest):
            yield Rewritten("place of the size", write(row, rest, [m[0]]))
    if len(options) == 1 and re.search(r"[^\W_]", options[0]) and options[0] not in title:
        only = options[0]
        kind = "place of the size" if SIZE.fullmatch(only.strip()) else "place of the option"
        yield Rewritten(kind, write(row, f"{title} - {only}", []))
        yield Rewritten(kind, write(row, f"{title} ({only})", []))
    last = re.search(r"^(.{4,}?)\s+[-(|]\s?([A-Z][a-z]+)\)?$", title)
    if not options and last and last[2] in COLORS:
        yield Rewritten("place of the option", write(row, last[1], [last[2]]))
    if two := re.search(r"^(.{3,}?)\s[|-]\s(.{3,}?)$", title):
        turned = write(row, f"{two[2]} - {two[1]}")
        if not _starts_with_brand(row) and unique(turned):
            yield Rewritten("word order", turned)


def as_store(
    row: OfferRow, style: Style, unique: Callable[[OfferRow], bool], rnd: Random
) -> OfferRow:
    """The listing the way the store of ``style`` writes its names, all at once."""
    out = row
    if rnd.random() < style.brand_first:
        if not _starts_with_brand(out):
            out = write(out, f"{out.brand} {out.product_title}")
    elif _starts_with_brand(out):
        short = write(out, _without_brand(out))
        if unique(short):
            out = short
    if _amounts(out) == 1:
        units = {m["u"].lower() for t in (out.product_title, *out.options) for m, _, _ in sizes(t)}
        both = rnd.random() < style.both_units
        if both or bool(units & {"ml", "g"}) != (rnd.random() < style.metric):
            out = _units_of(out, both=both) or out
    in_title = rnd.random() < style.size_in_title
    moved = [r.row for r in _moved(out, out.product_title, list(out.options), unique)
             if r.what == "place of the size" and bool(r.row.options) != in_title]  # fmt: skip
    if moved:
        out = moved[-1] if rnd.random() < style.in_brackets else moved[0]
    if rnd.random() < style.capitals:
        out = write(out, out.product_title.upper())
    return out
