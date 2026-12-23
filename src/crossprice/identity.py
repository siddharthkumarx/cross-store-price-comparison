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

Some words of one name only describe, but nothing in the names proves it: "flagship", or a
year under one part number. The verdict is a conflict then, and ``Check.only`` holds the
words, so that the caller can ask the prices and the shelves (D-025).

Read are the names: brand, title and options. Two more texts of a listing speak where the
name is silent: its page address ("salt-shaker-womens-polo") and its part number, for the
condition, a plug, a generation or "wireless" ("HADENYS-OB"). No price and no barcode is
read here.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import combinations, pairwise, permutations
from typing import Literal

Verdict = Literal["same", "conflict", "size not stated"]
Evidence = Literal["identifier", "name"]
SAME: Verdict = "same"
CONFLICT: Verdict = "conflict"
NO_SIZE: Verdict = "size not stated"


def _w(*lines: str) -> frozenset[str]:
    return frozenset(" ".join(lines).split())


# Words without meaning for identity. All lists hold words as ``_word`` writes them, without
# the plural: "series" is "serie".
STOP = _w(
    "a an and the with for by of in on to from or at as is it its your our default title",
    "edition version model serie style type aka discontinued past preorder us",
)
# What a store adds to describe an item. Without a barcode or part number even these count.
# Not "premium": it praises one product and names the better of two others.
SOFT = _w(
    "closed balanced unbalanced wireless wired bluetooth replacement spare part accessory",
    "universal luxury flagship desktop portable original official exclusive",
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
    "dac amplifier preamplifier phonostage phono stage streamer streaming server music",
    "network player digital audio integrated stereo usb noise cancelling reference",
    "carrying leather pu silicon silicone braided class module",
    "true open back semi around ear tesla ribbon gaming inline moving magnet coil mm mc",
    "direct drive belt otl resolution end hifi audiophile desk disc",
    "boiler heatexchanger",
)
# What kind of device it is. Between names alone one of them counts too, but the shelf may
# answer (``Check.only``). Of the words that only one of two names says, these never told two
# products of one store apart that cost the same.
KIND = _w(
    "flagship universal hybrid tribrid quadbrid balanced desktop standalone transportable modular",
    "integrated reference gaming usb phono magnet semi tube dac preamplifier streamer network",
    "music dualboiler singleboiler heatexchanger",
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
    r"blem(?:ished)?|dented box|damaged box|grade[\s-]+[b-d]|as[\s-]is|"
    r"(?:freight|shipping|box|cosmetic(?:ally)?|factory)[\s-]+(?:damaged?|defect(?:s|ive)?)",
    "used": r"pre[\s-]?(?:owned|loved)|(?<!re)used|trade[\s-]?in|"
    r"(?:customer|store)[\s-]+returns?|returned",
    # "LCD Display" is a part of the thing, "- Display" and "Display Model" its state.
    "demo": r"demo(?: (?:unit|model))?|floor[\s-]+(?:model|sample)|ex[\s-]+display|"
    r"display[\s-]+(?:model|unit|sample|piece)|(?<=[(\[\x1f-])\s*display(?=[)\]\s]*(?:$|[,\x1f]))",
    "like new": r"like[\s-]new",
}
_CONDITION = re.compile(
    r"(?:\b|(?<=[(\[\x1f-])(?=\s))(?:"
    + "|".join(f"(?P<c{i}>{p})" for i, p in enumerate(_CONDITIONS.values()))
    + r")\b"
)
# A part number or a page address can state the condition: "FOC-HADENYS-OB".
_CODE_CONDITION = {
    "ob": "open box", "openbox": "open box", "bstock": "b-stock", "blem": "b-stock",
    "refurb": "refurbished", "refurbished": "refurbished", "renewed": "refurbished",
    "rfb": "refurbished",
    "used": "used", "preowned": "used", "demo": "demo",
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
    r"open[\s-](?:back(?:ed)?|air)|planar[\s-]magnetic|balanced[\s-]armature|"
    r"(?:high|ultra)[\s-]res(?:olution)?|hi[\s-]?(?:fi|res)|pre[\s-]order)\b"
)
# Properties whose values exclude each other. Both names state one, and not the same: conflict.
_FORMS = tuple(
    {value: re.compile(rf"\b(?:{pattern})\b") for value, pattern in form.items()}
    for form in (
        {
            "in-ear": r"in[\s-]ear|iems?|ciems?|ear\s?buds?|earphones?|true[\s-]wireless|tws",
            "over-ear": r"over[\s-](?:the[\s-])?ear|around[\s-]ear|circumaural",
            "on-ear": r"on[\s-]ear|supra-?aural",
        },
        {"open": r"open(?![\s-]*box)", "closed": "closed"},
        {"semi": r"semi[\s-]*auto\w*", "super": r"(?:super|fully)[\s-]*auto\w*"},
        {
            "single boiler": r"single[\s-]boiler",
            "dual boiler": r"(?:dual|double)[\s-]boiler",
            "heat exchanger": r"heat[\s-]exchang\w*",
        },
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
    "plus pro max ultra elite se le evo touch impress pid limited special anniversary custom",
    "collector signature gift value matte glossy satin shimmer waterproof",
    "trial discovery petite micro riche reserve extrait toilette cologne absolu liter",
    "decaf queen king minus free only retinol retinal retinoid aha bha salicylic glycolic benzoyl",
)
COLOR = _w(
    "black white gray silver gold rose pink red berry coral peach orange yellow green blue navy",
    "teal purple plum violet brown bronze copper beige nude tan sand ivory clear transparent",
    "translucent fair olive golden pale dark deep burgundy stainless chrome graphite",
    "titanium champagne charcoal lavender turquoise mint cherry walnut oak rosewood",
)
# Sizes of clothes, as an option writes them.
_GARMENT = _w("xs s m l xl xxl xxs xxxl 2xl 3xl 4xl small medium large xsmall xlarge xxlarge")
# Generic words of a category: one name may leave them out even without a barcode.
GENERIC = _w(
    "espresso coffee machine maker automatic headphone audiophile dynamic driver stereo",
    "portable magnetic planar armature electrostatic",
)

_TELLING = VARIANT | COLOR | TYPE | ACCESSORY
# A number that may describe: the year of a revision, the pins of a plug.
_OPEN_NUMBER = re.compile(r"(?:19|20)\d\d|\dpin")

# As generic as those under an equal barcode or part number. Between names alone a "headset"
# is the headphone with a microphone, and "High Fidelity" may be a model of its own.
_LOOSE = _w("headset highfidelity")

_NUM = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d{1,3}(?:,\d{3})+(?!\d)|\d+(?:[.,]\d+)?|\.\d+)"
_UNITS: dict[str, tuple[str, float]] = {}
_UNIT_NAME: dict[str, str] = {}  # "inches" is written "in"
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
        _UNIT_NAME[_name] = "oz" if _dim == "oz" or _name.startswith("fl") else _names.split()[0]
_IMPERIAL = _w("in ft yd")
_WORD_UNITS = sorted((u for u in _UNITS if u.isalpha() and u != "in"), key=len, reverse=True)
_SIZE = re.compile(
    rf"(?<![\w.,/])(?:(?P<k>\d+)\s*[x*]\s*)?(?P<n>{_NUM})\s*-?\s*"
    rf"(?P<u>fl\.?\s*oz\b|fluid\s+ounces?\b|(?:{'|'.join(_WORD_UNITS)})(?![a-z0-9])|"
    # "in" is an inch only when it cannot be the word: "12in", "12 in.", never "2 in 1".
    r"(?<=\d)in\b(?!\s*-?\s*(?:\d+(?![\w.])|one\b))|in\.|in\b(?=\s*(?:$|[,)/x]))|\"|'(?!\w))\.?"
    # "50 ml x 2" is two of them, "60 in x 24 in" a table top.
    rf"(?:\s*[x*]\s*(?P<k2>\d+)(?![\w.]|\s*-?\s*(?:[\"'x*]|(?:in|{'|'.join(_WORD_UNITS)})\b)))?"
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
    # "Set of 2" is a count, "Set 2" the second set.
    rf"\b(?:(?:pack|set|box|case|bundle|lot)\s*of|pack|quantity|qty)\s*(?P<of>\d+)\b(?!\s*[.%])|"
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


def _plus(sign: re.Match[str]) -> str:
    """A last "+" is "plus", but "SPF 50+" and "PA++" say no more than without it."""
    return " " if re.search(r"\b(?:spf|pa)\W*\d*$", sign.string[: sign.start()]) else " plus "


Rules = tuple[tuple[re.Pattern[str], str | Callable[[re.Match[str]], str]], ...]


def _rules(*rules: tuple[str | re.Pattern[str], str | Callable[[re.Match[str]], str]]) -> Rules:
    return tuple((re.compile(pattern), new) for pattern, new in rules)


def _apply(rules: Rules, text: str) -> str:
    for pattern, new in rules:
        text = pattern.sub(new, text)
    return text


_AS_WRITTEN = _rules(
    (r"(?<=[\u2122\u00ae\u00a9)\]])\+(?=[\s,|)]|$)", " plus "),  # "Hydra(TM)+"
    (r"(?<=\d)[\u00ba\u02da]", "\u00b0"),
)
_FRACTION = re.compile(r"(?<=\d)(?=[\u00bc-\u00be\u2150-\u215e])")
_FOLDED = _rules(
    (r"(?<=\w)'s\b", "s"),  # "Men's" and "Mens", "70's" and "70s"
    (r"(?<![a-z\d])([a-g])\s?[#\u266f]", r"\1 sharp"),  # keys of instruments
    (r"(?<![a-z\d])([a-g])\u266d", r"\1 flat"),
    (r"\bw/o\b(?!-)", " without "),  # not "w/O-Ring"
    (r"\bw/(?=\s|\w)", " with "),
    (r"(?<=\d),(?=\d{3}(?!\d))", ""),  # "$1,500" is one number
    (r"(?<![^\s(])-\s?(?=\d+\s*(?:\u00b0|deg))", " minus "),  # "-20 degrees"
    # "Bello+", "Vario W+" and "Sling 4+" name another model; "Oil + Milk" is "and".
    (r"(?<!spf)(?<=\w)\s?\+(?=\s*(?:$|[,|;()\[\]]|-\s))", _plus),
    (r"\b(?!spf|pa)([a-z]+\d+[a-z\d]*)\+(?![a-z\d])", r"\1 plus "),
    (r"(?<=[^\W\d_])\+(?!\w)", " plus "),
    (r"\s\+\s", " and "),
)


def fold(text: str) -> str:
    """Lower case, accents and marks removed, fractions kept ("½" becomes "1/2").

    Letters of other scripts are kept: a name that differs only in them must differ.
    """
    text = _FRACTION.sub(" ", _apply(_AS_WRITTEN, text).translate(_MARKS))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).translate(_MARKS)
    return _apply(_FOLDED, text.lower().translate(_LETTERS).replace("&", " and "))


@dataclass(frozen=True)
class Size:
    """One stated size. ``dim`` "oz" is an ounce that may be a volume or a weight."""

    dim: str
    value: float
    text: str
    unit: str = ""

    @property
    def imperial(self) -> bool:
        return self.unit in _IMPERIAL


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
    # The option is named "Standard" or "None", which says that there are others.
    plain: bool
    picks: tuple[tuple[str, ...], ...]
    kinds: tuple[str, ...]  # what each of ``picks`` is: a length, a number, clothes, words
    # Words that the name says more than once: "Pro Glass for iPhone 17 Pro".
    twice: frozenset[tuple[str, int]]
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


def _said(tokens: list[str], brand: list[str]) -> int:
    """How many tokens at the start spell the brand, in its own word order.

    "Focal Clear", "AudioTechnica AT2020" and "The Ordinary": 1, 1 and 2 tokens. "Black
    Reserve" by "Jack Black" does not start with its brand.
    """
    at = 0
    while True:
        begin = at
        while at < len(tokens) and tokens[at] in ("the", "and"):
            at += 1
        done = 0
        while at < len(tokens) and done < len(brand):
            n = next(
                (n for n in range(len(brand) - done, 0, -1)
                 if "".join(brand[done : done + n]) == tokens[at]),
                0,
            )  # fmt: skip
            if not n:
                break
            at, done = at + 1, done + n
            while at < len(tokens) and tokens[at] == "and" and done < len(brand):
                at += 1
        if not done:
            return begin


@lru_cache(maxsize=4096)
def _brand_spellings(brand: str) -> tuple[list[str], ...]:
    """The words of a brand, as written and as :func:`_spell` leaves them: of "HiFi Rose" the
    title keeps "rose"."""
    texts = {fold(brand), _spell(fold(brand))}
    return tuple([t for t in _TOKEN.findall(x) if t not in ("the", "and")] for x in texts)


def _strip_brand(tokens: list[str], brands: Iterable[str]) -> list[str]:
    """Without the brand at the start ("Focal Clear Mg") or after "by": maybe nothing."""
    written = [words for brand in brands for words in _brand_spellings(brand)]
    known = {w for words in written for w in words}
    out = tokens[max((_said(tokens, words) for words in written), default=0) :]
    for i in range(len(out) - 1, 0, -1):
        if out[i - 1] == "by" and all(t in known for t in out[i:]):
            return out[: i - 1]
    return out


# Where a title or an option starts a new thought.
_PART = re.compile(r"([|()\[\]\x1f]|\s-\s)")


def _parts(text: str, brands: Iterable[str]) -> list[list[str]]:
    """The words of each part, without the brand: "Focal Clear | Headphone - Focal" by Focal
    says "clear" and "headphone". A name, an option or a bracket that is nothing but the
    brand keeps its words."""
    pieces = _PART.split(text)
    whole = [_TOKEN.findall(piece) for piece in pieces[::2]]
    out = []
    for mark, words in zip(["", *pieces[1::2]], whole, strict=True):
        bare = _strip_brand(words, brands)
        out.append(bare or (words if mark in ("(", "[", "\x1f") else []))
    return [p for p in out if p] or whole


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
        unit = re.sub(r"[\s.]", "", m["u"])
        dim, factor = _UNITS[unit]
        if dim in ("cup", "person", "group") and _value(m["n"]) > 1900:
            return m[0]  # "2026 Cup"
        # "0/3M" and "3/6M" are ages of baby clothes, not fractions of a metre.
        if "/" in m["n"] and dim in ("person", "group", "volt", "watt", "ohm") + (
            ("len", "mass", "vol") if factor in (1.0, 1000.0) else ()
        ):
            return m[0]
        one = Size(dim, _value(m["n"]) * factor, " ".join(m[0].split()), _UNIT_NAME[unit])
        if dim == "len" and any(abs(one.value - p) < 0.01 for p in _PLUG_SIZES):
            one = replace(one, dim="plug")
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
    # "Walnut (with balanced cable)" is more than "Walnut", and so is "Walnut (+ cable)".
    option = re.sub(r"(?i)\((with\s[^()]*|w/[^()]*|incl[^()]*)\)", r" \1 ", option)
    option = re.sub(r"\(\s*\+([^()]*)\)", r" bundle \1 ", option)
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


# "New" as a badge says nothing; "New Breakfast Tea" next to "Breakfast Tea" is another tea.
_BADGE = re.compile(
    r"[(\[]\s*new\s*!*\s*[)\]]|\bnew\s*!+|\bnew\s*[:|]|\bnew\s+-\s|[-|:]\s*new(?=\s*(?:$|[,|\x1f]))|"
    r"\bbrand[\s-]new\b|\bnew in box\b|\bnew (?:arrival|packaging|look)s?\b"
)


_SPELLED = _rules(
    (_BADGE, " "),
    (r"\b(?:super|fully)[\s-]+automatic\b", " automatic "),
    (r"\b(?:(?:active|adaptive)\s+)?noise[\s-]cancel\w*", " anc "),
    (r"\bear[\s-](pad|tip|cushion)(?=s?\b)", r"ear\1"),
    (r"\b(?:cushion )?ear(?:pad|cushion)(s?)(?: cushions?)?\b", r"earpad\1"),
    (r"\bpre[\s-]amp", "preamp"),
    (r"\b(?:dual|double)[\s-]boiler\b", " dualboiler "),
    (r"\bsingle[\s-]boiler\b", " singleboiler "),
    (r"\bheat[\s-]exchang(?:er|e)\b", " heatexchanger "),
    (r"\bhigh[\s-]fidelity\b", "highfidelity"),
    (r"\bgaming headset", "gaming headphone"),
    (_LETTERED + r"[\s-]+([a-z0-9])\b(?!\.\d)", r"\1\2"),
    (r"\bsize[\s-]+([a-z])\b", r"size\1"),
    (r"(?<=\s)-\s*([a-z])(?=\s*$)", r" letter\1 "),  # "Initial Necklace - W"
    (r"\b([a-z]+\d[a-z\d]*)-([a-z])\b", r"\1\2"),  # "C3L-A"
    (r"\b(\d+)[\s-]*pins?\b", r"\1pin"),
    (r"\bextra[\s-]+extra[\s-]+(large|small)\b", r"xx\1"),
    (r"\bextra[\s-]+(large|small)\b", r"x\1"),
    (r"\bph\b", " "),
    (r"\b(?:a\.k\.a\.?|aka)\s[^,;(|\x1f]*", " "),  # another name of the same thing
    (r"\b(headphone|earphone|iem|coffee|espresso)s?\s+edition\b", r" edition\1 "),
    (r"\bedt\b", " eau de toilette "),
    (r"\bedp\b", " eau de parfum "),
    (r"\bvolume l\b", "volume i"),
    (r"\bno\b[\s.]*(?=\d)", " "),  # "No. 28"
    (r"\b(?:no|without)[\s-]+([a-z]+)", r" sans\1 "),
    (r"\bnon[\s-]?([a-z]{3,})", r" sans\1 "),
    (r"\b([a-z])-(?=\s*(?:$|[,/)\x1f]))", r"\1 minus "),  # "Formula M-"
    (_NEUTRAL_PHRASE, lambda m: " headphone " if re.match(r"in[\s-]ear", m[0]) else " "),
    (_GEN, lambda m: f" gen{_ROMAN.get(m[1] or '', m[1] or m[2] or m[3])} "),
)


def _spell(text: str) -> str:
    """Phrases every store spells its own way, made one."""
    return _apply(_SPELLED, text)


@lru_cache(maxsize=65536)
def _word(word: str) -> str:
    if len(word) > 1 and word in _ROMAN:
        return "gen" + _ROMAN[word]
    if re.fullmatch(r"\d+\.\d+", word):  # "10.50" is "10.5"
        return word.rstrip("0").rstrip(".")
    if word.isdigit():  # "01" is "1", but the shades "0", "00" and "000" are three
        return word.lstrip("0") or word
    return _plural(word)


def _kind(option: str) -> str:
    """What an option is about: "len" for "2 m", "number" for "34", "garment", or "words"."""
    found = _measure(option)
    if found.sizes:
        return "+".join(sorted({s.dim for s in found.sizes}))
    words = _TOKEN.findall(option)
    if not _GARMENT.isdisjoint(words):
        return "garment"
    return "number" if any(c.isdigit() for w in words for c in w) else "words"


def _tells(word: str) -> bool:
    """A word that tells two things of one line apart: "pro", "black", "17"."""
    return word in VARIANT or word in COLOR or any(c.isdigit() for c in word)


def _twice(parts: list[list[str]]) -> frozenset[tuple[str, int]]:
    """The words a name says more than once, and how often.

    A part that only repeats what was said ("Green Leather Case for PB6 | Green Case") is
    no second mention. The longest part is read first: stores order the parts as they like.
    """
    if len(words := [w for part in parts for w in part]) == len(set(words)):
        return frozenset()
    counts: Counter[str] = Counter()
    for said in sorted(parts, key=lambda ws: (-len(ws), ws)):
        if not counts.keys() >= set(said):
            counts.update(said)
    return frozenset((w, n) for w, n in counts.items() if n > 1 and w not in STOP)


def _mixed(word: str) -> bool:
    return any(c.isdigit() for c in word) and any(c.isalpha() for c in word)


def _conditions(text: str) -> frozenset[str]:
    names = tuple(_CONDITIONS)
    found = {names[int((m.lastgroup or "c0")[1:])] for m in _CONDITION.finditer(text)}
    if "like new" in found:  # "Open Box (Like New)" is an open box
        found = (found - {"like new"}) or {"used"}
    return frozenset(found)


def _plug(text: str) -> str:
    """One spelling: "USB Micro B" is "Micro USB B", "(f)" is "female"."""
    word = re.sub(r"[\s()-]|type", "", text)
    small = next((k for k in ("micro", "mini") if k in word and "usb" in word), "")
    word = word.replace(small, "") + small if small else word
    return {"f": "female", "m": "male", "socket": "female", "jack": "male"}.get(word, word)


@lru_cache(maxsize=65536)
def _code_condition(code: str, named_open: bool) -> frozenset[str]:
    """The condition in a part number ("FOC-HADENYS-OB") or a page address ("node-open-1").

    The last word "open" says nothing when the name itself is of an "open" model.
    """
    words = [w for w in re.split(r"[^a-z\d]+", code.lower()) if w]
    pairs = [x + y for x, y in pairwise(words)]
    found = {_CODE_CONDITION[w] for w in (*words, *pairs) if w in _CODE_CONDITION}
    while words and words[-1].isdigit():
        words.pop()
    if words and words[-1] == "open" and not named_open:
        found.add("open box")
    return frozenset(found)


@lru_cache(maxsize=65536)
def _sku_words(sku: str) -> tuple[str, ...]:
    return tuple(_TOKEN.findall(fold(sku)))


def _sku_text(sku: str) -> str:
    return "".join(_sku_words(sku))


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
    # A title may list every size ("1 L / 2 L"): the option says which one this is. Sizes
    # the option is not one of ("Cable 10 ft", option 25 ft) are kept, and so is a size in
    # another unit than the option's ("Tape 1/2 in x 36 yd", option 36 yd).
    sizes = o.sizes + [s for s in n.sizes if not any(same_size(s, x) for x in o.sizes)]
    titled: dict[str, list[Size]] = {}
    for one in t.sizes:
        titled.setdefault(_FAMILY.get(one.dim, one.dim), []).append(one)
    for family, listed in titled.items():
        picks = [s for s in sizes if _FAMILY.get(s.dim, s.dim) == family]
        chosen_units = {x.unit for x in listed if any(same_size(x, s) for s in picks)}
        sizes += [
            x
            for x in listed
            if x.unit not in chosen_units and not any(same_size(x, s) for s in picks)
        ]
    strengths = o.strengths | n.strengths
    for kind in {k for k, _ in t.strengths}:
        values = {x for x in t.strengths if x[0] == kind}
        if len(values) == 1 or not values & strengths:
            strengths |= values
    packs = o.packs | n.packs
    if len(t.packs) == 1 or not packs:
        packs |= t.packs

    titled_parts = [[_word(w) for w in part] for part in _parts(t.rest, brands)]
    title_words = [w for part in titled_parts for w in part]
    # The shade "O" is written "0" as well, "O.5" as "0.5".
    zero = re.sub(r"\bo(?=\.\d)", "0", o.rest)
    chosen_parts = [["0" if w == "o" else _word(w) for w in p] for p in _parts(zero, brands)]
    # "X-R01 PLUS" of a title that says "X-R01/X-R01PLUS" is its "r01plus".
    chosen_parts = [list(_join(p, title_words)) for p in chosen_parts]
    chosen = [w for part in chosen_parts for w in part]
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
        plain=any(p.strip().lower() in {"standard", "regular", "basic", "none"} for p in options),
        twice=_twice(titled_parts + chosen_parts),
        picks=tuple(
            tuple(_word(w) for part in _parts(p, brands) for w in part if w not in STOP)
            for p in picked
        ),
        kinds=tuple(map(_kind, picked)),
        order=tuple(_word(w) for p in _parts(choice, brands) for w in p if w not in STOP),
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
                    run[0][0] == word[0]
                    and all(len(w) > 2 and w in missing | STOP for w in run)
                    and "".join(w[0] for w in run) == word
                ):
                    out |= {word, *run}
    return out


_ENDING = re.compile(r"(?:|e|s|es|y|er|ers|ed|ing|ings|ion|ions|al|or|ly|ish|en)")


def _typo(a: str, b: str) -> bool:
    """One letter apart, or one stem ("polish" / "polishing"); never for known words."""
    if a[0] != b[0] or any(ch.isdigit() for ch in a + b):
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
    if stem >= 5 and _ENDING.fullmatch(short[stem:]) and _ENDING.fullmatch(long[stem:]):
        return True
    if len(long) - len(short) > 1 or len(short) < 6:
        return False
    rest_a, rest_b = a[stem:], b[stem:]
    return rest_a[1:] == rest_b[1:] or rest_a[1:] == rest_b or rest_a == rest_b[1:]


def _is_code(word: str) -> bool:
    """A model code: letters and two digits or more in one word of four or more ("BES870XL")."""
    return (
        len(word) >= 4
        and any(c.isalpha() for c in word)
        and sum(c.isdigit() for c in word) > 1
        and not re.match(r"gen|\d+-?pin", word)
    )


@dataclass(frozen=True)
class Listing:
    """The text of one listing that is read here."""

    brand: str
    title: str
    options: tuple[str, ...] = ()
    sku: str = ""
    address: str = ""  # the last part of the product page's URL: often an older, fuller name


@dataclass(frozen=True)
class _Address:
    """What a page address says: "seville-orange-perfume-oil-30ml", "salt-shaker-womens-polo"."""

    sizes: tuple[Size, ...] = ()
    telling: frozenset[str] = frozenset()
    codes: frozenset[str] = frozenset()
    text: str = ""


# Letters and digits in one word that are no model: "gen2", "usb3", "4pin", "2nd", "10ft".
_NO_CODE = re.compile(r"(?:gen|usb|type|v|x+)\d+|\d+(?:pin|st|nd|rd|th|x|d|k|s|p|[a-z]{1,2})")


@lru_cache(maxsize=65536)
def _address(address: str) -> _Address:
    words = address.lower()
    if "copy" in words:  # "copy-of-…", "…-copy": the address of the page it was copied from
        return _Address(text=words)
    # "8-5-oz" is 8.5 oz
    words = re.sub(r"(?<!\d)(\d)-(\d{1,2})(?=-?(?:oz|fl|ml|mm|ft|in|inch|m)\b)", r"\1.\2", words)
    words = re.sub(r"(?<=\d)tm\b", "", words)  # "sfb-500-4tm" is "SFB-500.4(TM)"
    found = _measure(_spell(fold(words.replace("-", " "))))
    said = {_word(w) for w in _TOKEN.findall(found.rest)}
    codes = frozenset(w for w in said if _mixed(w) and not _NO_CODE.fullmatch(w))
    return _Address(tuple(found.sizes), frozenset(said & (VARIANT | COLOR)), codes, words)


# Whom a thing is made for: the men's and the women's polo of one print, at one price.
_WEARER = _w("men women")


def _addresses(a: Listing, b: Listing, fa: NameFacts, fb: NameFacts) -> tuple[Check | None, str]:
    """What only the page addresses say, where both names are silent: a conflict, or a doubt.

    A page keeps the address it was born with, so most of what only an address says (a
    colour, "bundle", "8-5-oz") describes the same thing. It counts when the prices differ
    too, which is for the caller to see.
    """
    xa, xb = _address(a.address), _address(b.address)
    if not (xa.sizes or xb.sizes or xa.telling or xb.telling or (xa.codes and xb.codes)):
        return None, ""
    named = {w for f in (fa, fb) for w in (*f.words, *f.runs, *f.note)}

    def hidden(said: frozenset[str], other: _Address) -> set[str]:
        spelled = "".join(_TOKEN.findall(other.text))
        return {w for w in said - named if w not in spelled}

    code_a, code_b = hidden(xa.codes - xb.codes, xb), hidden(xb.codes - xa.codes, xa)
    if code_a and code_b:  # one name, and the pages "4-port-hub-mc3g" and "4-port-hub-mac3"
        both = f"{_show(code_a)} / {_show(code_b)}"
        return Check(CONFLICT, f"the page addresses state other models: {both}"), ""
    words = hidden(xa.telling, xb) | hidden(xb.telling, xa)
    if words & _WEARER:
        return Check(CONFLICT, f"in one page address only: {_show(words)}"), ""
    if not fa.sizes and not fb.sizes and xa.sizes and xb.sizes:
        if not any(same_size(s, t) for s in xa.sizes for t in xb.sizes):
            both = f"{xa.sizes[0].text} / {xb.sizes[0].text}"
            return Check(CONFLICT, f"the page addresses state other sizes: {both}"), ""
    elif not fa.sizes and not fb.sizes and (xa.sizes or xb.sizes):
        return None, f"only one page address states {(xa.sizes or xb.sizes)[0].text}"
    return None, f"in one page address only: {_show(words)}" if words else ""


_AND = re.compile(r"\w\s+\+\s+\w")
_JOINS = re.compile(r"[+&/|,]|\s-\s|\band\b|\bw(?:ith)?\b", re.IGNORECASE)


def _added(a: Listing, b: Listing) -> Check | None:
    """ "Oil + Milk" is "Oil & Milk", but "Cell + Spray" is not "Cell Spray"."""
    texts = [
        re.sub(re.escape(x.brand or " "), " ", " ".join([x.title, *x.options]), flags=re.IGNORECASE)
        for x in (a, b)
    ]
    for x, y in (texts, reversed(texts)):
        if _AND.search(x) and not _JOINS.search(y):
            return Check(CONFLICT, 'only one name has a "+"')
    return None


# What a part number may state while the names are silent: "HE-R10D Wireless", "Mojo 2 (4.4mm)",
# "LCD5-XLR", "CFA-AXN-II". The generation is asked by its number, however it is written.
_CODE_TELLS = (
    re.compile(r"wireless|bluetooth"),
    re.compile(r"(?<![\d.])(?:2\.5|3\.5|4\.4|6\.3)(?=5?\s?mm|[^\w.]|$)"),
    re.compile(r"(?<![a-z])(?:xlr|rca)(?![a-z])"),
)


def _generations(code: str) -> set[str]:
    words = _TOKEN.findall(_spell(re.sub(r"[_/-]", " ", code)))
    return {w.removeprefix("gen") for w in map(_word, words) if re.fullmatch(r"gen\d+", w)}


def _short_forms(word: str) -> set[str]:
    """ "BLK", "SLV", "GRY": the first letter and two or more of the other consonants."""
    rest = re.sub("[aeiou]", "", word[1:])
    runs = (some for n in range(2, len(rest) + 1) for some in combinations(rest, n))
    return {word[0] + "".join(some) for some in runs}


_SHORT_COLOR = frozenset().union(
    *map(
        _short_forms,
        _w(
            "black white silver gold gray green brown pink purple orange yellow copper bronze",
            "titanium",
        ),
    )
)


def _within(short: str, word: str) -> bool:
    """The letters of one word in their order: "slv" in "silver", "catridge" in "cartridge"."""
    letters = iter(word)
    return short[:1] == word[:1] and all(c in letters for c in short)


def _names_color(code: str, words: Sequence[str]) -> bool:
    """Whether letters are short for a colour among the words, with the word before it or
    without: "sl" and "slv" for "silver", "sb" and "sblk" for "satin black"."""
    return any(
        w in COLOR
        and (_within(code, w) or (code[:1] == before[:1] and _within(code[1:] or "-", w)))
        for before, w in pairwise(["", *words])
    )


def _begins(code: str, words: Sequence[str]) -> bool:
    """ "seqt": two letters or more from the beginning of words in a row, "Series QT"."""
    return not code or any(
        word.startswith(code[:n]) and _begins(code[n:], words[i + 1 :])
        for i, word in enumerate(words)
        for n in range(2, min(len(code), len(word)) + 1)
    )


def _finish(mine: Listing, other: Listing, names: str) -> set[str]:
    """The colour, or the last words, of a part number that nothing else explains.

    "AXON-PRO-SILVER" and "AXON-PRO" may be two finishes of one name, and so may
    "Axon4-MKII-JadeGlow" and "AXON-4-MKII". Codes that end in a number ("-RSTC-60418") are
    every store's own, and what two letters mean ("-SB") only its shelf tells
    (:func:`color_letters`).
    """
    parts, theirs = (
        _TOKEN.findall(fold(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", x.sku))) for x in (mine, other)
    )
    known = [_word(w) for w in _TOKEN.findall(names)]
    letters = [w for x in theirs for w in re.findall("[a-z]{3,}", x)]

    def explained(word: str) -> bool:
        return (
            any(_within(_word(word), w) or (len(w) > 3 and w in word) for w in known)
            or any(_within(word, w) or _within(w, word) for w in letters)
            or word in "".join(_TOKEN.findall(names))
            or _names_color(word, known)
            or _begins(word, known)
        )

    colors = [w for x in parts for w in re.findall("[a-z]+", x)]
    colors = [w for w in colors if _word(w) in COLOR or w in _SHORT_COLOR]
    said = set() if any(explained(w) for w in colors) else set(colors)
    while parts and (len(parts[-1]) == 1 or parts[-1] in _CODE_CONDITION or parts[-1] == "open"):
        parts.pop()
    end: set[str] = set()
    while parts and re.fullmatch("[a-z]{4,}", parts[-1]) and parts[-1] not in _NO_OPTION:
        if explained(parts[-1]):
            break
        end.add(parts.pop())
    # The words of the model come first, else all of the code is the store's own.
    return said | end if any(len(w) > 2 and explained(w) for w in parts) else said


def _letters(x: Listing) -> set[str]:
    """Two letters that stand alone in a part number: "sl" of "AXON-SL"."""
    return {w for w in _sku_words(x.sku) if re.fullmatch("[a-z]{2}", w)} - _CODE_CONDITION.keys()


def color_letters(mine: Listing, other: Listing, shelf: Iterable[Listing]) -> str:
    """Two letters that only one part number has and that mean a colour to its store, or "".

    "-SL" alone says nothing. But where the store writes "Silver" on every other product of
    the brand that has it (``shelf``), it says silver here too. Names that state a colour
    themselves have been compared already.
    """
    words = [*_words_of(mine), *_words_of(other)]
    if any(w in COLOR for w in words):
        return ""
    words += _sku_words(other.sku)
    for letters in sorted(_letters(mine)):
        if not any(_within(letters, w) or letters in w for w in words):
            uses = [_names_color(letters, _words_of(x)) for x in shelf if letters in _letters(x)]
            if uses and all(uses):
                return letters
    return ""


def _name_text(x: Listing) -> str:
    return fold(" ".join([x.brand, x.title, *x.options, x.address]))


def _words_of(x: Listing) -> list[str]:
    return [_word(w) for w in _TOKEN.findall(_name_text(x))]


def _one_form(sku_a: str, sku_b: str) -> bool:
    """Two numbers of one maker: "300-AX-4016-00" and "300-AX-4017-00".

    They are built alike and begin alike, and a group with a digit differs. A barcode in
    place of a part number counts too, but not one of a till ("2100000..."), and not a
    store's own word ("-USED", "-OPEN").
    """
    a, b = (re.findall(r"[a-z\d]+", fold(sku)) for sku in (sku_a, sku_b))
    form_a, form_b = (["".join("0" if c.isdigit() else "a" for c in g) for g in x] for x in (a, b))
    code_a, code_b = "".join(a), "".join(b)
    if form_a != form_b or len(code_a) < 6 or re.fullmatch(r"2\d{10,}", code_a):
        return False
    differ = [x for x, y in zip(a, b, strict=True) if x != y]
    if not differ or not all(any(c.isdigit() for c in x) for x in differ):
        return False
    alike = next(i for i, (x, y) in enumerate(zip(code_a, code_b, strict=True)) if x != y)
    return 2 * alike >= len(code_a)


def _part_numbers(a: Listing, b: Listing, named: set[str]) -> Check | None:
    """What the part numbers say differently, and neither name nor page address says."""
    code_a, code_b = (fold(x.sku).replace("bluetooth", "wireless") for x in (a, b))
    if code_a == code_b:
        return None
    if _one_form(a.sku, b.sku):
        both = f"{_show([a.sku])} / {_show([b.sku])}"
        return Check(CONFLICT, f"two part numbers of one maker: {both}")
    names = f"{_name_text(a)} {_name_text(b)}"
    said: set[str] = _finish(a, b, names) | _finish(b, a, names)
    for tells in _CODE_TELLS:
        if not tells.search(names):
            said |= set(tells.findall(code_a)) ^ set(tells.findall(code_b))
    known = {w.removeprefix("gen") for w in named} | set(re.findall(r"\d+", names))
    for mine, other in ((code_a, code_b), (code_b, code_a)):
        numbers = known | set(re.findall(r"\d+", other))
        said |= {f"generation {n}" for n in _generations(mine) - numbers}
    return Check(CONFLICT, f"only the part numbers say {_show(said)}") if said else None


def _marked(a: Listing, b: Listing) -> str:
    """One part number is the other one and a word for the condition: "Anser", "Anser-OPEN"."""
    short, long = sorted((_sku_words(x.sku) for x in (a, b)), key=len)
    rest = long[len(short) :] if short and long[: len(short)] == short else []
    return "".join(rest) if "".join(rest) in _CODE_CONDITION.keys() | {"open"} else ""


def _state(x: Listing, facts: NameFacts) -> frozenset[str]:
    """New, or the condition: as the name states it, else the part number or the address."""
    if facts.condition:
        return facts.condition
    named_open = bool(re.search(r"\bopen\b", x.title, re.IGNORECASE))
    return _code_condition(x.sku, named_open) | _code_condition(x.address, named_open)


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
    sized: bool = False  # both names state a size or a count, and the same one
    doubt: str = ""  # what only one page address says: it counts when the prices differ
    # The words of one name that alone speak against the pair, where a price and the shelves
    # of the stores can answer them: "flagship", "2024".
    only: frozenset[str] = frozenset()

    @property
    def ok(self) -> bool:
        return self.verdict == SAME


def _show(words: Iterable[str]) -> str:
    return " ".join(f'"{w}"' for w in sorted(set(words)))


def _rounded(size: Size, facts: NameFacts, loose: list[Size]) -> bool:
    """A length written twice, once rounded ("2 m (6 ft)"), where the other one agreed.

    Only in the other unit system: 30 and 32 inches are waist and inseam, not one length.
    """
    return size.dim == "len" and any(
        s.dim == "len"
        and s.imperial != size.imperial
        and s not in loose
        and abs(s.value - size.value) <= 0.12 * s.value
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


def _moved(a: NameFacts, b: NameFacts) -> Check | None:
    """The same option words in another order: does the order say something?

    Stores order their options as they like ("Black / Large", "Large / Black"), or write two
    as one ("2.5mm Plug / 2 m", "2 m 2.5mm Plug"). Two options of one kind are another
    matter: "34 / 32" is waist and inseam, "Navy / Red" the lid and the cup.
    """
    if len(a.picks) == len(b.picks) > 1 and sorted(a.picks) != sorted(b.picks):
        return Check(CONFLICT, "options pair the same words differently")
    many, text = (a, b.order) if len(a.picks) >= len(b.picks) else (b, a.order)
    found: Check | None = None
    for order in permutations(range(len(many.picks))):
        if tuple(w for i in order for w in many.picks[i]) != text:
            continue
        crossed = [
            many.picks[i] + many.picks[j]
            for i, j in combinations(order, 2)
            if i > j and many.kinds[i] == many.kinds[j] and many.picks[i] != many.picks[j]
        ]
        if not crossed:
            return None
        found = Check(CONFLICT, f"options in another order: {_show(crossed[0])}")
    if found:
        return found
    # "Black/Silver" and "Silver/Black", "12 x 24" and "24 x 12"; "145 Entice" is "Entice 145".
    swapped = [x for x, y in zip(a.order, b.order, strict=True) if x != y]
    if len([w for w in swapped if w.isdigit()]) > 1 or set(swapped) <= COLOR:
        return Check(CONFLICT, f"options in another order: {_show(swapped)}")
    return None


def _written_out(x: NameFacts, y: NameFacts) -> set[str]:
    """Options of one name that the other title writes out, and more than its own title does.

    "Foot Kit [Kit with Spacers]" and "Foot Kit (Kit with Spacers)".
    """
    return {w for p in x.picks if y.title.issuperset(p) and not x.title.issuperset(p) for w in p}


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
    known = (a.title | a.chosen) ^ (b.title | b.chosen)  # printed by one of the two names only
    notes_a, notes_b = (x.note - y.note - y.chosen - (y.title & known) for x, y in ((a, b), (b, a)))
    if (
        (notes_a and notes_b)
        # "(16 robots)" and "(16 robots, 3 hubs)": a note may be silent, not state another count
        or (a.note and b.note and any(c.isdigit() for w in a.note ^ b.note for c in w))
        or (
            set(a.order) & set(b.order) and ((notes_a and a.technical) or (notes_b and b.technical))
        )
    ):
        return Check(CONFLICT, f"option notes differ: {_show(notes_a)} / {_show(notes_b)}")
    if a.order != b.order and set(a.order) == set(b.order):
        # "S / XL / S" and "S / XL / XL": three things, picked one by one.
        if Counter(a.order) != Counter(b.order):
            return Check(CONFLICT, "options differ in how often they name one thing")
        if moved := _moved(a, b):
            return moved
    # Words both titles print, picked by one option only.
    listed = (a.title & b.title) - STOP
    pick_a = (a.chosen - b.chosen) & listed - _written_out(a, b)
    pick_b = (b.chosen - a.chosen) & listed - _written_out(b, a)
    if not pick_a and not pick_b:
        return None
    if a.chosen and b.chosen:
        both = a.chosen - b.chosen and b.chosen - a.chosen
        telling = any(w in VARIANT or any(c.isdigit() for c in w) for w in pick_a | pick_b)
        return differ if both or telling or evidence == "name" else None
    if evidence == "name" or a.plain or b.plain:
        return Check(CONFLICT, f"only one name states the option: {_show(pick_a | pick_b)}")
    return None


def _led(x: NameFacts) -> set[str]:
    """Words at the start of an option that the title repeats: "Concealer Atelier [Atelier 1]"."""
    out: set[str] = set()
    for pick in x.picks:
        for word in pick:
            if word not in x.title:
                break
            out.add(word)
    return out


def _titles(
    a: NameFacts, b: NameFacts, evidence: Evidence, printed: frozenset[str]
) -> Check | None:
    """What the titles say on their own, where the options of both cannot explain it."""
    both = (set(a.words) & set(b.words)) - printed
    again = [{w for w, _ in x.twice - y.twice if w in both} for x, y in ((a, b), (b, a))]
    for w in sorted(again[0] | again[1]):
        more = a if w in dict(a.twice) else b
        if _tells(w) and w not in more.chosen:
            return Check(CONFLICT, f"{_show([w])} stands twice in one name")
    # "Cat Tee | Dog and Cat Tee Cat" and "… Tee Dog": each says another word once more.
    if evidence == "name" and again[0] - again[1] and again[1] - again[0]:
        shown = f"{_show(again[0])} / {_show(again[1])}"
        return Check(CONFLICT, f"each name says another word twice: {shown}")
    if evidence == "name" and a.chosen and a.chosen == b.chosen:
        # Both pick "Ground for Espresso": the title "Two Bags, Espresso" still says more.
        for x, y in ((a, b), (b, a)):
            repeated = _led(x)
            if extra := (x.title - y.title) & x.chosen - repeated - STOP - DESCRIBES:
                return Check(CONFLICT, f"in one title only: {_show(extra)}")
    return None


# What fits an in-ear monitor does not fit a headphone.
_FITTED = _w("cable adapter adaptor case stand mount")


def _fits(a: NameFacts, b: NameFacts, evidence: Evidence) -> Check | None:
    """An accessory for in-ear monitors next to one for headphones."""
    if not a.title & b.title & _FITTED:
        return None
    in_a, in_b = "in-ear" in a.forms[0], "in-ear" in b.forms[0]
    other = b if in_a else a
    if in_a != in_b and (evidence == "name" or "headphone" in other.title):
        return Check(CONFLICT, "only one name says that it fits in-ear monitors")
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
        if (w in _SPARE and (not spare or w == "part"))
        or (
            w not in known
            and w not in _SPARE
            and not (w in after_with and w in _AFTER_WITH)
            and not (silent and (w in picked or w in COLOR - _DEPTH))
        )
    }


def _numbers(words: Iterable[str]) -> set[str]:
    return {w for w in words if any(c.isdigit() for c in w)}


@lru_cache(maxsize=65536)
def _printed_code(title: str, sku: str) -> frozenset[str]:
    """The words of a title that only spell out its own part number.

    "EPZ-X1-SK Ear Pads for the X1" says no more than "Ear Pads for the X1" next to a listing
    with the same part number. A word that means something by itself ("black") is no code.
    """
    parts = re.findall(r"[^\W_]+", sku)
    run = r"[\W_]*".join(map(re.escape, parts))
    if not parts or not re.search(rf"(?<![^\W_]){run}(?![^\W_])", title, re.IGNORECASE):
        return frozenset()
    words = {_word(w) for w in _TOKEN.findall(fold(sku))} | {_sku_text(sku)}
    return frozenset(words - VARIANT - COLOR - TYPE - ACCESSORY)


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
    state_a, state_b = _state(a, fa), _state(b, fb)
    if state_a != state_b and (evidence == "name" or not state_a & state_b):
        shown = " / ".join(", ".join(sorted(c)) or "new" for c in (state_a, state_b))
        return Check(CONFLICT, f"conditions differ: {shown}")
    if not state_a | state_b and (mark := _marked(a, b)):
        return Check(CONFLICT, f"conditions differ: one part number adds {_show([mark])}")
    if forms := _forms(fa, fb) or _fits(fa, fb, evidence):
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
    # A part number that both stores publish is no extra information where one title prints it.
    printed: frozenset[str] = frozenset()
    if a.sku and b.sku and _sku_text(a.sku) == _sku_text(b.sku):
        printed = _printed_code(a.title, a.sku) ^ _printed_code(b.title, b.sku)
    choices = _choices(fa, fb, set(wa) - set(wb), set(wb) - set(wa), evidence)
    if choices := choices or _titles(fa, fb, evidence, printed):
        return choices
    only_a = set(wa) - set(wb) - STOP
    only_b = set(wb) - set(wa) - STOP
    short = _initials(only_a, wb, only_b) | _initials(only_b, wa, only_a)
    only_a, only_b = only_a - short, only_b - short
    if printed:  # "U12t" in place of "U13t" is no printed part number, but another model
        only_a, only_b = (
            x if _numbers(y) else x - printed for x, y in ((only_a, only_b), (only_b, only_a))
        )
    both_spf = all(any(k == "spf" for k, _ in f.strengths) for f in (fa, fb))
    if both_spf:  # "SPF 50" says sunscreen already
        only_a, only_b = only_a - {"sunscreen"}, only_b - {"sunscreen"}
    if evidence == "identifier":
        for x in sorted(only_a):
            y = next((y for y in sorted(only_b) if _typo(x, y)), None)
            if y:
                only_a, only_b = only_a - {x}, only_b - {y}

    numbers_a, numbers_b = _numbers(only_a), _numbers(only_b)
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
    # A store may leave a model code out of the title; an option or a second code tells.
    coded = any(_is_code(w) for w in set(wa) & set(wb))
    if plain := {w for w in one if coded or not _is_code(w) or w not in fa.title | fb.title}:
        differ = Check(
            CONFLICT, f"a number in one name only: {_show(plain)}", only=frozenset(plain)
        )
        if not all(_OPEN_NUMBER.fullmatch(w) for w in plain):
            return replace(differ, only=frozenset())
    else:
        differ = None
    only_a, only_b = only_a - numbers_a, only_b - numbers_b
    # "Zen Signature MZ99" and "Zen Signature Balanced": each one says what the other does not.
    if one and (own := (only_b - _generic(fb) if numbers_a else only_a - _generic(fa)) - _LOOSE):
        return Check(CONFLICT, f"names differ: {_show(one)} / {_show(own)}")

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
    if evidence == "identifier":
        only_a, only_b = only_a - _LOOSE, only_b - _LOOSE
    # "2.5mm to 4.4mm Adapter" and "Adapter 2.5mm to 4.4mm": the plugs tell the direction.
    directed = len(fa.plugs) > 1 and fa.plugs == fb.plugs
    if evidence == "name" and not directed and _direction(wa) != _direction(wb):
        return Check(CONFLICT, 'the words around "to" are swapped')
    if only_a and only_b and (only_a | only_b) & (COLOR - DESCRIBES):
        return Check(CONFLICT, f"names differ: {_show(only_a)} / {_show(only_b)}")
    soft = (only_a | only_b) & SOFT
    if evidence == "identifier" and not (only_a - SOFT and only_b - SOFT):
        only_a, only_b = only_a - SOFT, only_b - SOFT
    if only_a and only_b:
        return Check(CONFLICT, f"names differ: {_show(only_a)} / {_show(only_b)}")
    if evidence == "name" and (only_a or only_b):
        differ = Check(CONFLICT, f"in one name only: {_show(only_a | only_b)}")
        if not (only_a <= KIND & fa.head - fa.chosen and only_b <= KIND & fb.head - fb.chosen):
            return differ
        differ = replace(differ, only=frozenset(only_a | only_b))
    if evidence == "identifier":
        spare = bool(set(wa) & set(wb) & _ALWAYS_SPARE)
        unknown = _unknown(only_a | (soft & set(wa)), fa, fb, spare)
        unknown |= _unknown(only_b | (soft & set(wb)), fb, fa, spare)
        if unknown:
            unknown |= differ.only if differ else set()
            open_words = frozenset() if unknown & _TELLING else frozenset(unknown)
            differ = Check(CONFLICT, f"in one name only: {_show(unknown)}", only=open_words)
    if sizes:
        return replace(differ, only=frozenset()) if differ else sizes
    doubt = ""
    if evidence == "name":
        hidden, doubt = _addresses(a, b, fa, fb)
        named = {w for f in (fa, fb) for w in f.words}
        if hidden := hidden or _part_numbers(a, b, named) or _added(a, b):
            return hidden
    if differ:
        return differ
    extra = only_a | only_b | soft
    if evidence == "identifier" and extra & COLOR:
        doubt = f"only one name says {_show(extra & COLOR)}"
    sized = bool(fa.packs and fb.packs) or all(
        any(s.dim != "plug" for s in f.sizes) for f in (fa, fb)
    )
    reason = f"only one name says {_show(extra)}" if extra else "names agree"
    return Check(SAME, reason, sized, doubt)
