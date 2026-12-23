"""Find the same item at different retailers (docs/decisions.md D-009, D-011).

An **offer** is one variant at one retailer. Three matchers propose offer pairs
at two different retailers:

1. ``gtin``: equal GTIN-14 (exact; confidence 1.0).
2. ``mpn``: same normalised brand and same normalised SKU, where the SKU looks
   like a manufacturer part number: it has a digit, or it says more than a name does
   (:func:`lettered_pairs`, D-025).
3. ``fuzzy``: same normalised brand; a weighted overlap of model tokens and
   variant options, with number tokens (model numbers, sizes) required to agree
   and the price ratio as a sanity check.

Every proposed pair then has its names read (:mod:`crossprice.identity`, D-022): an
equal barcode is strong evidence, not proof. A barcode pair whose names state
different products is held as a conflict; one where a single store states the size
is held as "size not stated". Held pairs are listed apart and never compared.

Tiers 2 and 3 never look at GTINs, so their output can be scored against GTIN
truth (:mod:`crossprice.precision`). Their candidates are the pairs with a score, and
every pair whose names agree when they are read, which come first (D-024). A tier-2/3
pair is compared only when its names agree, its score reaches the tier's threshold, it
is the best candidate in both directions, and known GTINs do not disagree. Accepted
pairs are joined into products with at most one offer per retailer; everything else
above ``POSSIBLE_MIN`` is a possible match, written out but never compared.
"""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from functools import lru_cache
from itertools import combinations
from typing import Literal

from crossprice.gtin import normalize_gtin
from crossprice.identity import (
    CONFLICT,
    GENERIC,
    NO_SIZE,
    SAME,
    STOP,
    Check,
    Evidence,
    Listing,
    Verdict,
    check,
    color_letters,
    has_note,
    own_note,
    read,
)
from crossprice.models import OfferRow

Tier = Literal["gtin", "mpn", "fuzzy"]
TIER_RANK: dict[str, int] = {"gtin": 0, "mpn": 1, "fuzzy": 2}
POSSIBLE_MIN = 0.5
PRICE_RATIO_REJECT = 2.0
PRICE_RATIO_PENALTY = 1.5
# How far apart two prices may be while the names still say one thing: the less there is
# besides the names, the closer. Without a size in either name the gap may be the size nobody
# states ("Eye Cream" for 78 and for 49 dollars).
GAP_NO_SIZE: dict[str, float] = {"fuzzy": 1.1, "mpn": 1.25, "gtin": 1.5}
GAP_SIZED: dict[str, float] = {"fuzzy": 1.2, "mpn": 1.25, "gtin": 1.5}
GAP_NONE = 1.02  # rounding: 24.99 and 25
# The score counts words as they stand, and "50 ml" shares none with "1.7 fl oz". Two names
# that agree when they are read score at least this, before the price factor.
AGREED = 0.9

_LEGAL = {
    "inc", "llc", "ltd", "co", "corp", "corporation", "company", "gmbh", "srl", "spa",
    "usa", "us", "america", "intl", "international", "the", "official", "brand", "brands",
}  # fmt: skip
_STOP = {
    "a", "an", "and", "the", "with", "for", "by", "of", "in", "on", "to", "w", "x",
    "new", "edition", "version", "model", "series", "default", "title",
}  # fmt: skip
_UNITS = {
    "g", "kg", "mg", "ml", "l", "oz", "lb", "lbs", "mm", "cm", "m", "in", "inch", "ft",
    "w", "v", "mah", "pack", "pk", "ct", "pc", "pcs", "piece", "pieces", "cup", "cups",
    "qt", "gal", "hz", "khz", "ohm", "ohms", "db",
}  # fmt: skip
# Trailing words that brands add or drop ("Ilia" / "ILIA Beauty", "Tom Ford Beauty").
_BRAND_SUFFIX = {
    "beauty", "skincare", "skin", "care", "cosmetics", "organics", "botanicals",
    "parfum", "parfums", "science", "labs", "lab",
}  # fmt: skip
# Option values that mean "no option".
_NO_OPTION = {"default title", "default", "one size", "onesize", "os", "n/a", "na", "standard"}
_TOKEN = re.compile(r"[a-z0-9]+")
_MARKS = re.compile("[\u2122\u00ae\u00a9]")  # trade mark, registered, copyright
_OPTION_DETAIL = re.compile(r"\s*(\(|\s[-\u2013\u2014]\s|:\s).*$")


def fold(text: str) -> str:
    """Lower case, accents removed, ``&`` spelt out."""
    text = _MARKS.sub(" ", text)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return text.lower().replace("&", " and ").replace("+", " plus ")


def strip_brand(brand: str, title: str) -> str:
    """The title without a leading brand name, for display next to the brand.

    "Augustinus Bader" + "Augustinus Bader The Cream" gives "The Cream". Matching is
    not affected; titles that do not start with the brand are returned unchanged.
    """
    b = [w for w in _TOKEN.findall(fold(brand)) if w not in _LEGAL]
    if not b:
        return title
    words = list(re.finditer(r"\S+", title))
    for n in range(1, len(words)):
        head = "".join(_TOKEN.findall(fold(title[: words[n - 1].end()])))
        if head == "".join(b):
            rest = title[words[n].start() :].lstrip(" -:|·")
            return rest or title
        if len(head) > len("".join(b)):
            break
    return title


def brand_key(brand: str, aliases: Mapping[str, str] | None = None) -> str:
    """Normalised brand: folded, punctuation and legal suffixes removed, aliases applied."""
    words = [w for w in _TOKEN.findall(fold(brand)) if w not in _LEGAL]
    while len(words) > 1 and words[-1] in _BRAND_SUFFIX:
        words.pop()
    key = "".join(words)
    if aliases:
        key = aliases.get(key, key)
    return key


def tokens(text: str) -> list[str]:
    """Folded word tokens with a number followed by a unit joined ("250 ml" -> "250ml")."""
    raw = _TOKEN.findall(fold(text))
    out: list[str] = []
    for tok in raw:
        if out and tok in _UNITS and out[-1].isdigit():
            out[-1] = out[-1] + tok
        else:
            out.append(tok)
    return [t for t in out if t not in _STOP]


def option_value(value: str) -> str:
    """The identifying part of an option value: "Lady (cranberry...)" -> "lady"."""
    main = _OPTION_DETAIL.sub("", value.strip())
    main = " ".join(_TOKEN.findall(fold(main)))
    return "" if main in _NO_OPTION else main


def sku_key(sku: str, variant_id: int) -> str | None:
    """A SKU that can be a manufacturer part number, normalised; else ``None``.

    At least 4 characters with a digit, not the Shopify variant id, not a GTIN.
    (Uniqueness within a retailer is checked by the caller.)
    """
    key = "".join(_TOKEN.findall(fold(sku))).upper()
    if len(key) < 4 or not any(ch.isdigit() for ch in key):
        return None
    if key == str(variant_id) or normalize_gtin(key) is not None:
        return None
    return key


@dataclass(frozen=True)
class Offer:
    """The matching view of one offer."""

    key: tuple[str, int]
    product_id: int
    brand: str
    brand_key: str
    title: str
    model: frozenset[str]
    numbers: frozenset[str]
    options: frozenset[str]
    sku_key: str | None
    gtin14: str | None
    price_cents: int
    listing: Listing  # the names as written, for the name check (D-022)
    list_price_cents: int | None = None

    @property
    def retailer_id(self) -> str:
        return self.key[0]


def to_offer(row: OfferRow, aliases: Mapping[str, str] | None = None) -> Offer:
    bkey = brand_key(row.brand, aliases)
    brand_tokens = set(tokens(row.brand)) | {bkey}
    model = [t for t in tokens(row.product_title) if t not in brand_tokens]
    opts = {t for o in row.options for t in tokens(option_value(o))}
    words = set(model) | opts
    return Offer(
        key=row.key,
        product_id=row.product_id,
        brand=row.brand,
        brand_key=bkey,
        title=row.product_title,
        model=frozenset(model),
        numbers=frozenset(t for t in words if any(ch.isdigit() for ch in t)),
        options=frozenset(opts),
        sku_key=sku_key(row.sku, row.variant_id),
        gtin14=row.gtin14,
        price_cents=row.price_cents,
        listing=Listing(row.brand, row.product_title, row.options, row.sku, row.handle),
        list_price_cents=row.compare_at_cents,
    )


@dataclass(frozen=True)
class Pair:
    a: tuple[str, int]
    b: tuple[str, int]
    tier: Tier
    score: float
    reason: str

    @property
    def ordered(self) -> tuple[tuple[str, int], tuple[str, int]]:
        return (self.a, self.b) if self.a <= self.b else (self.b, self.a)


def _price_factor(a: Offer, b: Offer) -> float:
    ratio = max(a.price_cents, b.price_cents) / min(a.price_cents, b.price_cents)
    if ratio > PRICE_RATIO_REJECT:
        return 0.0
    if ratio > PRICE_RATIO_PENALTY:
        return 0.8
    return 1.0


def _option_factor(a: Offer, b: Offer) -> float:
    if a.options and b.options:
        if a.options == b.options:
            return 1.0
        if not a.options & b.options:
            return 0.0
        return 0.8
    if a.options or b.options:
        # One side has no options: they must at least appear in the other's title.
        opts, other = (a.options, b) if a.options else (b.options, a)
        return 1.0 if opts <= other.model else 0.85
    return 1.0


def _number_factor(a: Offer, b: Offer) -> float:
    if a.numbers == b.numbers:
        return 1.0
    if a.numbers and b.numbers and (a.numbers - b.numbers) and (b.numbers - a.numbers):
        return 0.0  # both name a model number or size, and they differ
    return 0.7  # one side names a number the other does not


class Idf:
    """Token weights within one brand: rare tokens identify a model, common ones do not."""

    def __init__(self, offers: Iterable[Offer]) -> None:
        df: Counter[str] = Counter()
        seen_products: set[tuple[str, int]] = set()
        for o in offers:
            pid = (o.retailer_id, o.product_id)
            if pid in seen_products:
                continue
            seen_products.add(pid)
            df.update(o.model | o.options)
        self.n = max(1, len(seen_products))
        self.df = df
        self._weights: dict[str, float] = {}

    def w(self, tok: str) -> float:
        if tok not in self._weights:
            self._weights[tok] = math.log(1 + self.n / (1 + self.df.get(tok, 0))) + 0.1
        return self._weights[tok]


def text_similarity(a: Offer, b: Offer, idf: Idf) -> float:
    """Half weighted Jaccard, half weighted containment of the smaller token set.

    Containment credits a store that names the same model with fewer words
    ("UnCoverup" / "UnCoverup Concealer"); Jaccard keeps extra words costly.
    """
    ta, tb = a.model | a.options, b.model | b.options
    union = ta | tb
    if not ta or not tb:
        return 0.0
    common = sum(idf.w(t) for t in ta & tb)
    jaccard = common / sum(idf.w(t) for t in union)
    containment = common / min(sum(idf.w(t) for t in ta), sum(idf.w(t) for t in tb))
    return 0.5 * jaccard + 0.5 * containment


def fuzzy_score(a: Offer, b: Offer, idf: Idf) -> float:
    if a.brand_key != b.brand_key or not a.brand_key:
        return 0.0
    number, option, price = _number_factor(a, b), _option_factor(a, b), _price_factor(a, b)
    if not (number and option and price):
        return 0.0
    return round(text_similarity(a, b, idf) * number * option * price, 4)


def mpn_score(a: Offer, b: Offer, idf: Idf) -> float:
    if not a.sku_key or a.sku_key != b.sku_key or a.brand_key != b.brand_key or not a.brand_key:
        return 0.0
    score = 0.85 + 0.15 * text_similarity(a, b, idf)
    return round(score * _price_factor(a, b) * (_option_factor(a, b) or 0.5), 4)


def _unique_skus(offers: list[Offer]) -> set[tuple[str, int]]:
    """Offers whose SKU is not shared by two different products at the same retailer."""
    products: dict[tuple[str, str, str], set[int]] = defaultdict(set)
    for o in offers:
        if o.sku_key:
            products[(o.retailer_id, o.brand_key, o.sku_key)].add(o.product_id)
    return {
        o.key
        for o in offers
        if o.sku_key and len(products[(o.retailer_id, o.brand_key, o.sku_key)]) == 1
    }


OfferKey = tuple[str, int]
KeyPair = tuple[OfferKey, OfferKey]
Scored = dict[KeyPair, tuple[float, Tier]]
Ranked = dict[KeyPair, tuple[bool, float, Tier]]  # do the names agree, then the score


def scored_pairs(offers: Iterable[Offer], max_df_share: float = 0.3) -> Scored:
    """Tier-2 and tier-3 scores of ``POSSIBLE_MIN`` or more. Never reads GTINs."""
    by_brand: dict[str, list[Offer]] = defaultdict(list)
    for o in offers:
        if o.brand_key:
            by_brand[o.brand_key].append(o)
    unique_sku = _unique_skus([o for group in by_brand.values() for o in group])
    scored: Scored = {}
    for group in by_brand.values():
        if len({o.retailer_id for o in group}) < 2:
            continue
        idf = Idf(group)
        index: dict[str, list[Offer]] = defaultdict(list)
        sku_index: dict[str, list[Offer]] = defaultdict(list)
        for o in group:
            for t in o.model | o.numbers:
                if idf.df.get(t, 0) <= max(2, max_df_share * idf.n) or t in o.numbers:
                    index[t].append(o)
            if o.key in unique_sku and o.sku_key:
                sku_index[o.sku_key].append(o)
        for a in group:
            cands: dict[tuple[str, int], Offer] = {}
            for t in a.model | a.numbers:
                for b in index.get(t, ()):
                    if b.retailer_id != a.retailer_id:
                        cands[b.key] = b
            if a.key in unique_sku and a.sku_key:
                for b in sku_index.get(a.sku_key, ()):
                    if b.retailer_id != a.retailer_id:
                        cands[b.key] = b
            for b in cands.values():
                if a.key < b.key:
                    s_m = mpn_score(a, b, idf) if {a.key, b.key} <= unique_sku else 0.0
                    s_f = fuzzy_score(a, b, idf)
                    if max(s_m, s_f) >= POSSIBLE_MIN:
                        scored[(a.key, b.key)] = (s_m, "mpn") if s_m >= s_f else (s_f, "fuzzy")
    return scored


def candidate_pairs(offers: Iterable[Offer], max_df_share: float = 0.3) -> list[Pair]:
    """The best pair per offer and other retailer by score alone, the names not read.

    The daily run plans from these which product pages it reads for a barcode, so they do
    not change with the rules on names.
    """
    scored = scored_pairs(offers, max_df_share)
    return best_pairs({p: (False, s, tier) for p, (s, tier) in scored.items()})


@lru_cache(maxsize=65536)
def name_keys(listing: Listing) -> frozenset[str]:
    """What two names must share before the strict check can call them the same.

    The letters of all words that count, sorted: another order, and words written in one or
    in two, change nothing. A run of words may also stand there as its initials.
    """
    facts = read(listing.title, listing.options, (listing.brand, listing.brand))
    words = list(dict.fromkeys(w.removeprefix("gen") for w in facts.words))

    def key(kept: Iterable[str]) -> str:
        skip = STOP | GENERIC | {"sunscreen"}
        return "".join(sorted("".join(w for w in kept if w not in skip)))

    out = {key(words)}
    small = STOP | GENERIC
    for n in (2, 3, 4):
        for i in range(len(words) - n + 1):
            run = words[i : i + n]
            if not small.isdisjoint(run):  # "leave in" may be one word elsewhere
                out.add(key([*words[:i], "".join(run), *words[i + n :]]))
            if all(len(w) > 2 for w in run):
                out.add(key([*words[:i], "".join(w[0] for w in run), *words[i + n :]]))
    if listing.sku:
        out.add(f"sku {listing.sku.lower()}")
    return frozenset(out)


def agreeing_pairs(offers: Iterable[Offer]) -> set[KeyPair]:
    """Every two listings of two stores and one brand whose names agree when they are read."""
    groups: dict[tuple[str, str], list[Offer]] = defaultdict(list)
    for o in offers:
        if o.brand_key:
            for key in name_keys(o.listing):
                groups[(o.brand_key, key)].append(o)
    pairs = {
        (a, b) if a.key < b.key else (b, a)
        for group in groups.values()
        for a, b in combinations(group, 2)
        if a.retailer_id != b.retailer_id
    }
    return {(a.key, b.key) for a, b in pairs if names_agree(a, b, "fuzzy")}


def _code(x: Listing) -> str:
    return "".join(_TOKEN.findall(fold(x.sku)))


def _says_more(code: str, x: Listing) -> bool:
    """Whether a part number says something that the name does not: three characters or more.

    Two stores that both print "QPZ-MERIDIAN-SK" have it from the maker. "MERIDIAN" only
    repeats the name, and every store may come to that by itself.
    """
    words = _TOKEN.findall(fold(" ".join([x.brand, x.title, *x.options])))
    for word in sorted({w for w in words if len(w) > 1}, key=len, reverse=True):
        code = code.replace(word, " ")
    return len(code.replace(" ", "")) >= 3


def lettered_pairs(offers: Iterable[Offer]) -> set[KeyPair]:
    """Pairs of one brand and one part number without a digit, whose names agree.

    ``sku_key`` leaves such numbers out, because most are a store's own word for a product.
    """
    groups: dict[tuple[str, str], list[Offer]] = defaultdict(list)
    products: dict[tuple[str, str, str], set[int]] = defaultdict(set)
    for o in offers:
        code = _code(o.listing)
        if o.brand_key and len(code) >= 4 and code.isalpha():
            groups[(o.brand_key, code)].append(o)
            products[(o.retailer_id, o.brand_key, code)].add(o.product_id)
    return {
        (a.key, b.key) if a.key < b.key else (b.key, a.key)
        for (brand, code), group in groups.items()
        for a, b in combinations(group, 2)
        if a.retailer_id != b.retailer_id
        and all(len(products[(o.retailer_id, brand, code)]) == 1 for o in (a, b))
        and any(_says_more(code, o.listing) for o in (a, b))
        and names_agree(a, b, "mpn")
    }


def ranked_pairs(offers: list[Offer], scored: Scored | None = None) -> Ranked:
    """Every pair with a score, and every pair whose names agree in whatever words."""
    by_key = {o.key: o for o in offers}
    ranked: Ranked = {
        (x, y): (tier == "mpn" and names_agree(by_key[x], by_key[y], tier), s, tier)
        for (x, y), (s, tier) in (scored_pairs(offers) if scored is None else scored).items()
    }
    lettered = lettered_pairs(offers)
    for x, y in agreeing_pairs(offers) | lettered:
        _, s, tier = ranked.get((x, y), (False, 0.0, "fuzzy"))
        if s := max(s, AGREED * _price_factor(by_key[x], by_key[y])):
            ranked[(x, y)] = (True, s, "mpn" if (x, y) in lettered else tier)
    return ranked


def _listed_twice(x: Offer, y: Offer) -> bool:
    """Two listings of one store that nobody can tell apart: one name, one price, and nothing
    in the part numbers or the page addresses ("dopp-kit", "dopp-kit-black")."""
    a, b = (
        (fold(o.title), [fold(v) for v in o.listing.options], o.price_cents, o.list_price_cents)
        for o in (x, y)
    )
    if a != b or (x.gtin14 and y.gtin14 and x.gtin14 != y.gtin14):
        return False
    c = check(x.listing, y.listing, "name")
    return c.verdict != CONFLICT and not c.doubt


def best_pairs(ranked: Ranked, offers: Mapping[OfferKey, Offer] | None = None) -> list[Pair]:
    """The best pair per offer and other retailer, and whether both sides agree on it.

    A pair whose names agree comes before any other, whatever the score. When ``offers`` are
    given, the closest price decides between two candidates with one name, and of a product
    that a store lists twice the first listing stands for both.
    """
    best: dict[tuple[OfferKey, str], list[tuple[bool, float, float, OfferKey]]] = defaultdict(list)
    for (x, y), (agree, s, _) in ranked.items():
        gap = round(price_gap(offers[x], offers[y]), 2) if offers and agree else 0.0
        best[(x, y[0])].append((not agree, -s, gap, y))
        best[(y, x[0])].append((not agree, -s, gap, x))
    tops: dict[tuple[OfferKey, str], tuple[float, OfferKey, bool]] = {}
    for k, lst in best.items():
        lst.sort()
        first = lst[0][3]
        equal = [y for *rank, y in lst[1:] if rank == list(lst[0][:3])]
        tie = bool(equal) and not (
            offers and all(_listed_twice(offers[first], offers[y]) for y in equal)
        )
        tops[k] = (-lst[0][1], first, tie)
    pairs: list[Pair] = []
    done: set[KeyPair] = set()
    for (akey, _), (s, bkey, tie) in tops.items():
        pk = (akey, bkey) if akey <= bkey else (bkey, akey)
        if pk in done:
            continue
        done.add(pk)
        back = tops.get((bkey, akey[0]))
        mutual = back is not None and back[1] == akey
        tier = ranked[pk][2]
        if tie or (back is not None and back[2]):
            reason = "tied candidates"
        elif mutual:
            reason = "mutual best"
        else:
            reason = "not mutual"
        pairs.append(Pair(pk[0], pk[1], tier, s, reason))
    pairs.sort(key=lambda p: (-p.score, p.ordered))
    return pairs


def gtin_pairs(offers: list[Offer]) -> tuple[list[Pair], int]:
    """Exact GTIN pairs across retailers; one offer per retailer and GTIN.

    Returns the pairs and the number of offers left out because their retailer
    lists the same GTIN more than once (the lowest variant id is kept).
    """
    by_gtin: dict[str, dict[str, tuple[str, int]]] = defaultdict(dict)
    dupes = 0
    for o in sorted(offers, key=lambda x: x.key):
        if not o.gtin14:
            continue
        slot = by_gtin[o.gtin14]
        if o.retailer_id in slot:
            dupes += 1
            continue
        slot[o.retailer_id] = o.key
    pairs: list[Pair] = []
    for members in by_gtin.values():
        keys = sorted(members.values())
        for i, a in enumerate(keys):
            for b in keys[i + 1 :]:
                pairs.append(Pair(a, b, "gtin", 1.0, "equal GTIN-14"))
    return pairs, dupes


@dataclass(frozen=True)
class Held:
    """A pair with an equal barcode whose names do not state one product (D-022)."""

    pair: Pair
    status: Verdict  # CONFLICT or NO_SIZE, never SAME
    reason: str


AGREE = "names agree"
NAMES = "names: "


def price_gap(a: Offer, b: Offer) -> float:
    """How far apart the prices are: today's, or those before a sale if they are closer.

    When both stores have a sale, the old price of one may be today's price of the other.
    That says something only when the two are equal.
    """

    def ratio(x: int, y: int) -> float:
        return max(x, y) / min(x, y)

    full_a, full_b = (max(o.price_cents, o.list_price_cents or 0) for o in (a, b))
    gap = min(ratio(a.price_cents, b.price_cents), ratio(full_a, full_b))
    crossed = min(ratio(a.price_cents, full_b), ratio(full_a, b.price_cents))
    return min(gap, crossed) if crossed <= GAP_NONE else gap


def name_check(a: Offer, b: Offer, tier: str) -> Check:
    """Whether the names state one product, as strictly as the tier needs.

    Equal names are not enough when their prices are far apart: one store sells several
    things under one name ("Eyelash Serum" for 78 and for 49 dollars), and what tells them
    apart stands in neither. Such a pair is held like one whose size only one name states.
    """
    evidence: Evidence = "name" if tier == "fuzzy" else "identifier"
    c = check(a.listing, b.listing, evidence)
    if c.ok:
        gap, apart = price_gap(a, b), "and the prices are {:.2f} times apart"
        if gap > (GAP_SIZED if c.sized else GAP_NO_SIZE)[tier]:
            what = "one size" if c.sized else "no size in either name"
            return Check(NO_SIZE, f"{what}, {apart.format(gap)}")
        if c.doubt and gap > GAP_NONE:
            return Check(NO_SIZE, f"{c.doubt}, {apart.format(gap)}")
    return c


def names_agree(a: Offer, b: Offer, tier: str) -> bool:
    """``name_check(a, b, tier).ok``, but the prices are asked first: they refuse most pairs."""
    limit = max(GAP_SIZED[tier], GAP_NO_SIZE[tier])
    return price_gap(a, b) <= limit and name_check(a, b, tier).ok


Shelf = Mapping[tuple[str, str], list[Offer]]
SOLD_APART = "and a store sells the two names as two products"


def _shelf(offers: Iterable[Offer]) -> dict[tuple[str, str], list[Offer]]:
    shelf: dict[tuple[str, str], list[Offer]] = defaultdict(list)
    for o in offers:
        shelf[(o.retailer_id, o.brand_key)].append(o)
    return shelf


def vet(pairs: Iterable[Pair], offers: Mapping[tuple[str, int], Offer]) -> list[Pair]:
    """Tier-2/3 pairs with the names read: a refused pair says why and is not "mutual best"."""
    out: list[Pair] = []
    shelf = _shelf(offers.values())
    for p in pairs:
        if p.reason == "mutual best":
            c = shelf_check(offers[p.a], offers[p.b], p.tier, shelf)
            if not c.ok:
                p = replace(p, reason=NAMES + c.reason)
        out.append(p)
    return out


def _sold_apart(a: Offer, b: Offer, shelf: Shelf) -> bool:
    """Whether some store sells the two names as two products, or two options of one.

    Asked when only one name carries a word: a store that lists both "The Cream" and "The
    Ultimate Soothing Cream" shows that the word tells two products apart. Its two products
    have two part numbers, so only the names are asked.
    """

    def named(x: Offer, o: Offer) -> bool:
        return check(_bare(x.listing), _bare(o.listing), "name").verdict != CONFLICT

    for (_, brand), listings in shelf.items():
        if brand not in (a.brand_key, b.brand_key):
            continue
        as_a = {o.key for o in listings if o.key == a.key or named(a, o)}
        as_b = {o.key for o in listings if o.key == b.key or named(b, o)}
        if as_a and as_b and as_a.isdisjoint(as_b):
            return True
    return False


def _open_choice(a: Offer, b: Offer, shelf: Shelf) -> bool:
    """One store names an option the other leaves open, and sells the product in several."""
    for x, y in ((a, b), (b, a)):
        if x.options and not y.options and not x.options <= y.model:
            product = [
                o for o in shelf[(x.retailer_id, x.brand_key)] if o.product_id == x.product_id
            ]
            if any(o.options - x.options and x.options - o.options for o in product):
                return True
    return False


def _name_of_two(x: Offer, shelf: Shelf) -> str:
    """How the store sells something else under this very name, or "".

    At another price, or on a page of its own: "card-wallet" and "card-wallet-dark-brown", or
    two part numbers that name two colours. The other store need not say which of the two it
    has, so a pair of names proves nothing.
    """
    keys = name_keys(x.listing)
    for o in shelf.get((x.retailer_id, x.brand_key), ()):
        if keys.isdisjoint(name_keys(o.listing)):
            continue
        if check(_bare(x.listing), _bare(o.listing), "name").ok:
            if price_gap(x, o) > GAP_NONE:
                return "a store sells this name at two prices"
            c = check(x.listing, o.listing, "name")
            if not c.ok or c.doubt:
                return "a store sells two things under this name"
    return ""


def _marked_out(x: Offer, y: Offer, shelf: Shelf) -> str:
    """The note that this store puts on one option of the product, and the other store on none.

    A store that describes its shades describes them all. A note on one of them, or on the only
    one there, tells it from another: "Translucent (Luminous)".
    """
    if note := own_note(x.listing, y.listing):
        others = [
            has_note(o.listing)
            for o in shelf.get((x.retailer_id, x.brand_key), ())
            if o.product_id == x.product_id and o.key != x.key
        ]
        if not others or 2 * sum(others) < len(others):
            return note
    return ""


def _bare(listing: Listing) -> Listing:
    return replace(listing, sku="", address="")


def _describes(a: Offer, b: Offer, tier: str) -> bool:
    """Whether the words that only one name has may describe: at one price, and under a part
    number that comes from the maker or, between names alone, when they say what kind of
    device it is (``Check.only``)."""
    if price_gap(a, b) > GAP_NONE:
        return False
    code = _code(a.listing)
    maker = code == _code(b.listing) and any(_says_more(code, o.listing) for o in (a, b))
    return tier == "fuzzy" or (tier == "mpn" and maker)


def priced_check(a: Offer, b: Offer, tier: str) -> Check:
    """The name check, and what one price says about the words that only one name has."""
    c = name_check(a, b, tier)
    if c.only and _describes(a, b, tier):
        shown = " ".join(f'"{w}"' for w in sorted(c.only))
        return Check(SAME, f"only one name says {shown}", c.sized)
    return c


def shelf_check(a: Offer, b: Offer, tier: str, shelf: Shelf) -> Check:
    """The priced check, and what the shelves of the stores say: about a word in one name only,
    about a name that a store gives to two products, and about its short letters for a colour."""
    c = priced_check(a, b, tier)
    if c.ok:
        for x, y in ((a, b), (b, a)):
            if note := _marked_out(x, y, shelf):
                return Check(CONFLICT, f"a note on one option only: {note}")
    if c.ok and tier == "fuzzy":
        if two := _name_of_two(a, shelf) or _name_of_two(b, shelf):
            return Check(NO_SIZE, two)
        for x, y in ((a, b), (b, a)):
            others = shelf.get((x.retailer_id, x.brand_key), ())
            products = [o.listing for o in others if o.product_id != x.product_id]
            if letters := color_letters(x.listing, y.listing, products):
                return Check(CONFLICT, f'only one part number says "{letters}", a colour there')
    if c.ok and c.reason != AGREE:
        if _sold_apart(a, b, shelf):
            return Check(CONFLICT, f"{c.reason}, {SOLD_APART}")
        if _open_choice(a, b, shelf):
            return Check(CONFLICT, f"{c.reason}, and the product comes in several")
    return c


def _one_barcode_twice(offers: Iterable[Offer]) -> set[tuple[str, int]]:
    """Listings whose store prints the same barcode on another product."""
    by_code: dict[tuple[str, str], list[Offer]] = defaultdict(list)
    for o in offers:
        if o.gtin14:
            by_code[(o.retailer_id, o.gtin14)].append(o)
    return {
        o.key
        for group in by_code.values()
        for o in group
        for other in group
        if name_check(o, other, "gtin").reason != AGREE
    }


def check_barcodes(pairs: list[Pair], offers: list[Offer]) -> tuple[list[Pair], list[Held]]:
    """Split the barcode pairs into those whose names agree and those held (D-022).

    A pair is held when its names conflict, when only one name states a size, when one
    name has a word more and some store sells the two names as two products, when a vague
    name could be either of two products that share the barcode, or when one of the two
    stores prints the barcode on two products.
    """
    by_key = {o.key: o for o in offers}
    shelf = _shelf(offers)
    twice = _one_barcode_twice(offers)
    checks: dict[Pair, Check] = {}
    for p in pairs:
        checks[p] = c = shelf_check(by_key[p.a], by_key[p.b], p.tier, shelf)
        if c.ok and (p.a in twice or p.b in twice):
            checks[p] = Check(CONFLICT, "a store prints this barcode on two products")
    # A barcode that already carries two different products proves little for the rest: only
    # names that agree in full stay, and only while every conflict is with one of them.
    conflicts: dict[str | None, list[Pair]] = defaultdict(list)
    for p, c in checks.items():
        if c.verdict == CONFLICT:
            conflicts[by_key[p.a].gtin14].append(p)
    vague = {
        p
        for p, c in checks.items()
        if c.ok
        and (others := conflicts[by_key[p.a].gtin14])
        and (c.reason != AGREE or any(not {q.a, q.b} & {p.a, p.b} for q in others))
    }
    kept: list[Pair] = []
    held: list[Held] = []
    for p in pairs:
        c = checks[p]
        if p in vague:
            c = Check(CONFLICT, "the barcode is shared by names that state different products")
        if c.ok:
            kept.append(p)
        else:
            held.append(Held(p, c.verdict, c.reason))
    return kept, held


@dataclass
class Thresholds:
    """Minimum score per tier for a pair to be compared; ``None`` = tier not used yet."""

    mpn: float | None = None
    fuzzy: float | None = None

    def get(self, tier: str) -> float | None:
        return {"gtin": 1.0, "mpn": self.mpn, "fuzzy": self.fuzzy}[tier]


@dataclass(frozen=True)
class Proposals:
    """What the three matchers say about a set of listings."""

    same: list[Pair]  # best score first; one pair may stand here for two matchers
    held: list[Held]  # equal barcodes whose names do not state one product
    refused: list[Pair]  # tier 2 and 3, with the reason or a score that is too low


def proposals(
    offers: list[Offer], thresholds: Thresholds, ranked: Ranked | None = None
) -> Proposals:
    """Every pair a matcher calls the same, before the pairs are joined to products."""
    by_key = {o.key: o for o in offers}
    kept, held = check_barcodes(gtin_pairs(offers)[0], offers)
    apart = {h.pair.ordered for h in held}
    same = list(kept)
    refused: list[Pair] = []
    for p in vet(best_pairs(ranked_pairs(offers) if ranked is None else ranked, by_key), by_key):
        good = p.ordered not in apart and accept(p, thresholds, by_key)
        (same if good else refused).append(p)
    same.sort(key=lambda p: (-p.score, p.ordered))
    refused.sort(key=lambda p: (-p.score, p.ordered))
    return Proposals(same, held, refused)


@dataclass
class Product:
    key: str
    members: dict[str, tuple[str, int]]  # retailer id -> offer key
    tier: Tier
    confidence: float
    gtin14: str | None


@dataclass
class MatchResult:
    products: list[Product]
    accepted: list[Pair]
    possible: list[Pair]
    gtin_duplicates: int = 0
    conflicts: int = 0
    stats: dict[str, int] = field(default_factory=dict)
    held: list[Held] = field(default_factory=list)
    candidates: list[Pair] = field(default_factory=list)  # tier 2 and 3, names read


def accept(pair: Pair, thresholds: Thresholds, offers: Mapping[tuple[str, int], Offer]) -> bool:
    if pair.tier == "gtin":
        return True
    t = thresholds.get(pair.tier)
    if t is None or pair.score < t or pair.reason != "mutual best":
        return False
    ga, gb = offers[pair.a].gtin14, offers[pair.b].gtin14
    return not (ga and gb and ga != gb)


def product_key(gtin14: str | None, members: Iterable[tuple[str, int]]) -> str:
    """GTIN when known; otherwise a stable hash of the member offers."""
    if gtin14:
        return gtin14
    text = "|".join(f"{r}:{v}" for r, v in sorted(members))
    return "M" + hashlib.sha256(text.encode()).hexdigest()[:13]


def match(offers: list[Offer], thresholds: Thresholds) -> MatchResult:
    by_key = {o.key: o for o in offers}
    all_gpairs, dupes = gtin_pairs(offers)
    gpairs, held = check_barcodes(all_gpairs, offers)
    apart = {h.pair.ordered for h in held}
    cands = vet(best_pairs(ranked_pairs(offers), by_key), by_key)
    accepted = gpairs + [p for p in cands if accept(p, thresholds, by_key)]
    possible = [p for p in cands if not accept(p, thresholds, by_key)]
    # Union-find with "one offer per retailer": strongest links first.
    accepted.sort(key=lambda p: (TIER_RANK[p.tier], -p.score, p.ordered))
    parent: dict[tuple[str, int], tuple[str, int]] = {}
    members: dict[tuple[str, int], dict[str, tuple[str, int]]] = {}
    weakest: dict[tuple[str, int], tuple[int, float]] = {}

    def find(k: tuple[str, int]) -> tuple[str, int]:
        parent.setdefault(k, k)
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    used: list[Pair] = []
    conflicts = 0
    for p in accepted:
        ra, rb = find(p.a), find(p.b)
        if ra == rb:
            continue
        ma = members.get(ra, {p.a[0]: p.a})
        mb = members.get(rb, {p.b[0]: p.b})
        if ma.keys() & mb.keys():
            conflicts += 1
            continue
        gtins = {by_key[k].gtin14 for k in [*ma.values(), *mb.values()]} - {None}
        if len(gtins) > 1:
            conflicts += 1
            continue
        # Every two listings of a product must be the same item, not only the linked ones.
        if any(
            (x, y) in apart or (y, x) in apart for x in ma.values() for y in mb.values()
        ) or not all(
            name_check(x, y, "gtin" if x.gtin14 and x.gtin14 == y.gtin14 else "fuzzy").ok
            for x in (by_key[k] for k in ma.values())
            for y in (by_key[k] for k in mb.values())
            if {x.key, y.key} != {p.a, p.b}
        ):
            conflicts += 1
            continue
        parent[rb] = ra
        members[ra] = {**ma, **mb}
        members.pop(rb, None)
        wa = weakest.get(ra, (0, -1.0))
        wb = weakest.get(rb, (0, -1.0))
        weakest[ra] = max(wa, wb, (TIER_RANK[p.tier], -p.score))
        weakest.pop(rb, None)
        used.append(p)
    tier_by_rank: dict[int, Tier] = {0: "gtin", 1: "mpn", 2: "fuzzy"}
    products: list[Product] = []
    for root, mem in members.items():
        rank, neg = weakest[root]
        found = sorted(g for k in mem.values() if (g := by_key[k].gtin14))
        gtin = found[0] if found else None
        products.append(
            Product(
                key=product_key(gtin, mem.values()),
                members=dict(sorted(mem.items())),
                tier=tier_by_rank[rank],
                confidence=round(-neg, 4),
                gtin14=gtin,
            )
        )
    products.sort(key=lambda p: p.key)
    stats: Counter[str] = Counter(p.tier for p in products)
    return MatchResult(
        products=products,
        accepted=used,
        possible=possible,
        gtin_duplicates=dupes,
        conflicts=conflicts,
        stats=dict(stats),
        held=held,
        candidates=cands,
    )
