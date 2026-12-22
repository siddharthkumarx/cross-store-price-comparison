"""Do two listings' names state the same product? (docs/decisions.md D-022)

A shared barcode or part number is strong evidence, not proof: stores publish wrong
ones. So before two listings are compared, their names are read as well. ``check``
returns one of three verdicts:

* ``same``: nothing in the names speaks against it;
* ``conflict``: the names state different products (type, strength, size, pack, shade,
  version, condition), so the pair is held and never compared;
* ``size not stated``: only one name states a size or a pack count, so the pair is
  shown apart and never enters a price gap.

How much a one-sided word weighs depends on the evidence behind the pair:

* ``identifier`` (same barcode or same part number): the names must not contradict each
  other. A word that only one store uses is allowed when it is known to describe
  ("Hydrating", "Volumizing"). Any other one ("Refill", "Night", "Grande", "ESP", "Open
  Box") may name another product, and holds the pair.
* ``name`` (nothing but the names): both names must say the same. Any word, number or
  model code in one name only refuses the pair, except generic words of the category
  ("espresso machine", "headphones").

Only names are read here: brand, title and options. No price, no barcode.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

Verdict = Literal["same", "conflict", "size not stated"]
Evidence = Literal["identifier", "name"]
SAME: Verdict = "same"
CONFLICT: Verdict = "conflict"
NO_SIZE: Verdict = "size not stated"


def _w(*lines: str) -> frozenset[str]:
    return frozenset(" ".join(lines).split())


# Words without meaning for identity.
STOP = _w(
    "a an and the with for by of in on to from or at as is it its your our new default title",
    "edition version model series style type aka discontinued past preorder us",
)
# What a store adds to describe an item. Without a barcode or part number even these count.
SOFT = _w(
    "closed balanced unbalanced wireless wired bluetooth replacement spare part accessory custom",
    "universal satin premium luxury flagship desktop portable original official exclusive",
    "bestseller sale clearance season regular standard",
)
# What only one store may say about a product under an equal barcode or part number. Every
# word that is not here, or in ``SOFT`` or ``GENERIC``, may name another product.
DESCRIBES = _w(
    # beauty: what it does and how it feels
    "hydrating hydration antioxidant nourishing moisturizing plumping volumizing detangling",
    "defining enhancing restorative reparative repairing smoothing smooth soothing calming relief",
    "clarifying purifying brightening illuminating radiant radiance glowing firming lifting",
    "strengthening protecting protective barrier blemish control treatment action finish",
    "lightweight weightless creamy comfy comfort daily everyday longwear lasting",
    "natural organic clean gentle makeup shade size sheet jar pump bottle stainless steel",
    # equipment: what it is or is made of
    "dac amplifier preamplifier preamp phonostage phono stage streamer streaming server music",
    "network player digital audio integrated stereo usb noise cancelling reference",
    "series carrying leather pu silicon silicone braided class module",
    "true open back semi around ear tesla ribbon gaming inline moving magnet coil mm mc",
    "direct drive belt otl resolution end hifi fidelity audiophile desk disc",
    "superautomatic heat exchanger boiler",
)
# With one of these in both names, "replacement" says nothing new. A "filter" is another
# matter: "Shower Filter" is the device, "Shower Filter Replacement" is not.
_SPARE = _w("replacement spare part")
_ALWAYS_SPARE = _w("earpad eartip cable case strap cushion headband stylus pouch sleeve")
_AFTER_WITH = _w("case cable box")
# A product of its own next to one whose name states no type.
_SPINOFF = _w(
    "compact candle brush sharpener tool soap sponge wipe deodorant polish gel oil perfume mist"
)
# Spellings of one word. Applied after plurals are cut.
SPELLING = {
    "creme": "cream",
    "crem": "cream",
    "masque": "mask",
    "moisturiser": "moisturizer",
    "colour": "color",
    "grey": "gray",
    "suncreen": "sunscreen",
    "sunblock": "sunscreen",
    "suncream": "sunscreen",
    "lippie": "lipstick",
    "amp": "amplifier",
    "preamp": "preamplifier",
    "earphone": "headphone",
    "earbud": "headphone",
    "headset": "headphone",
    "iem": "headphone",
    "ltd": "limited",
    "refurb": "refurbished",
    "man": "men",
    "mens": "men",
    "woman": "women",
    "womens": "women",
    "kid": "kids",
    "junior": "jr",
    "package": "bundle",
    "disk": "disc",
    "highlight": "highlighter",
    "accessories": "accessory",
    "superautomatic": "automatic",
    "fullyautomatic": "automatic",
}
# A condition other than new is another offer, whatever the evidence.
_CONDITIONS = {
    "open box": r"open[\s-]?box(?:ed)?|(?<=\()(?:open|ob)(?=\))",
    "refurbished": r"(?:(?:factory|manufacturer|certified)[\s-]+)?refurb(?:ished)?|renewed|"
    r"re-?conditioned|re-?manufactured",
    "b-stock": r"b[\s-]?stock|factory seconds?|scratch(?:ed)?\s+(?:and|n|'n'?)\s+dent(?:ed)?|"
    r"blem(?:ished)?|dented box|damaged box|grade[\s-]+[b-d]|as[\s-]is",
    "used": r"pre[\s-]?(?:owned|loved)|(?<!re)used|like[\s-]new|trade[\s-]?in|"
    r"(?:customer|store)[\s-]+returns?|returned",
    "demo": r"demo(?: (?:unit|model))?|floor (?:model|sample)|(?:ex[\s-]+)?display(?: model)?"
    r"(?=\W*$)|ex[\s-]+display",
}
_CONDITION = re.compile(
    r"\b(?:" + "|".join(f"(?P<c{i}>{p})" for i, p in enumerate(_CONDITIONS.values())) + r")\b"
)
# A part number that ends in the condition: "FOC-HADENYS-OB".
_SKU_CONDITION = {
    "ob": "open box", "openbox": "open box", "bstock": "b-stock", "refurb": "refurbished",
    "used": "used", "demo": "demo",
}  # fmt: skip
# Sold by a store next to its products, never a product two stores both sell.
_SERVICE = re.compile(
    r"\b(?:warrant(?:y|ies)|protection plan|shipping protection|package protection|"
    r"service (?:plan|contract)|gift cards?|e-?gift|store credit)\b"
)
# Phrases that describe a technology or form every listing may add or leave out.
_NEUTRAL_PHRASE = re.compile(
    r"\b(?:broad[\s-]spectrum|uva[\s/-]*uvb|pa\s*\++|a\.?k\.?a\.?|dermatologist tested|"
    r"in[\s-]ear (?:monitor|headphone|earphone)s?|over[\s-]ear|on[\s-]ear|"
    r"one[\s-]size|full[\s-]size|dual[\s-]action|"
    r"open[\s-]back(?:ed)?|planar[\s-]magnetic|balanced[\s-]armature|"
    r"high[\s-](?:resolution|fidelity|res)|hi[\s-]?(?:fi|res)|pre[\s-]order)\b"
)
# Properties whose values exclude each other. Both names state one, and not the same: conflict.
_FORMS = tuple(
    {value: re.compile(rf"\b(?:{pattern})\b") for value, pattern in form.items()}
    for form in (
        {
            "in-ear": r"in[\s-]ear|iems?|ciems?|ear\s?buds?|true[\s-]wireless|tws",
            "over-ear": r"over[\s-](?:the[\s-])?ear|around[\s-]ear|circumaural",
            "on-ear": r"on[\s-]ear|supra-?aural",
        },
        {"open": r"open(?![\s-]*box)", "closed": "closed"},
        {"semi": r"semi[\s-]*auto\w*", "super": r"(?:super|fully)[\s-]*auto\w*"},
        {"wired": "wired", "wireless": "wireless|bluetooth"},
        {"custom": "custom", "universal": "universal|default"},
        {
            "amplifier": r"(?:pre-?)?amp(?:lifier)?s?",
            "headphones": r"headphones?(?!\W+(?:\w+\W+){0,2}(?:pre-?)?amp)",
        },
        {"balanced": "balanced", "unbalanced": r"unbalanced|single[\s-]ended"},
        {
            "standard": "standard|regular|basic|classic",
            "higher": "premium|super|deluxe|custom|special|professional",
        },
        {"earbuds": r"ear\s?buds?|in[\s-]ear|iems?", "headphones": r"(?<!in-ear )headphones?"},
    )
)
# Plugs in the order a name gives them: "4.4mm male to 2.5mm female" is not the reverse.
_PLUG = re.compile(
    r"\b(?:usb[\s-]*(?:type[\s-]*)?(?:micro|mini)?[\s-]*[abc]?|(?:micro|mini)[\s-]*usb(?:[\s-]*[abc])?|"
    r"lightning|xlr|rca|bnc|trrs|trs|mmcx|coax(?:ial)?|optical|toslink|banana|spade|"
    r"(?:2\.5|3\.5|4\.4|6\.35?)\s*mm|1/[48]\s*(?:\"|in(?:ch)?\b)|(?:fe)?male|jack|socket)(?![a-z])"
    r"|\([fm]\)"
)

# Product nouns. Two names that both use nouns must use the same ones.
TYPE = _w(
    # beauty
    "ampoule balm bar blush booster bronzer brush butter candle cleanser compact concealer",
    "concentrate conditioner corrector cream crayon curler deodorant elixir emulsion essence",
    "exfoliant exfoliator eyeliner eyeshadow filler fluid foam foundation gel gloss glove",
    "hairspray highlighter jelly lipstick liner lotion mascara mask milk mist moisturizer mousse",
    "oil ointment pad palette paste patch peel pen pencil perfume polish pomade powder primer",
    "remover roller salve scrub serum shampoo sharpener soap sponge spray stain stick sunscreen",
    "supplement tint toner tonic tool wash water wax wipe",
    # where it goes: a product of its own when the other name says cream only
    "eye lip body hand foot hair scalp brow lash nail neck",
    # equipment
    "machine grinder kettle scale tamper dripper brewer frother tent backpack mattress awning",
)
# A thing that goes with a product. Named by one store only, it is not that product.
ACCESSORY = _w(
    "adapter adaptor bag basket battery bracket burr cable case charger cover cushion earpad",
    "eartip filter footprint gasket headband hopper lid mount portafilter pouch sleeve stake stand",
    "strap stylus tip vestibule warranty",
)
# Words that name another member of a line, whatever the evidence. One-sided: a conflict.
VARIANT = _w(
    "refill mini travel sample tester deluxe jumbo large small medium xl xxl xs set kit duo trio",
    "bundle combo pair twin double triple rich light lite extra intense intensive milky heavy",
    "tinted untinted unscented scented fragrance fragranced sensitive dry oily normal",
    "night day overnight morning men women unisex kids jr baby youth left right",
    "plus pro max ultra elite se le evo touch impress pid limited special anniversary",
    "collector signature gift value matte glossy shimmer waterproof",
    "trial discovery petite micro riche reserve extrait toilette cologne absolu liter",
    "decaf queen king minus free only retinol retinal retinoid aha bha salicylic glycolic benzoyl",
)
COLOR = _w(
    "black white gray silver gold rose pink red berry coral peach orange yellow green blue navy",
    "teal purple plum violet brown bronze copper beige nude tan sand ivory clear transparent",
    "translucent fair olive golden pale dark deep burgundy stainless chrome graphite",
    "titanium champagne charcoal lavender turquoise mint cherry walnut oak rosewood",
)
# Generic words of a category: one name may leave them out even without a barcode.
GENERIC = _w(
    "espresso coffee machine maker automatic headphone audiophile dynamic driver stereo",
    "portable magnetic planar armature electrostatic",
)

_NUM = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d{1,3}(?:,\d{3})+(?!\d)|\d+(?:[.,]\d+)?|\.\d+)"
_UNITS: dict[str, tuple[str, float]] = {}
for _names, _dim, _factor in (
    ("ml milliliter milliliters millilitre millilitres", "vol", 1.0),
    ("cl", "vol", 10.0),
    ("l lt liter liters litre litres", "vol", 1000.0),
    ("floz fluidounce fluidounces", "vol", 29.5735),
    ("gal gallon gallons", "vol", 3785.41),
    ("qt quart quarts", "vol", 946.353),
    ("pint pints", "vol", 473.176),
    ("oz ounce ounces", "oz", 1.0),
    ("g gr gm gram grams", "mass", 1.0),
    ("kg kilo kilos kilogram kilograms", "mass", 1000.0),
    ("lb lbs pound pounds", "mass", 453.592),
    ("mm millimeter millimeters", "len", 1.0),
    ("cm centimeter centimeters", "len", 10.0),
    ("m meter meters metre metres", "len", 1000.0),
    ('in inch inches "', "len", 25.4),
    ("ft feet foot '", "len", 304.8),
    ("yd yard yards", "len", 914.4),
    ("gb", "data", 1.0),
    ("tb", "data", 1000.0),
    ("v volt volts", "volt", 1.0),
    ("w watt watts", "watt", 1.0),
    ("mah", "mah", 1.0),
    ("ohm ohms", "ohm", 1.0),
    ("cup cups", "cup", 1.0),
    ("person persons people p", "person", 1.0),
    ("group groups", "group", 1.0),
):
    for _name in _names.split():
        _UNITS[_name] = (_dim, _factor)
_WORD_UNITS = sorted((u for u in _UNITS if u.isalpha() and u != "in"), key=len, reverse=True)
_SIZE = re.compile(
    rf"(?<![\w.,/])(?:(?P<k>\d+)\s*[x*]\s*)?(?P<n>{_NUM})\s*-?\s*"
    rf"(?P<u>fl\.?\s*oz\b|fluid\s+ounces?\b|(?:{'|'.join(_WORD_UNITS)})(?![a-z0-9])|"
    # "in" is an inch only when it cannot be the word: "12in", "12 in.", never "2 in 1".
    r"(?<=\d)in\b(?!\s*-?\s*(?:\d|one))|in\.|in\b(?=\s*(?:$|[,)/x]))|\"|'(?!\w))\.?"
    r"(?:\s*[x*]\s*(?P<k2>\d+)(?![\w.]))?"
)
_PLUG_SIZES = (2.5, 3.5, 4.4, 6.3, 6.35, 3.175)  # millimetres
_COUNT_WORDS = {
    "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "eight": "8", "ten": "10",
    "twelve": "12",
}  # fmt: skip
_COUNT_NOUN = (
    "packs?|pk|pck|ct|counts?|pcs?|pieces?|ea|sheets?|pads?|patches|masks?|capsules?|caps?|"
    "tablets?|tabs?|softgels?|gummies|sachets?|packets?|wipes?|pairs?|units?|bars?|pods?|"
    "bags?|rolls?|bottles?|refills?|stakes?"
)
_PACK = re.compile(
    rf"\b(?:pack|set|box|case|bundle|lot|quantity|qty)\s*(?:of)?\s*(?P<of>\d+)\b(?!\s*[.%])|"
    rf"(?<![\w.,/])(?P<n>\d+)\s*-?\s*(?:{_COUNT_NOUN})\b|"
    rf"\((?P<one>single)\)|(?<=\x1f )(?P<one3>single)(?= \x1f|$)|"
    rf"\b(?P<one2>single)\s+(?:packs?|sachets?|units?|counts?)\b|"
    rf"(?P<pair>\(pair\))"
)
_SPF = re.compile(r"\bspf\s*-?\s*(\d{1,3})\b\+?")
_PCT = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*(?:%|percent\b)")
_DOSE = re.compile(rf"(?<![\w.])({_NUM})\s*-?\s*(mg|mcg|iu)\b")
_GEN = re.compile(
    r"(?:\b|(?<=\d)(?=mk))(?:gen(?:eration)?\.?|mk\.?|mark|ver\.?|version)\s*-?\s*"
    r"(\d+(?:\.\d+)?|x{0,1}(?:ix|iv|v?i{1,3}|v))\b|"
    r"\bv\.?\s*-?\s*(\d+(?:\.\d+)?)\b|"  # never "VII", which is a seven
    r"\b(\d)(?:st|nd|rd|th)[\s-]gen(?:eration)?\b"
)
_ROMAN = {
    numeral: str(n)
    for n, numeral in enumerate(
        ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii"), start=1
    )
}
_TOKEN = re.compile(r"\d+\.\d+(?![\w.])|[^\W_]+")
_LETTERS = str.maketrans({"ø": "o", "æ": "ae", "œ": "oe", "ß": "ss", "ł": "l", "đ": "d"})
_MARKS = str.maketrans(
    {
        "\u2122": " ", "\u00ae": " ", "\u00a9": " ", "\u2120": " ",
        "\u2044": "/", "\u00d7": "x", "\u2033": '"', "\u201d": '"', "\u201c": '"',
        "\u2032": "'", "\u2019": "'", "\u2018": "'", "`": "'",
        "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-",
    }
)  # fmt: skip
_NO_OPTION = _w("default defaulttitle onesize os na none standard new fullsize")


def fold(text: str) -> str:
    """Lower case, accents and marks removed, fractions kept ("½" becomes "1/2").

    Letters of other scripts are kept: a name that differs only in them must differ.
    """
    text = re.sub(r"(?<=\d)(?=[\u00bc-\u00be\u2150-\u215e])", " ", text.translate(_MARKS))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).translate(_MARKS)
    text = text.lower().translate(_LETTERS).replace("&", " and ")
    text = re.sub(r"(?<![a-z\d])([a-g])\s?[#\u266f]", r"\1 sharp", text)  # keys of instruments
    text = re.sub(r"(?<![a-z\d])([a-g])\u266d", r"\1 flat", text)
    text = re.sub(r"\bw/o\b", " without ", re.sub(r"\bw/(?=\s|\w)", " with ", text))
    # "Bello+" and "Vario W+" name another model than "Bello"; "Oil + Milk" is "and".
    text = re.sub(r"\b(?!spf|pa)([a-z]+\d+[a-z\d]*)\+(?![a-z\d])", r"\1 plus ", text)
    return re.sub(r"\s\+\s", " and ", re.sub(r"(?<=[^\W\d_])\+(?!\w)", " plus ", text))


@dataclass(frozen=True)
class Size:
    """One stated size. ``dim`` "oz" is an ounce that may be a volume or a weight."""

    dim: str
    value: float
    text: str


def _value(text: str) -> float:
    total = 0.0
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", text):
        return float(text.replace(",", ""))
    for part in text.split():
        if "/" in part:
            top, bottom = part.split("/")
            total += float(top) / float(bottom) if float(bottom) else 0.0
        else:
            total += float(part.replace(",", "."))
    return total


def same_size(a: Size, b: Size) -> bool | None:
    """Whether two sizes are equal up to rounding; ``None`` when they cannot be compared."""

    def near(x: float, y: float, tolerance: float) -> bool:
        return abs(x - y) <= tolerance * max(x, y)

    if a.dim == b.dim:
        if a.dim in ("vol", "mass", "oz"):
            return near(a.value, b.value, 0.025)
        return near(a.value, b.value, 0.002)
    dims = {a.dim: a.value, b.dim: b.value}
    if "oz" in dims and "vol" in dims:
        return near(dims["oz"] * 29.5735, dims["vol"], 0.04)
    if "oz" in dims and "mass" in dims:
        return near(dims["oz"] * 28.3495, dims["mass"], 0.06)
    return None


@dataclass(frozen=True)
class NameFacts:
    """What a name states."""

    words: tuple[str, ...]
    sizes: tuple[Size, ...]
    packs: frozenset[int]
    strengths: frozenset[tuple[str, float]]
    condition: frozenset[str]
    title: frozenset[str]
    # Words of the options (a shade called "Espresso" is no generic word).
    chosen: frozenset[str]
    # Words before "with": "machine with grinder" is a machine.
    head: frozenset[str]
    note: frozenset[str]
    service: bool
    forms: tuple[frozenset[str], ...]
    plugs: tuple[str, ...]
    # An option with a number and a note that is no shade: "24V (Ovation)".
    technical: bool
    order: tuple[str, ...]
    # The option is named "Standard", which says that there are others.
    plain: bool
    picks: tuple[frozenset[str], ...]
    # Two to four neighbours of ``words`` written as one ("hd 650" is "hd650").
    runs: frozenset[str]


def _plural(word: str) -> str:
    # Letters only: "HD800S" is not the plural of "HD800".
    if (
        len(word) >= 4
        and word != "shorts"
        and word.isalpha()
        and word.endswith("s")
        and not word.endswith(("ss", "us", "is"))
    ):
        word = word[:-1]
    return SPELLING.get(word, word)


def _strip_brand(tokens: list[str], brands: Iterable[str]) -> list[str]:
    """Without the brand at the start ("Focal Clear Mg") or after "by"."""
    known: set[str] = set()
    joined: set[str] = set()
    for brand in brands:
        words = [t for t in _TOKEN.findall(fold(brand)) if t not in ("the", "and")]
        known |= set(words)
        joined |= {"".join(words[:n]) for n in range(1, len(words) + 1)}
    start = 0
    while start < len(tokens) and (tokens[start] in known or tokens[start] in joined):
        start += 1
    # A name that is nothing but the brand keeps its words.
    out = tokens[start:] or tokens
    for i in range(len(out) - 1, 0, -1):
        if out[i - 1] == "by" and all(t in known for t in out[i:]):
            return out[: i - 1] or out
    return out


def _take(pattern: re.Pattern[str], text: str) -> tuple[list[re.Match[str]], str]:
    return list(pattern.finditer(text)), pattern.sub(" ; ", text)


@dataclass
class _Measures:
    """Sizes, pack counts and strengths of one part of a name, and the text left."""

    sizes: list[Size]
    packs: set[int]
    strengths: set[tuple[str, float]]
    rest: str


def _measure(text: str) -> _Measures:
    strengths: set[tuple[str, float]] = set()
    found, text = _take(_SPF, text)
    strengths |= {("spf", float(m[1])) for m in found}
    found, text = _take(_PCT, text)
    strengths |= {("%", float(m[1].replace(",", "."))) for m in found}
    found, text = _take(_DOSE, text)
    strengths |= {(m[2], _value(m[1])) for m in found}
    sizes: list[Size] = []
    packs: set[int] = set()

    def size(m: re.Match[str]) -> str:
        dim, factor = _UNITS[re.sub(r"[\s.]", "", m["u"])]
        # "0/3M" and "3/6M" are ages of baby clothes, not fractions of a metre.
        if "/" in m["n"] and dim in ("person", "group", "volt", "watt", "ohm") + (
            ("len", "mass", "vol") if factor in (1.0, 1000.0) else ()
        ):
            return m[0]
        one = Size(dim, _value(m["n"]) * factor, " ".join(m[0].split()))
        if dim == "len" and any(abs(one.value - p) < 0.01 for p in _PLUG_SIZES):
            one = Size("plug", one.value, one.text)
        # "150 ml / 5.07 fl oz" is one size in two units.
        if not any(same_size(one, s) for s in sizes):
            sizes.append(one)
        if many := m["k"] or m["k2"]:
            packs.add(int(many))
        return " ; "

    text = _SIZE.sub(size, text)
    text = re.sub(
        rf"\b({'|'.join(_COUNT_WORDS)})(?=[\s-]+(?:{_COUNT_NOUN})\b)",
        lambda m: _COUNT_WORDS[m[1]],
        text,
    )
    found, text = _take(_PACK, text)
    for m in found:
        if m["one"] or m["one2"] or m["one3"]:
            packs.add(1)
        else:
            packs.add(2 if m["pair"] else int(m["of"] or m["n"]))
    return _Measures(sizes, packs, strengths, text)


def _split_option(option: str) -> tuple[str, str]:
    """An option's own words and its note, folded.

    "Lady (cranberry, neutral)" is the shade "Lady", and "Light - Light tan with warm to
    neutral undertones" is "Light"; "Unicorn - Sage" and "Standard Size: Allure" keep both
    parts. Of a note only sizes, codes and words such as "refill" are read.
    """
    # "Walnut (with balanced cable)" is more than "Walnut".
    option = re.sub(r"(?i)\((with\s[^()]*|w/[^()]*|incl[^()]*)\)", r" \1 ", option)
    notes = re.findall(r"\(([^()]*)\)", option)
    main = re.sub(r"\([^()]*\)?", " ", option)
    main = re.sub(r"\+\s*$", " bundle", main)  # "UltraDeck + (UltraTracker Cartridge)"
    codes = [] if option.isupper() else [w for n in notes for w in re.findall(r"\b[A-Z]{3,}\b", n)]
    main = fold(main)
    note = " , ".join(fold(n) for n in notes)
    if not _TOKEN.search(main):
        return note, ""
    head, sep, tail = re.sub(r"\s-\s|:\s", "\x1e", main).partition("\x1e")
    if sep and _TOKEN.search(head) and len(_TOKEN.findall(tail)) >= 4:
        main, note = head, f"{note} , {tail}"
    return f"{main} {fold(' '.join(codes))}", note


_LETTERED = r"\b(usb|type|vitamin|class|grade|part|initial)"
_NOTE_WORDS = _w(
    "refill mini travel tester sample only single pair set limited bundle kit s m l xs xl xxl ms ml"
)


def _spell(text: str) -> str:
    """Phrases every store spells its own way, made one."""
    text = re.sub(r"\b(?:super|fully)[\s-]+automatic\b", " automatic ", text)
    text = re.sub(r"\b(?:(?:active|adaptive)\s+)?noise[\s-]cancel\w*", " anc ", text)
    text = re.sub(r"\bear[\s-](pad|tip)(?=s?\b)", r"ear\1", text)
    text = re.sub(_LETTERED + r"[\s-]+([a-z0-9])\b(?!\.\d)", r"\1\2", text)
    text = re.sub(r"\bsize[\s-]+([a-z])\b", r"size\1", text)
    text = re.sub(r"(?<=\s)-\s*([a-z])(?=\s*$)", r" letter\1 ", text)  # "Initial Necklace - W"
    text = re.sub(r"\b([a-z]+\d[a-z\d]*)-([a-z])\b", r"\1\2", text)  # "C3L-A"
    text = re.sub(r"\b(\d+)[\s-]*pins?\b", r"\1pin", text)
    text = re.sub(r"\bextra[\s-]+extra[\s-]+(large|small)\b", r"xx\1", text)
    text = re.sub(r"\bextra[\s-]+(large|small)\b", r"x\1", text)
    text = re.sub(r"\bph\b", " ", text)
    text = re.sub(
        r"\b(?:a\.k\.a\.?|aka)\s[^,;(|\x1f]*", " ", text
    )  # another name of the same thing
    text = re.sub(r"\b(headphone|earphone|iem|coffee|espresso)s?\s+edition\b", r" edition\1 ", text)
    text = re.sub(r"\bedp\b", " eau de parfum ", re.sub(r"\bedt\b", " eau de toilette ", text))
    text = re.sub(r"\bvolume l\b", "volume i", text)
    text = re.sub(r"\bno\b[\s.]*(?=\d)", " ", text)  # "No. 28"
    text = re.sub(r"\b(?:no|without)[\s-]+([a-z]+)", r" sans\1 ", text)
    text = re.sub(
        r"\bnon[\s-]?([a-z]+)", lambda m: f" sans{m[1]} " if m[1] in VARIANT else f" {m[1]} ", text
    )
    text = re.sub(r"\b([a-z])-(?=\s*(?:$|[,/)\x1f]))", r"\1 minus ", text)  # "Formula M-"
    text = _NEUTRAL_PHRASE.sub(
        lambda m: " headphone " if re.match(r"in[\s-]ear", m[0]) else " ", text
    )
    return _GEN.sub(lambda m: f" gen{_ROMAN.get(m[1] or '', m[1] or m[2] or m[3])} ", text)


def _word(word: str) -> str:
    if len(word) > 1 and word in _ROMAN:
        return "gen" + _ROMAN[word]
    if re.fullmatch(r"\d+\.\d+", word):  # "10.50" is "10.5"
        return word.rstrip("0").rstrip(".")
    if word.isdigit():  # "01" is "1", but the shades "0", "00" and "000" are three
        return word.lstrip("0") or word
    return _plural(word)


def _mixed(word: str) -> bool:
    return any(c.isdigit() for c in word) and any(c.isalpha() for c in word)


def _conditions(text: str) -> frozenset[str]:
    names = tuple(_CONDITIONS)
    found = {names[int((m.lastgroup or "c0")[1:])] for m in _CONDITION.finditer(text)}
    return frozenset(found)


def _plug(text: str) -> str:
    """One spelling: "USB Micro B" is "Micro USB B", "(f)" is "female"."""
    word = re.sub(r"[\s()-]|type", "", text)
    small = next((k for k in ("micro", "mini") if k in word and "usb" in word), "")
    word = word.replace(small, "") + small if small else word
    return {"f": "female", "m": "male", "socket": "female", "jack": "male"}.get(word, word)


@lru_cache(maxsize=65536)
def _sku_condition(sku: str) -> frozenset[str]:
    last = re.split(r"[^a-z\d]+", sku.lower().strip(" )"))[-1]
    return frozenset({_SKU_CONDITION[last]} if last in _SKU_CONDITION else ())


@lru_cache(maxsize=65536)
def _sku_text(sku: str) -> str:
    return "".join(_TOKEN.findall(fold(sku)))


_FAMILY = {"vol": "size", "oz": "size", "mass": "size"}
# Words of a shade's description: "Honey Blonde (warm golden blonde)".
_SHADE = COLOR | _w(
    "warm cool neutral light medium rich undertone undertones shimmer matte satin sheer metallic",
    "pearl mauve taupe cranberry terracotta caramel honey blonde brunette auburn chocolate cocoa",
    "plum wine nude rosy pinky soft bright muted dusty true skin tone tones",
)


@lru_cache(maxsize=65536)
def read(title: str, options: tuple[str, ...], brands: tuple[str, ...]) -> NameFacts:
    """The facts a listing states in its title and options."""
    name = fold(title)
    picked: list[str] = []
    notes: list[str] = []
    for option in options:
        if "".join(_TOKEN.findall(fold(option))) in _NO_OPTION:
            continue
        main, note = _split_option(option)
        picked.append(main)
        notes.append(note)
    choice, note = " \x1f ".join(["", *picked]), " , ".join(notes)
    whole = f"{name} , {choice} , {note}"
    condition = _conditions(whole)
    t = _measure(_spell(_CONDITION.sub(" ", name)))
    o = _measure(_spell(_CONDITION.sub(" ", choice)))
    n = _measure(_spell(_CONDITION.sub(" ", note)))
    # A title may list every size ("1 L / 2 L"): the option says which one this is. A
    # title with one other size ("Cable 10 ft", option 25 ft) keeps both.
    sizes = o.sizes + [s for s in n.sizes if not any(same_size(s, x) for x in o.sizes)]
    titled: dict[str, list[Size]] = {}
    for one in t.sizes:
        titled.setdefault(_FAMILY.get(one.dim, one.dim), []).append(one)
    for family, listed in titled.items():
        picks = [s for s in sizes if _FAMILY.get(s.dim, s.dim) == family]
        if not picks or (len(listed) == 1 and not any(same_size(listed[0], s) for s in picks)):
            sizes += listed
    strengths = o.strengths | n.strengths
    for kind in {k for k, _ in t.strengths}:
        values = {x for x in t.strengths if x[0] == kind}
        if len(values) == 1 or not values & strengths:
            strengths |= values
    packs = o.packs | n.packs
    if len(t.packs) == 1 or not packs:
        packs |= t.packs

    title_words = [_word(w) for w in _strip_brand(_TOKEN.findall(t.rest), brands)]
    # The shade "O" is written "0" as well, "O.5" as "0.5".
    chosen = [
        "0" if w == "o" else _word(w) for w in _TOKEN.findall(re.sub(r"\bo(?=\.\d)", "0", o.rest))
    ]
    noted = [_word(w) for w in _TOKEN.findall(n.rest)]
    chosen += [
        w
        for w in noted
        if w in _NOTE_WORDS
        or _mixed(w)
        or re.fullmatch(_LETTERED + r"[a-z0-9]", w)
        or (len(noted) == 1 and w in VARIANT)
    ]
    remarks = frozenset(noted) - STOP
    head = _TOKEN.findall(re.split(r"\b(?:with|includ\w+|featuring)\b", t.rest)[0])
    words = (*title_words, *chosen)
    return NameFacts(
        words=words,
        sizes=tuple(sizes),
        packs=frozenset(packs),
        strengths=frozenset(strengths),
        condition=condition,
        title=frozenset(title_words),
        chosen=frozenset(chosen),
        head=frozenset(map(_word, head)) | frozenset(chosen),
        note=remarks,
        service=bool(_SERVICE.search(name)),
        forms=tuple(
            frozenset(value for value, pattern in form.items() if pattern.search(whole))
            for form in _FORMS
        ),
        plugs=tuple(_plug(m[0]) for m in _PLUG.finditer(whole)),
        technical=any(c.isdigit() for c in choice) and not remarks & _SHADE,
        plain=any(p.strip().lower() in {"standard", "regular", "basic"} for p in options),
        picks=tuple(frozenset(_TOKEN.findall(p)) for p in picked),
        order=tuple(_word(w) for w in _TOKEN.findall(choice) if w not in STOP),
        runs=frozenset(
            "".join(words[i : i + n]) for n in (2, 3, 4) for i in range(len(words) - n + 1)
        ),
    )


def _join(words: Sequence[str], other: Sequence[str]) -> Sequence[str]:
    """``words`` with neighbours joined where the other name writes them as one word.

    "HD 650" / "HD650", "leave in" / "leavein", "multi blender" / "multiblender".
    """
    whole = set(other)
    out: list[str] = []
    i = 0
    while i < len(words):
        for n in (4, 3, 2):
            joined = "".join(words[i : i + n])
            if i + n <= len(words) and len(joined) >= 3 and joined in whole:
                out.append(joined)
                i += n
                break
        else:
            out.append(words[i])
            i += 1
    return out


def _joined(a: NameFacts, b: NameFacts) -> tuple[Sequence[str], Sequence[str]]:
    """The words of both names, neighbours joined where the other name joins them."""
    if a.runs.isdisjoint(b.words) and b.runs.isdisjoint(a.words):
        return a.words, b.words
    wa = _join(a.words, b.words)
    wb = _join(b.words, wa)
    return _join(wa, wb), wb


def _initials(short: set[str], long: Sequence[str], missing: set[str]) -> set[str]:
    """Words of ``long``, all ``missing`` from the other name, that ``short`` abbreviates."""
    out: set[str] = set()
    for word in short:
        n = len(word)
        if 2 <= n <= 4 and word.isalpha():
            for i in range(len(long) - n + 1):
                run = long[i : i + n]
                if (
                    all(len(w) > 2 and w in missing | STOP for w in run)
                    and "".join(w[0] for w in run) == word
                ):
                    out |= {word, *run}
    return out


def _typo(a: str, b: str) -> bool:
    """One letter apart, or one stem ("highlight" / "highlighter"); never for known words."""
    if any(ch.isdigit() for ch in a + b) or a[0] != b[0]:
        return False
    if any(w in TYPE or w in VARIANT or w in COLOR or w in ACCESSORY for w in (a, b)):
        return False
    if any(re.fullmatch(rf"(?:{_LETTERED}|letter|size)[a-z]", w) for w in (a, b)):
        return False  # "vitamin C" / "vitamin E"
    short, long = sorted((a, b), key=len)
    if len(short) < 5:
        return False
    stem = 0
    while stem < len(short) and short[stem] == long[stem]:
        stem += 1
    if stem >= 6 and len(long) - stem <= 3:
        return True
    if len(long) - len(short) > 1 or len(short) < 6:
        return stem == len(short) and len(long) - len(short) == 1
    rest_a, rest_b = a[stem:], b[stem:]
    return rest_a[1:] == rest_b[1:] or rest_a[1:] == rest_b or rest_a == rest_b[1:]


def _is_code(word: str) -> bool:
    """A model code: letters and digits in one word of four or more ("BES870XL")."""
    return len(word) >= 4 and _mixed(word) and not re.match(r"gen|\d+-?pin", word)


@dataclass(frozen=True)
class Listing:
    """The text of one listing that is read here."""

    brand: str
    title: str
    options: tuple[str, ...] = ()
    sku: str = ""


_BRAND_NOISE = _w(
    "the and of by co inc llc ltd usa us dr la le les st saint de beauty skincare skin care",
    "cosmetics organics labs lab company brand official",
)


@lru_cache(maxsize=65536)
def _brand_words(text: str) -> tuple[str, ...]:
    return tuple(t for t in _TOKEN.findall(fold(text)) if t not in _BRAND_NOISE)


def _other_brand(a: Listing, b: Listing) -> bool:
    """Both state a brand, the brands share no word, and neither is in the other's title."""
    if a.brand == b.brand:
        return False
    wa, wb = _brand_words(a.brand), _brand_words(b.brand)
    ja, jb = "".join(wa), "".join(wb)
    if not ja or not jb or set(wa) & set(wb) or ja.startswith(jb) or jb.startswith(ja):
        return False
    return ja not in "".join(_brand_words(b.title)) and jb not in "".join(_brand_words(a.title))


@dataclass(frozen=True)
class Check:
    verdict: Verdict
    reason: str

    @property
    def ok(self) -> bool:
        return self.verdict == SAME


def _show(words: Iterable[str]) -> str:
    return " ".join(f'"{w}"' for w in sorted(set(words)))


def _rounded(size: Size, facts: NameFacts, loose: list[Size]) -> bool:
    """A length written twice, once rounded ("2 m (6 ft)"), where the other one agreed."""
    return size.dim == "len" and any(
        s.dim == "len" and s not in loose and abs(s.value - size.value) <= 0.12 * s.value
        for s in facts.sizes
    )


def _sizes(a: NameFacts, b: NameFacts) -> Check | None:
    """A conflict, or a size or pack only one name states, or ``None`` when they agree."""
    loose_a = [s for s in a.sizes if not any(same_size(s, t) for t in b.sizes)]
    loose_b = [t for t in b.sizes if not any(same_size(s, t) for s in a.sizes)]
    loose_a = [s for s in loose_a if not _rounded(s, a, loose_a)]
    loose_b = [t for t in loose_b if not _rounded(t, b, loose_b)]
    comparable = [(s, t) for s in loose_a for t in loose_b if same_size(s, t) is False]
    # "9.6 oz" / "9.2 oz, 295 ml": one of two stated sizes still contradicts the other name.
    comparable += [
        (s, t)
        for s in a.sizes
        for t in b.sizes
        if (s in loose_a or t in loose_b)
        and s.dim == t.dim
        and s.dim in ("vol", "mass", "oz")
        and not same_size(s, t)
    ]
    if comparable:
        s, t = comparable[0]
        return Check(CONFLICT, f"sizes differ: {s.text} / {t.text}")
    if a.packs and b.packs and a.packs != b.packs:
        shown = " / ".join(",".join(map(str, sorted(p))) for p in (a.packs, b.packs))
        return Check(CONFLICT, f"pack counts differ: {shown}")
    if loose_a and loose_b:
        return Check(NO_SIZE, f"sizes cannot be compared: {loose_a[0].text} / {loose_b[0].text}")
    loose = loose_a or loose_b
    if loose:
        return Check(NO_SIZE, f"only one name states {loose[0].text}")
    if a.packs != b.packs:
        only = sorted(a.packs or b.packs)[0]
        return Check(NO_SIZE, f"only one name states a count of {only}")
    return None


_SUN = _w("sunscreen sun uv sunstick")


def _strengths(a: NameFacts, b: NameFacts, evidence: Evidence) -> Check | None:
    for kind in sorted({k for k, _ in a.strengths | b.strengths}):
        sa = {v for k, v in a.strengths if k == kind}
        sb = {v for k, v in b.strengths if k == kind}
        if sa == sb:
            continue
        label = "SPF" if kind == "spf" else kind
        if sa and sb:
            both = " / ".join(",".join(f"{v:g}" for v in sorted(s)) for s in (sa, sb))
            return Check(CONFLICT, f"strengths differ ({label}): {both}")
        # A store may leave the SPF out of a sunscreen's name; without that word, and for
        # a percentage or a dose, it tells two products of one line apart.
        silent = b if sa else a
        if kind == "spf" and evidence == "identifier" and set(silent.words) & _SUN:
            continue
        return Check(CONFLICT, f"only one name states a strength ({label})")
    return None


def _generic(facts: NameFacts) -> frozenset[str]:
    """Words of the category this name may add: "espresso" next to "machine", not a shade."""
    words = GENERIC - facts.chosen
    if not {"machine", "maker", "grinder"} & set(facts.words):
        words -= {"espresso", "coffee"}
    return words


def _direction(words: Sequence[str]) -> frozenset[str]:
    """What stands before "to": "female RCA to male XLR"."""
    return frozenset(words[: words.index("to")]) - STOP if "to" in words else frozenset()


def _choices(
    a: NameFacts, b: NameFacts, only_a: set[str], only_b: set[str], evidence: Evidence
) -> Check | None:
    """Options that pick differently: "Red" / "Rose", or "MC01" / "MC01SE" of one list."""
    differ = Check(CONFLICT, f"options differ: {_show(a.chosen)} / {_show(b.chosen)}")
    own_a, own_b = only_a & a.chosen, only_b & b.chosen
    if own_a and own_b:
        return differ
    # "Tracer (Black)" and "Tracer (Silver)", whatever colours the other options have.
    if (a.note - b.note) & COLOR and (b.note - a.note) & COLOR:
        return Check(CONFLICT, f"option notes differ: {_show(a.note)} / {_show(b.note)}")
    notes_a, notes_b = a.note - {*b.note, *b.words}, b.note - {*a.note, *a.words}
    if (evidence == "name" and notes_a and notes_b) or (
        set(a.order) & set(b.order) and ((notes_a and a.technical) or (notes_b and b.technical))
    ):
        return Check(CONFLICT, f"option notes differ: {_show(notes_a)} / {_show(notes_b)}")
    # "Lemon hand / Vanilla soap" and "Vanilla hand / Lemon soap".
    if (
        len(a.picks) == len(b.picks) > 1
        and set(a.picks) != set(b.picks)
        and frozenset().union(*a.picks) == frozenset().union(*b.picks)
    ):
        return differ
    # "34 / 32" and "32 / 34", "Black/Silver" and "Silver/Black".
    if a.order != b.order and sorted(a.order) == sorted(b.order):
        swapped = [x for x, y in zip(a.order, b.order, strict=True) if x != y]
        if all(w in COLOR or any(c.isdigit() for c in w) for w in swapped):
            return Check(CONFLICT, f"options in another order: {_show(swapped)}")
    # Words both titles print, picked by one option only.
    listed = (a.title & b.title) - STOP
    pick_a, pick_b = (a.chosen - b.chosen) & listed, (b.chosen - a.chosen) & listed
    if not pick_a and not pick_b:
        return None
    if a.chosen and b.chosen:
        both = a.chosen - b.chosen and b.chosen - a.chosen
        telling = any(w in VARIANT or any(c.isdigit() for c in w) for w in pick_a | pick_b)
        return differ if both or telling or evidence == "name" else None
    if evidence == "name":
        return Check(CONFLICT, f"only one name states the option: {_show(pick_a | pick_b)}")
    return None


_DEPTH = _w("deep dark pale fair")


def _forms(a: NameFacts, b: NameFacts) -> Check | None:
    """Both names state a form ("in-ear", "closed", "custom") and not the same one."""
    for x, y in zip(a.forms, b.forms, strict=True):
        if x and y and not x & y:
            return Check(CONFLICT, f"forms differ: {_show(x)} / {_show(y)}")
    return None


def _plugs(a: NameFacts, b: NameFacts, evidence: Evidence) -> Check | None:
    """Other plugs, or the same ones the other way round."""
    if len(a.plugs) < 2 or len(b.plugs) < 2 or a.plugs == b.plugs:
        return None
    if len(a.plugs) == len(b.plugs) or evidence == "name":
        return Check(CONFLICT, f"plugs differ: {' '.join(a.plugs)} / {' '.join(b.plugs)}")
    return None


def _unknown(words: set[str], own: NameFacts, other: NameFacts, spare: bool) -> set[str]:
    """Words of one name, missing from the other, that may name another product."""
    known = SOFT | DESCRIBES | _generic(own)
    if other.plain or other.chosen & own.chosen:  # "Standard" and "Performance"
        known -= own.chosen
    if not set(other.words) & TYPE & other.head:
        known |= TYPE - _SPINOFF  # "The One" / "The One Restorative Cream"
    after_with = set(own.words) - own.head
    known -= after_with - _AFTER_WITH  # "Phonostage" and "Phonostage with Headphone Amp"
    # A shade that the other name leaves open is no contradiction; the shelf decides.
    silent = not other.order and not other.plain and not set(other.words) & COLOR
    picked = own.chosen - own.title
    return {
        w
        for w in words
        if (w in _SPARE and not spare)
        or (
            w not in known
            and w not in _SPARE
            and not (w in after_with and w in _AFTER_WITH)
            and not (silent and (w in picked or w in COLOR - _DEPTH))
        )
    }


def check(a: Listing, b: Listing, evidence: Evidence = "identifier") -> Check:
    """Whether the names of two listings state the same product."""
    brands = (a.brand, b.brand)
    if _other_brand(a, b):
        return Check(CONFLICT, f"brands differ: {a.brand} / {b.brand}")
    fa = read(a.title, a.options, brands)
    fb = read(b.title, b.options, brands)
    if fa.service or fb.service:
        return Check(CONFLICT, "a warranty, plan or gift card, not a product")
    if not fa.words or not fb.words:
        return Check(CONFLICT, "a listing without a name")
    state_a = fa.condition | _sku_condition(a.sku)
    state_b = fb.condition | _sku_condition(b.sku)
    if state_a != state_b and not state_a & state_b:
        shown = " / ".join(", ".join(sorted(c)) or "new" for c in (state_a, state_b))
        return Check(CONFLICT, f"conditions differ: {shown}")
    if forms := _forms(fa, fb):
        return forms
    sizes = _sizes(fa, fb)
    if sizes and sizes.verdict == CONFLICT:
        return sizes
    strengths = _strengths(fa, fb, evidence)
    if strengths:
        return strengths
    wa, wb = _joined(fa, fb)
    if plugs := _plugs(fa, fb, evidence):
        return plugs
    choices = _choices(fa, fb, set(wa) - set(wb), set(wb) - set(wa), evidence)
    if choices:
        return choices
    only_a = set(wa) - set(wb) - STOP
    only_b = set(wb) - set(wa) - STOP
    short = _initials(only_a, wb, only_b) | _initials(only_b, wa, only_a)
    only_a, only_b = only_a - short, only_b - short
    # A part number both stores publish is no extra information where one name prints it.
    skus = {_sku_text(a.sku), _sku_text(b.sku)}
    if len(skus) == 1:
        only_a, only_b = only_a - skus, only_b - skus
    both_spf = all(any(k == "spf" for k, _ in f.strengths) for f in (fa, fb))
    if both_spf:  # "SPF 50" says sunscreen already
        only_a, only_b = only_a - {"sunscreen"}, only_b - {"sunscreen"}
    if evidence == "identifier":
        for x in sorted(only_a):
            y = next((y for y in sorted(only_b) if _typo(x, y)), None)
            if y:
                only_a, only_b = only_a - {x}, only_b - {y}

    numbers_a = {w for w in only_a if any(c.isdigit() for c in w)}
    numbers_b = {w for w in only_b if any(c.isdigit() for c in w)}
    # "V3" / "3", "Mark II" / "2"
    same = {w for w in numbers_a if f"gen{w}" in numbers_b or w.removeprefix("gen") in numbers_b}
    same |= {w for w in numbers_b if f"gen{w}" in same or w.removeprefix("gen") in same}
    only_a, only_b = only_a - same, only_b - same
    numbers_a, numbers_b = numbers_a - same, numbers_b - same
    if numbers_a and numbers_b:
        return Check(CONFLICT, f"numbers differ: {_show(numbers_a)} / {_show(numbers_b)}")
    one = numbers_a | numbers_b
    if one and evidence == "name":
        return Check(CONFLICT, f"a number or model code in one name only: {_show(one)}")
    if plain := {w for w in one if not _is_code(w)}:
        return Check(CONFLICT, f"a number in one name only: {_show(plain)}")
    only_a, only_b = only_a - numbers_a, only_b - numbers_b

    variants = {w for w in only_a | only_b if w in VARIANT or w.startswith("sans")}
    if variants:
        return Check(CONFLICT, f"in one name only: {_show(variants)}")
    colors_a, colors_b = set(wa) & COLOR, set(wb) & COLOR
    if colors_a and colors_b and colors_a != colors_b:
        return Check(CONFLICT, f"colours differ: {_show(colors_a)} / {_show(colors_b)}")
    extras = (only_a & fa.head | only_b & fb.head) & ACCESSORY
    if extras:
        return Check(CONFLICT, f"in one name only: {_show(extras)}")
    types_a, types_b = set(wa) & TYPE & fa.head, set(wb) & TYPE & fb.head
    if both_spf:
        types_a, types_b = types_a - {"sunscreen"}, types_b - {"sunscreen"}
    if types_a and types_b and types_a != types_b:
        left, right = _show(types_a - types_b) or "-", _show(types_b - types_a) or "-"
        return Check(CONFLICT, f"product types differ: {left} / {right}")
    ground = {"espresso", "coffee"}
    if "grinder" in set(wa) & set(wb) and only_a & ground and only_b & ground:
        return Check(CONFLICT, f"names differ: {_show(only_a)} / {_show(only_b)}")
    only_a, only_b = only_a - _generic(fa), only_b - _generic(fb)
    if evidence == "name" and _direction(wa) != _direction(wb):
        return Check(CONFLICT, 'the words around "to" are swapped')
    soft = (only_a | only_b) & SOFT
    if evidence == "identifier" and not (only_a - SOFT and only_b - SOFT):
        only_a, only_b = only_a - SOFT, only_b - SOFT
    if only_a and only_b:
        return Check(CONFLICT, f"names differ: {_show(only_a)} / {_show(only_b)}")
    if evidence == "name" and (only_a or only_b):
        return Check(CONFLICT, f"in one name only: {_show(only_a | only_b)}")
    spare = bool(set(wa) & set(wb) & _ALWAYS_SPARE)
    unknown = _unknown(only_a | (soft & set(wa)), fa, fb, spare)
    unknown |= _unknown(only_b | (soft & set(wb)), fb, fa, spare)
    if unknown:
        return Check(CONFLICT, f"in one name only: {_show(unknown)}")
    if sizes:
        return sizes
    extra = only_a | only_b | soft
    return Check(SAME, f"only one name says {_show(extra)}" if extra else "names agree")
