"""Generic product names for public surfaces (owner decision, 9 Dec 2026).

The README, the dashboard and the visuals show a product by what it is, never by its
brand or line name: the product type from a fixed vocabulary, then its size, or its
option (shade) when it has no size, such as "Tinted lip filler, 15 ml". The data
files keep the stores' own text.

    generic_name("Macrene Actives Chria Tinted Lip Filler - 15ml", "Macrene Actives")
    -> "Tinted lip filler, 15 ml"

Only words of the vocabulary below reach the type, so no brand or line name can; an
option is shown only when it is short, plain and names none of the ``avoid`` terms
(the brands and store names a caller passes in).
"""

from __future__ import annotations

import csv
import re
import unicodedata
from collections.abc import Iterable
from pathlib import Path

from crossprice.match import strip_brand


def _list(*lines: str) -> list[str]:
    return " ".join(lines).split()


# Product nouns, folded, with the label shown. The rightmost one in a title is its type.
HEADS: dict[str, str] = {
    **{
        w: w
        for w in _list(
            "ampoule balm bar blanket blush booster bracelet bronzer brush butter candle "
            "cleanser cleaner comb compact concealer concentrate conditioner corrector "
            "crayon curler deodorant diffuser dryer elixir emulsion eraser essence "
            "exfoliant exfoliator eyeliner eyeshadow filler fluid foam foundation gel gloss "
            "hairspray headband highlighter hydrator jelly lipstick liner lotion mascara "
            "milk mist mitt moisturizer mousse necklace oil palette peel pen pencil perfume "
            "polish pomade powder primer refill remover ring roller salve scrub serum set "
            "shampoo sharpener soak soap sponge spray stain stick sunscreen supplement "
            "tincture tint tonic toner toothpaste tool tote treatment wand wash water wax "
            "whip shade color solution refiner cloth towel hat jacket sweater wallet "
            "file scraper cleanse grinder kettle dripper scale"
        )
    },
    **{w: w for w in _list("cuffs drops earrings glasses pads patches salts wipes capsules")},
    "cream": "cream",
    "creme": "cream",
    "masque": "mask",
    "mask": "mask",
    "masks": "masks",
    "moisturiser": "moisturizer",
    "parfum": "perfume",
    "edp": "perfume",
    "extrait": "perfume",
    "cologne": "cologne",
    "fragrance": "fragrance",
    "toilette": "eau de toilette",
    "kit": "set",
    "duo": "set",
    "trio": "set",
    "program": "set",
    "regimen": "set",
    "colour": "color",
    "bundle": "set",
    "collection": "set",
    "pad": "pads",
    "patch": "patches",
    "bag": "bag",
    "clip": "clip",
    "tea": "tea",
    "lipgloss": "lip gloss",
    "facewash": "face wash",
}
# Words kept directly before the type (at most two), such as "tinted lip" in
# "Tinted lip filler". A type word may also qualify the next one ("cream cleanser").
MODIFIERS: dict[str, str] = {
    **{
        w: w
        for w in _list(
            "lip eye face body hand hair foot nail night day tinted mineral sheet clay "
            "cleansing setting dry sugar sun scalp brow cheek makeup bath shower lash "
            "neck cuticle gift facial travel hydrating exfoliating micellar sleeping "
            "retinol vitamin overnight"
        )
    },
    "lips": "lip",
    "eyes": "eye",
}
_UNIT = {
    "ml": "ml",
    "l": "l",
    "g": "g",
    "gr": "g",
    "kg": "kg",
    "oz": "oz",
    "floz": "oz",
}
_COUNT = {
    "ct": "count",
    "count": "count",
    "pc": "pieces",
    "pcs": "pieces",
    "piece": "pieces",
    "pieces": "pieces",
    "pack": "pack",
    "pk": "pack",
    "sheets": "count",
    "capsules": "count",
    "caps": "count",
}
_NUM = r"\d+(?:[.,]\d+)?"
_SIZE = re.compile(
    rf"(?:(?P<k>\d+)\s*[x\u00d7]\s*)?(?P<n>{_NUM})\s*-?\s*"
    r"(?P<u>fl\.?\s*oz\.?|oz\.?|ml|mL|l|g|gr|kg|ct|count|pcs?|pieces?|pack|pk|sheets|"
    r"capsules|caps)(?![a-z])",
    re.IGNORECASE,
)
_SPF = re.compile(r"\bspf\s*(\d{1,3})?", re.IGNORECASE)
_NO_OPTION = {"", "default title", "default", "one size", "standard", "regular", "n/a", "none"}
# An option is shown only when every word is plain: a colour or tone, a size word, a
# metal, a number or a short shade code (such as "N2", "14k", "ST14.5").
OPTION_WORDS = frozenset(
    _list(
        "black white grey gray silver gold rose pink red berry coral peach orange yellow "
        "green blue navy teal purple plum violet brown bronze copper beige nude tan sand "
        "ivory cream clear natural light medium deep dark fair rich warm cool neutral "
        "olive golden pale soft bright matte shimmer satin sheer small large mini travel "
        "full size xs s m l xl xxl one and with unscented fragrance free shade tone no"
    )
)
_CODE = re.compile(r"^(?=.*\d)[a-z]{0,3}\d+(?:[.,]\d+)?[a-z]{0,2}$")
FALLBACK = "Product"


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)
    ).lower()


def _split(product: str) -> tuple[str, str]:
    """Title and option text: the option follows the last " - " (compare.display_name)."""
    title, sep, option = product.rpartition(" - ")
    return (title, option) if sep and title.strip() else (product, "")


def _num(text: str) -> str:
    value = float(text.replace(",", "."))
    return f"{value:g}"


def size(text: str) -> str:
    """The size in ``text``, normalised: metric first, then ounces, then a count."""
    best: tuple[int, str] | None = None
    for m in _SIZE.finditer(text):
        unit = re.sub(r"[\s.]", "", m["u"].lower())
        if unit in _UNIT:
            rank, out = (0 if _UNIT[unit] != "oz" else 1), f"{_num(m['n'])} {_UNIT[unit]}"
            if m["k"]:
                out = f"{m['k']} x {out}"
        elif unit in _COUNT:
            n = _num(m["n"])
            kind = _COUNT[unit]
            rank, out = 2, (f"pack of {n}" if kind == "pack" else f"{n} {kind}")
        else:  # pragma: no cover - the pattern only matches the units above
            continue
        if best is None or rank < best[0]:
            best = (rank, out)
    return best[1] if best else ""


def _words(text: str) -> list[str]:
    # Digits split runs of words: "SPF 30 Sunscreen" keeps "sunscreen" apart from "spf".
    return re.findall(r"[a-z]+|\d+", _fold(text).replace("&", " and "))


def product_type(product: str, brand: str = "") -> str:
    """The type phrase, such as "Tinted lip filler"; ``FALLBACK`` when none is known."""
    title, _ = _split(strip_brand(brand, product) if brand else product)
    for text in (title, product):
        words = _words(text)
        heads = [i for i, w in enumerate(words) if w in HEADS]
        if heads:
            i = heads[-1]
            phrase = [HEADS[words[i]]]
            j = i - 1
            while j >= 0 and len(phrase) < 3 and (words[j] in MODIFIERS or words[j] in HEADS):
                phrase.insert(0, MODIFIERS.get(words[j]) or HEADS[words[j]])
                j -= 1
            label = " ".join(dict.fromkeys(" ".join(phrase).split()))
            return label[:1].upper() + label[1:]
        if _SPF.search(text):
            return "Sunscreen"
    return FALLBACK


def _mentions(text: str, terms: Iterable[str]) -> bool:
    folded = f" {' '.join(_words(text))} "
    for term in terms:
        t = " ".join(_words(term))
        if t and f" {t} " in folded:
            return True
    return False


def generic_name(product: str, brand: str = "", avoid: Iterable[str] = ()) -> str:
    """A public name for a product: its type, then its size, or else its option.

    ``product`` is the stores' text (title, then " - " and the option, as in
    comparison.csv); ``brand`` is removed from it. ``avoid`` lists names an option
    must not contain (brands, store names): such an option is left out.
    """
    product = " ".join(str(product or "").split())
    terms = [t for t in (brand, *avoid) if t]
    kind = product_type(product, brand)
    if _mentions(kind, terms):
        # A brand named like a type ("Makeup Eraser"): keep the bare noun, if that is free.
        head = kind.split()[-1].capitalize()
        kind = FALLBACK if _mentions(head, terms) else head
    spf = _SPF.search(_split(product)[0]) or _SPF.search(product)
    if spf and spf[1] and kind != FALLBACK:
        kind += f" SPF {spf[1]}"
    elif spf and spf[1]:
        kind = f"Sunscreen SPF {spf[1]}"
    _, option = _split(product)
    found = size(option) or size(product)
    if found:
        return f"{kind}, {found}"
    for part in option.split(" / "):
        part = part.strip()
        words = re.findall(r"[^\s/+&-]+", _fold(part))
        if (
            part.lower() not in _NO_OPTION
            and 0 < len(words) <= 3
            and len(part) <= 24
            and all(w in OPTION_WORDS or _CODE.match(w) for w in words)
            and not _mentions(part, terms)
        ):
            shown = " ".join(w.lower() if _fold(w) in OPTION_WORDS else w for w in part.split())
            return f"{kind}, {shown}"
    return kind


def brands(data: Path) -> set[str]:
    """Every brand in the latest offers and comparison: the names a public text avoids."""
    out: set[str] = set()
    for name in ("offers.csv", "comparison.csv"):
        path = data / "latest" / name
        if path.exists():
            with path.open(encoding="utf-8", newline="") as fh:
                out |= {r["brand"].strip() for r in csv.DictReader(fh) if r.get("brand")}
    return {b for b in out if b}
