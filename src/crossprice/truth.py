"""Wrong and missed pairs, counted without a person (docs/precision.md, "The truth set").

    python -m crossprice.truth --sources PRIVATE/sources.yml --pairs PRIVATE/truth.csv \\
        --out data/precision/truth.json

No request is made and nobody is asked: the right answer is known from how a pair is made.

1. ``one shelf``: two listings of one store under one brand are two products. A store's own
   doubles (the same words at the same price or list price) are counted apart.
2. ``answer gone``: for every pair called the same, that listing is taken out of one of the two
   stores and the whole path runs again. Whatever is now proposed for the other one is wrong.
   Once with full shelves, and once with nothing else on the shelf of the other one's store:
   there no better partner keeps a neighbour away from it.
3. ``one fact changed``: a real name with another size, shade, year ... must be refused
   (:func:`crossprice.rewrite.changed`).
4. ``another hand``: a real name written the way another store writes must be accepted, alone
   (:func:`crossprice.rewrite.restyled`) and on a full shelf, next to all its neighbours. That
   shelf is a twin of the store and lacks a third of its listings: for these the right answer
   is gone as in part 2, in every category.

The pairs name stores, so they go to a private file. The counts name none.

``sources.yml`` is the file of :mod:`crossprice.checksheet`. Its key ``one_store`` adds a price
file of many stores that share no product: ``{path, stores: [files with id, name, category]}``.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import time
import zlib
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from itertools import combinations
from multiprocessing import get_context
from pathlib import Path
from random import Random

import yaml

from crossprice.checksheet import load
from crossprice.match import (
    Offer,
    OfferKey,
    Pair,
    Ranked,
    Thresholds,
    accept,
    best_pairs,
    check_barcodes,
    gtin_pairs,
    name_check,
    name_keys,
    names_agree,
    proposals,
    ranked_pairs,
    to_offer,
    vet,
)
from crossprice.models import OfferRow
from crossprice.passbar import MATCHERS
from crossprice.precision import MIN_THRESHOLD
from crossprice.rewrite import Style, as_store, changed, plain, restyled, same_size, sizes, style_of

SEED = "truth-1"
SHELF, GONE, ALONE, LACKS, LONELY, CHANGED, HAND, PATH = (
    "one shelf", "answer gone", "answer gone, nothing else sold", "answer gone, twin store",
    "answer gone, twin store, nothing else sold", "one fact changed", "another hand",
    "another hand, full shelf",
)  # fmt: skip
PARTS = (SHELF, GONE, ALONE, LACKS, LONELY, CHANGED, HAND, PATH)
MISSED = (HAND, PATH)  # here a refusal is the mistake
NAME = "name"
CODE = "barcode or part number"  # the same check of the names stands behind both
EVIDENCE = {NAME: "fuzzy", CODE: "gtin"}
MATCHER_OF = {tier: matcher for matcher, tier in MATCHERS.items()}

# Sold next to the products of a store, never a product that two stores both sell.
SERVICE = re.compile(
    r"gift ?card|\bgift certificate|protection|warranty|insurance|store credit|\bplan\b",
    re.IGNORECASE,
)
SHARE = 40_000  # pairs of one shelf that one task asks about, more or less
PER_STORE = 400  # listings of a store that parts 3 and 4 rewrite
PER_FACT = 40  # pairs of one kind from one store
TWIN = 1500  # listings of a store that get a twin store
OPTIONS = 6  # variants of one product in a twin store

Key = tuple[str, str, str, str]  # part, matcher, category, fact
Numbers = dict[str, dict[str, dict[str, dict[str, int]]]]  # part, matcher, category, count
Task = tuple[str, int, int, int, int]  # part, source, unit, its listings from .. to


@dataclass
class Source:
    """One category: its listings, and whether its stores share products at all."""

    category: str
    rows: list[OfferRow]
    one_store: bool
    offers: list[Offer] = field(default_factory=list)
    by_key: dict[tuple[str, int], OfferRow] = field(default_factory=dict)
    shelves: list[list[Offer]] = field(default_factory=list)  # one store, one brand
    stores: list[str] = field(default_factory=list)
    styles: list[Style] = field(default_factory=list)

    def prepare(self) -> None:
        self.offers = [to_offer(r) for r in self.rows]
        self.by_key = {r.key: r for r in self.rows}
        shelves: dict[tuple[str, str], list[Offer]] = defaultdict(list)
        for o in self.offers:
            shelves[(o.retailer_id, o.brand_key)].append(o)
        self.shelves = [shelves[k] for k in sorted(shelves) if len(shelves[k]) > 1]
        rows: dict[str, list[OfferRow]] = defaultdict(list)
        for r in self.rows:
            rows[r.retailer_id].append(r)
        self.stores = sorted(rows)
        self.styles = [style_of(s, rows[s]) for s in self.stores]

    def goods(self, store: str) -> list[OfferRow]:
        """What a store sells, without its gift cards and warranties."""
        rows = (r for r in self.rows if r.retailer_id == store)
        return [r for r in rows if not SERVICE.search(r.product_title)]


@dataclass
class Tally:
    asked: Counter[Key] = field(default_factory=Counter)
    bad: Counter[Key] = field(default_factory=Counter)
    doubles: Counter[Key] = field(default_factory=Counter)
    pairs: list[dict[str, str]] = field(default_factory=list)
    seconds: dict[str, float] = field(default_factory=lambda: defaultdict(float))  # by part

    def add(self, other: Tally) -> None:
        self.asked += other.asked
        self.bad += other.bad
        self.doubles += other.doubles
        self.pairs += other.pairs
        for part, seconds in other.seconds.items():
            self.seconds[part] += seconds

    def note(self, key: Key, a: OfferRow, b: OfferRow, outcome: str, reason: str) -> None:
        """A wrong or missed pair, or a store's own double, for the private file."""
        (self.doubles if outcome == "double" else self.bad)[key] += 1
        part, matcher, category, fact = key
        line = {"part": part, "matcher": matcher, "category": category, "fact": fact}
        line |= {"outcome": outcome, "reason": reason, "brand": a.brand}
        for side, r in (("a", a), ("b", b)):
            options = " / ".join(r.options)
            line |= {
                f"store_{side}": r.retailer_id,
                f"product_{side}": str(r.product_id),
                f"name_{side}": f"{r.product_title} [{options}]" if options else r.product_title,
                f"part_number_{side}": r.sku,
                f"price_{side}": f"{r.price_cents / 100:.2f}",
                f"list_price_{side}": f"{(r.compare_at_cents or r.price_cents) / 100:.2f}",
            }
        self.pairs.append(line)


# --- the sources -----------------------------------------------------------------------------


def _one_store(sources: Path) -> list[Source]:
    """Stores that sell their own brand: no brand column, the store is the brand."""
    spec = yaml.safe_load(sources.read_text(encoding="utf-8")).get("one_store")
    if not spec:
        return []
    known: dict[str, tuple[str, str]] = {}
    for name in spec["stores"]:
        entries = yaml.safe_load((sources.parent / name).read_text(encoding="utf-8"))
        for e in entries.get("stores") or entries["joined"]:
            known.setdefault(e["id"], (e["name"], e["category"]))
    rows: dict[str, list[OfferRow]] = defaultdict(list)
    with (sources.parent / spec["path"]).open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            brand, category = known[r["store_id"]]
            title = r["variant_title"]
            rows[category].append(
                OfferRow(
                    retailer_id=r["store_id"],
                    product_id=int(r["product_id"]),
                    variant_id=int(r["variant_id"]),
                    handle=r["handle"],
                    brand=brand,
                    product_type="",
                    product_title=r["product_title"],
                    variant_title=title,
                    options=() if title == "Default Title" else tuple(title.split(" / "))[:3],
                    sku="",
                    price_cents=int(r["price_cents"]),
                    compare_at_cents=int(r["compare_at_cents"]) if r["compare_at_cents"] else None,
                    availability="in_stock" if r["available"] == "true" else "out_of_stock",
                    observed_at=datetime.fromisoformat(r["valid_from"]),
                )
            )
    return [Source(f"{c.replace('_', ' ')} (own brands)", rows[c], True) for c in sorted(rows)]


def load_sources(sources: Path) -> list[Source]:
    out = [Source(s.category, s.rows, False) for s in load(sources)] + _one_store(sources)
    for s in out:
        s.prepare()
    return out


# --- what a plain reader says ----------------------------------------------------------------


_SMALL = frozenset({"a", "an", "and", "for", "in", "of", "the", "with"})


def _plain_words(text: str) -> list[str]:
    """Words and lone plus signs, without small words and without a plural s."""
    words = re.findall(r"[^\W_]+|\+", plain(text))
    return [w.removesuffix("s") if len(w) > 3 else w for w in words if w not in _SMALL]


def _said(row: OfferRow) -> tuple[list[str], str]:
    """The words of a name in no order, and in one piece, without its sizes and its brand."""
    text = " ".join([row.product_title, *(o for o in row.options if o != "Default Title")])
    for m, _, _ in reversed(sizes(text)):
        text = f"{text[: m.start()]} {text[m.end() :]}"
    words, brand = _plain_words(text), set(_plain_words(row.brand))
    while words and words[0] in brand:
        words.pop(0)
    return sorted(words), "".join(words)


def _page_says(row: OfferRow, other: OfferRow) -> set[str]:
    """The words that only this page's address has: no name, no brand and not the other address.

    A page that was made as a copy keeps "copy" in its address, and often the words of the
    first one: that says nothing.
    """
    address = plain(row.handle)
    if "copy" in address:
        return set()
    texts = [t for r in (row, other) for t in (r.product_title, *r.options, r.brand, r.retailer_id)]
    known = "".join(re.findall(r"[a-z\d]+", plain(" ".join([*texts, other.handle]))))
    return {w for w in re.findall(r"[a-z]{3,}", address) if w not in known}


def double(a: OfferRow, b: OfferRow) -> bool:
    """One item listed twice by its store: the same words and sizes at the same price.

    Or at the same list price: nobody can tell from names and prices whether a second page
    with a sale price is another product, so it is no pair that is different for sure. Two
    options of one product are: "S / XL / S" and "S / S / XL" say the same words. So are two
    pages whose addresses each say another word: "card-wallet-black", "card-wallet-natural".
    """
    options_a, options_b = ([plain(o) for o in r.options] for r in (a, b))
    if (a.retailer_id, a.product_id) == (b.retailer_id, b.product_id):
        if options_a != options_b:
            return False
    elif _page_says(a, b) and _page_says(b, a):
        return False
    full_a, full_b = (max(r.price_cents, r.compare_at_cents or 0) for r in (a, b))
    if a.price_cents != b.price_cents and full_a != full_b:
        return False
    (words_a, piece_a), (words_b, piece_b) = _said(a), _said(b)
    if words_a != words_b and piece_a != piece_b:
        return False
    texts = [" ".join([r.product_title, *r.options]) for r in (a, b)]
    sa, sb = ([(dim, value) for _, dim, value in sizes(t)] for t in texts)
    return all(any(same_size(x, y) for y in sb) for x in sa) and all(
        any(same_size(x, y) for x in sa) for y in sb
    )


# --- 1: one shelf ----------------------------------------------------------------------------


def _close(shelf: Sequence[Offer]) -> list[tuple[Offer, Offer]]:
    """The pairs of a shelf that the strict check could call the same."""
    buckets: dict[str, list[int]] = defaultdict(list)
    for i, o in enumerate(shelf):
        for k in name_keys(o.listing):
            buckets[k].append(i)
    found = {pair for members in buckets.values() for pair in combinations(members, 2)}
    return [(shelf[i], shelf[j]) for i, j in sorted(found)]


def _judge(tally: Tally, key: Key, source: Source, a: Offer, b: Offer) -> None:
    if names_agree(a, b, EVIDENCE[key[1]]):
        x, y = source.by_key[a.key], source.by_key[b.key]
        tally.note(key, x, y, "double" if double(x, y) else "wrong", "")


def _heads(shelf: Sequence[Offer]) -> set[OfferKey]:
    """The first listing of each product."""
    return set({o.product_id: o.key for o in reversed(shelf)}.values())


def _shares(shelf: Sequence[Offer], one_store: bool) -> Iterator[tuple[int, int]]:
    """A shelf in parts of about the same work: listings to compare with all after them."""
    heads, left = _heads(shelf), Counter(o.product_id for o in shelf)
    first = asked = 0
    behind = len(heads)
    for i, o in enumerate(shelf):
        left[o.product_id] -= 1
        behind -= o.key in heads
        options = left[o.product_id] + (behind if o.key in heads else 0)
        asked += options if one_store else len(shelf) - i - 1
        if asked >= SHARE:
            yield first, i + 1
            first, asked = i + 1, 0
    if first < len(shelf):
        yield first, len(shelf)


def one_shelf(source: Source, unit: int, first: int, last: int, every: bool) -> Tally:
    """Two listings of one store and brand, by the strict and by the lenient check."""
    tally = Tally()
    shelf = source.shelves[unit]
    strict: Key = (SHELF, NAME, source.category, "")
    lenient: Key = (SHELF, CODE, source.category, "")
    if first == 0 and not every:
        tally.asked[strict] += len(shelf) * (len(shelf) - 1) // 2
        for a, b in _close(shelf):
            _judge(tally, strict, source, a, b)
    heads = _heads(shelf)
    for i in range(first, last):
        a = shelf[i]
        for b in shelf[i + 1 :]:
            if every:
                tally.asked[strict] += 1
                _judge(tally, strict, source, a, b)
            elif source.one_store and not (a.product_id == b.product_id or {a.key, b.key} <= heads):
                continue  # hundreds of options: one of each product stands for the others
            tally.asked[lenient] += 1
            _judge(tally, lenient, source, a, b)
    return tally


# --- 2: the right answer taken away ------------------------------------------------------------

LIMITS = Thresholds(**MIN_THRESHOLD)


def _alone(mine: Offer, own: Ranked, rivals: Mapping[OfferKey, Offer]) -> list[Pair]:
    """What is accepted for a listing whose store sells nothing else of the brand.

    Each neighbour in the other store is asked by itself, as if it were the best one.
    """
    shelf = {**rivals, mine.key: mine}
    pairs = vet([Pair(*q, tier, s, "mutual best") for q, (_, s, tier) in own.items()], shelf)
    return [p for p in pairs if accept(p, LIMITS, shelf)]


def answer_gone(source: Source, brands: Sequence[str]) -> Tally:
    """Each right answer taken out of its store, listing by listing: what is proposed then?"""
    tally = Tally()
    shelf = {o.key: o for o in source.offers if o.brand_key in brands}
    near: dict[tuple[OfferKey, str], Ranked] = defaultdict(dict)
    for pair, score in ranked_pairs(list(shelf.values())).items():
        near[(pair[0], pair[1][0])][pair] = score
        near[(pair[1], pair[0][0])][pair] = score

    def judge(part: str, pairs: Iterable[Pair], mine: OfferKey, gone: OfferKey) -> None:
        for matcher in MATCHERS:
            tally.asked[(part, matcher, source.category, "")] += 1
        found = []
        for q in pairs:
            row = source.by_key[q.b if q.a == mine else q.a]
            found.append((double(row, source.by_key[gone]), -q.score, q.tier, row.key))
        for twice, score, tier, key in sorted(found)[:1]:  # a wrong one first
            cell = (part, MATCHER_OF[tier], source.category, "")
            outcome = "double" if twice else "wrong"
            tally.note(cell, source.by_key[mine], source.by_key[key], outcome, f"{-score:.2f}")

    for p in proposals(list(shelf.values()), LIMITS).same:
        for mine, gone in (p.ordered, p.ordered[::-1]):
            rest = {k: o for k, o in shelf.items() if k != gone}
            own = {q: s for q, s in near[(mine, gone[0])].items() if gone not in q}
            around = dict(own)
            for q in own:
                around |= near[(q[0] if q[1] == mine else q[1], mine[0])]
            found = vet((q for q in best_pairs(around, rest) if mine in (q.a, q.b)), rest)
            said = [q for q in found if accept(q, LIMITS, rest) and gone[0] in (q.a[0], q.b[0])]
            code = shelf[mine].gtin14
            if code and any(o.gtin14 == code and k[0] == gone[0] for k, o in rest.items()):
                offers = list(rest.values())  # another listing with the same barcode
                kept, _ = check_barcodes(gtin_pairs(offers)[0], offers)
                said += [q for q in kept if mine in (q.a, q.b) and gone[0] in (q.a[0], q.b[0])]
            judge(GONE, said, mine, gone)
            rivals = {k: o for k, o in rest.items() if k[0] != mine[0]}
            judge(ALONE, _alone(shelf[mine], own, rivals), mine, gone)
    return tally


# --- 3 and 4: rewritten names ------------------------------------------------------------------


def _unique_in(rows: Iterable[OfferRow]) -> Callable[[OfferRow], bool]:
    """Whether a shortened name still names one product of its store."""
    names: dict[tuple[str, ...], set[int]] = defaultdict(set)
    for r in rows:
        words, _ = _said(r)
        names[tuple(words)].add(r.product_id)

    def unique(row: OfferRow) -> bool:
        words, _ = _said(row)
        return any(len(w) > 2 for w in words) and names.get(tuple(words), {row.product_id}) == {
            row.product_id
        }

    return unique


def _other_styles(source: Source, unit: int) -> list[Style]:
    others = [s for i, s in enumerate(source.styles) if i != unit]
    return others or source.styles


def rewritten(source: Source, unit: int) -> Tally:
    """Listings of one store with one fact changed, and with one thing written differently."""
    tally = Tally()
    store = source.stores[unit]
    rnd = Random(f"{SEED}|{store}")  # noqa: S311
    rows = [
        r for r in source.rows if r.retailer_id == store and not SERVICE.search(r.product_title)
    ]
    variants: dict[int, list[OfferRow]] = defaultdict(list)
    for r in rows:
        variants[r.product_id].append(r)
    unique = _unique_in(rows)
    picked = [rnd.choice(v) for v in variants.values()]
    rnd.shuffle(picked)
    styles = _other_styles(source, unit)
    done: Counter[tuple[str, str]] = Counter()
    for row in picked[:PER_STORE]:
        for part, made in (
            (CHANGED, changed(row, variants[row.product_id], rnd)),
            (HAND, restyled(row, unique, rnd)),
        ):
            for new in made:
                if done[(part, new.what)] >= PER_FACT:
                    continue
                done[(part, new.what)] += 1
                base, other = new.base or row, new.row
                if part == CHANGED and rnd.random() < 0.5:
                    other = as_store(other, rnd.choice(styles), lambda _: False, rnd)
                a, b = to_offer(base), to_offer(other)
                for matcher in (NAME, CODE):
                    key: Key = (part, matcher, source.category, new.what)
                    tally.asked[key] += 1
                    c = name_check(a, b, EVIDENCE[matcher])
                    if c.ok != (part == HAND):
                        outcome = "missed" if part == HAND else "wrong"
                        tally.note(key, base, other, outcome, c.reason)
    return tally


def _twin(row: OfferRow, rnd: Random) -> OfferRow:
    """The price of another store: mostly the same list price, sometimes on sale."""
    full = max(row.price_cents, row.compare_at_cents or 0)
    if rnd.random() < 0.08:
        full = round(full * rnd.uniform(0.95, 1.05))
    off = row.price_cents / max(row.price_cents, row.compare_at_cents or 0)
    if rnd.random() < 0.2:
        off = rnd.choice((1.0, 0.9, 0.85, 0.8))
    price = max(1, round(full * off))
    new = {"price_cents": price, "compare_at_cents": full if price < full else None}
    return row.model_copy(update={"retailer_id": "twin", **new})


def _lacking(rows: Sequence[OfferRow], rnd: Random) -> set[OfferKey]:
    """What the twin does not sell: a fifth of the products, and options of some others."""
    luck = {p: rnd.random() for p in dict.fromkeys(r.product_id for r in rows)}
    return {
        r.key
        for r in rows
        if luck[r.product_id] < 0.2 or (luck[r.product_id] < 0.5 and rnd.random() < 0.5)
    }


def full_shelf(source: Source, unit: int) -> Tally:
    """A store and its twin, which writes all names another way: who is paired with whom?"""
    tally = Tally()
    store = source.stores[unit]
    rnd = Random(f"{SEED}|twin|{store}")  # noqa: S311
    rows = [
        r for r in source.rows if r.retailer_id == store and not SERVICE.search(r.product_title)
    ]
    unique = _unique_in(rows)
    brands: dict[str, list[OfferRow]] = defaultdict(list)
    seen: Counter[int] = Counter()
    for r in sorted(rows, key=lambda r: (r.product_id, rnd.random())):
        seen[r.product_id] += 1
        if seen[r.product_id] <= OPTIONS:
            brands[to_offer(r).brand_key].append(r)
    shelf: list[OfferRow] = []
    for name in rnd.sample(sorted(brands), len(brands)):  # whole brands: neighbours matter
        if len(shelf) < TWIN:
            shelf += brands[name][:TWIN]
    style = rnd.choice(_other_styles(source, unit))
    written = {}
    for r in shelf:
        row = as_store(_twin(r, rnd), style, unique, rnd)
        more = list(restyled(row, unique, rnd))
        written[r.key] = rnd.choice(more).row if more and rnd.random() < 0.5 else row
    offers = {r.key: to_offer(r) for r in shelf}
    lacks = _lacking(shelf, rnd)
    for matcher in MATCHERS:
        if source.one_store and matcher != NAME:
            continue
        twins: dict[OfferKey, Offer] = {}
        by_brand: dict[str, dict[OfferKey, Offer]] = defaultdict(dict)
        for k in offers.keys() - lacks:
            row = written[k]
            sku = row.sku if matcher == "part number" else ""
            gtin = row.gtin14 if matcher == "barcode" else None
            o = to_offer(row.model_copy(update={"sku": sku, "gtin14": gtin}))
            twins[o.key] = by_brand[o.brand_key][o.key] = o
        usable = {
            k
            for k, o in offers.items()
            if matcher == NAME or (o.gtin14 if matcher == "barcode" else o.sku_key)
        }
        if not usable:
            continue
        both = sorted([*offers.values(), *twins.values()], key=lambda o: o.key)
        ranked = ranked_pairs(both)
        said = proposals(both, LIMITS, ranked)
        met: dict[OfferKey, set[int]] = defaultdict(set)
        for p in said.same:
            mine, other = sorted((p.a, p.b), key=lambda k: k[0] == "twin")
            if other[0] == "twin":
                met[mine].add(other[1])
        near: dict[OfferKey, Ranked] = defaultdict(dict)
        for q, score in ranked.items():
            if (q[0][0] == "twin") != (q[1][0] == "twin"):
                near[q[1] if q[0][0] == "twin" else q[0]][q] = score
        why = {p.ordered: f"score {p.score:.2f}, {p.reason}" for p in said.refused}
        why |= {h.pair.ordered: h.reason for h in said.held}

        def wrong(part: str, fact: str, k: OfferKey, others: Iterable[int]) -> bool:
            """Notes the first other product that is proposed for this listing."""
            a = source.by_key[k]
            found = sorted((double(a, source.by_key[(store, v)]), v) for v in others if v != k[1])
            for twice, v in found[:1]:
                key: Key = (part, matcher, source.category, fact)  # noqa: B023
                tally.note(key, a, written[(store, v)], "double" if twice else "wrong", "")
            return bool(found)

        for k in sorted(usable):
            part = LACKS if k in lacks else PATH
            tally.asked[(part, matcher, source.category, "")] += 1
            if k in lacks:
                wrong(LACKS, "", k, met[k])
                tally.asked[(LONELY, matcher, source.category, "")] += 1
                alone = _alone(offers[k], near[k], by_brand[offers[k].brand_key])
                wrong(LONELY, "", k, [(p.b if p.a == k else p.a)[1] for p in alone])
            elif not wrong(PATH, "paired with another product", k, met[k]) and not met[k]:
                right = ("twin", k[1])
                pair = (k, right) if k <= right else (right, k)
                key: Key = (PATH, matcher, source.category, "")
                reason = why.get(pair, "never a candidate")
                tally.note(key, source.by_key[k], written[k], "missed", reason)
    return tally


# --- all of it ---------------------------------------------------------------------------------

_world: list[Source] = []
_every = False


def _start(sources: Path, every: bool) -> None:
    """Each worker reads the files itself, so that it works without fork too."""
    global _every
    if not _world:
        _world.extend(load_sources(sources))
    _every = every


def _brand_groups(source: Source) -> list[list[str]]:
    """Brands that two stores sell, in parts of about the same size."""
    stores: dict[str, set[str]] = defaultdict(set)
    size: Counter[str] = Counter()
    for o in source.offers:
        stores[o.brand_key].add(o.retailer_id)
        size[o.brand_key] += 1
    out: list[list[str]] = [[]]
    weight = 0
    for brand, n in sorted(size.items(), key=lambda x: (-x[1], x[0])):
        if len(stores[brand]) < 2 or not brand:
            continue
        if out[-1] and weight + n > 300:
            out.append([])
            weight = 0
        out[-1].append(brand)
        weight += n
    return [g for g in out if g]


def _tasks(parts: Sequence[str]) -> Iterator[Task]:
    for s, source in enumerate(_world):
        if SHELF in parts:
            for u, shelf in enumerate(source.shelves):
                for first, last in _shares(shelf, source.one_store and not _every):
                    yield SHELF, s, u, first, last
        if {GONE, ALONE} & set(parts) and not source.one_store:
            for u in range(len(_brand_groups(source))):
                yield GONE, s, u, 0, 0
        for part, also in ((CHANGED, (HAND,)), (PATH, (LACKS, LONELY))):
            if {part, *also} & set(parts):
                for u in range(len(source.stores)):
                    yield part, s, u, 0, 0


def _work(task: Task) -> Tally:
    began = time.process_time()
    part, s, unit, first, last = task
    source = _world[s]
    if part == SHELF:
        tally = one_shelf(source, unit, first, last, _every)
    elif part == GONE:
        tally = answer_gone(source, _brand_groups(source)[unit])
    elif part == CHANGED:
        tally = rewritten(source, unit)
    else:
        tally = full_shelf(source, unit)
    tally.seconds[part] = time.process_time() - began
    return tally


def run(sources: Path, workers: int, parts: Sequence[str] = PARTS, every: bool = False) -> Tally:
    _start(sources, every)
    # Long tasks first, in a fixed mixed order. Then the shelves, the long ones first, each with
    # its parts in a row: a worker reads the names of a shelf once.
    order = {GONE: 0, PATH: 1, CHANGED: 2, SHELF: 3}

    def turn(t: Task) -> tuple[int, ...]:
        part, s, unit, first, _ = t
        if part == SHELF:
            return order[part], -len(_world[s].shelves[unit]), s, unit, first
        return order[part], zlib.crc32(repr(t).encode())

    tasks = sorted(_tasks(parts), key=turn)
    total = Tally()
    if workers == 1:
        for t in tasks:
            total.add(_work(t))
    else:
        # A fork shares the files already read, but is safe only in a process with one thread.
        # Linux tells how many there are, those of the libraries too.
        threads = Path("/proc/self/task")
        forks = threads.is_dir() and len(list(threads.iterdir())) == 1
        context = get_context("fork" if forks else "spawn")
        with context.Pool(workers, _start, (sources, every)) as pool:
            for tally in pool.imap_unordered(_work, tasks, chunksize=1):
                total.add(tally)
    total.pairs.sort(key=lambda p: tuple(p.values()))
    return total


def counts(tally: Tally) -> Numbers:
    """part -> matcher -> category -> numbers; the facts of parts 3 and 4 under "by fact"."""
    out: Numbers = {}
    for key in sorted({*tally.asked, *tally.bad, *tally.doubles}):
        part, matcher, category, fact = key
        cell = out.setdefault(part, {}).setdefault(matcher, {})
        wrong = part not in MISSED or fact == "paired with another product"
        for name in (category, f"by fact: {fact}" if part in (CHANGED, HAND) else ""):
            if name:
                numbers = cell.setdefault(name, {"pairs": 0})
                numbers["pairs"] += tally.asked[key]
                word = "wrong" if wrong else "missed"
                numbers[word] = numbers.get(word, 0) + tally.bad[key]
                if part not in (CHANGED, *MISSED):
                    numbers["doubles"] = numbers.get("doubles", 0) + tally.doubles[key]
    return out


def table(numbers: Numbers) -> str:
    """The counts as lines a person can read."""
    lines = []
    for part in PARTS:
        for matcher, cells in numbers.get(part, {}).items():
            total: Counter[str] = Counter()
            for name, n in cells.items():
                if not name.startswith("by fact"):
                    total.update(n)
            for name, n in [("ALL", total), *cells.items()]:
                rest = ", ".join(f"{v:,} {k}" for k, v in n.items() if k != "pairs")
                lines.append(f"{part:<42} {matcher:<23} {name:<40} {rest} of {n['pairs']:,}")
    return "\n".join(lines)


def _sum(
    numbers: Numbers, parts: Iterable[str], matcher: str, category: str | None
) -> Counter[str]:
    """Counts over ``parts``; the check behind "barcode or part number" counts for both."""
    total: Counter[str] = Counter()
    for part in parts:
        cells = numbers.get(part, {})
        shared = {} if matcher == NAME else cells.get(CODE, {})
        for name, n in cells.get(matcher, shared).items():
            if category == name or (category is None and not name.startswith("by fact")):
                total.update(n)
    return total


def page(before: Numbers, now: Numbers) -> str:
    """The two tables of docs/precision.md: by part, and two numbers by matcher and category."""

    def change(parts: Sequence[str], matcher: str, category: str | None, word: str) -> str:
        old, new = (_sum(n, parts, matcher, category) for n in (before, now))
        if not new["pairs"]:
            return "-"
        moved = f"{old[word]:,}" if before == now else f"{old[word]:,} → **{new[word]:,}**"
        return f"{moved} of {new['pairs']:,}"

    lines = ["| part | matcher | the mistake | how often |", "|---|---|---|---:|"]
    for part in PARTS:
        word, mistake = ("missed", "refused") if part in MISSED else ("wrong", "called the same")
        for matcher in now.get(part, {}):
            lines.append(
                f"| {part} | {matcher} | {mistake} | {change([part], matcher, None, word)} |"
            )
    matchers = tuple(MATCHERS)
    lines += ["", "| category |" + "".join(f" {m}: wrong | {m}: missed |" for m in matchers)]
    lines += ["|---|" + "---:|---:|" * len(matchers)]
    names = {c for cells in now.values() for cell in cells.values() for c in cell}
    apart = [part for part in PARTS if part not in MISSED]
    for category in [*sorted(n for n in names if not n.startswith("by fact")), None]:
        cells = [
            change(parts, m, category, word)
            for m in matchers
            for parts, word in ((apart, "wrong"), (MISSED, "missed"))
        ]
        lines.append(f"| {category or '**all**'} | {' | '.join(cells)} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--sources", type=Path)
    p.add_argument("--page", type=Path, nargs=2, help="print the tables of two JSON files")
    p.add_argument("--pairs", type=Path, help="private file for the wrong and missed pairs")
    p.add_argument("--out", type=Path, help="JSON with the counts")
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--part", action="append", choices=PARTS, help="only this part (repeatable)")
    p.add_argument("--every-pair", action="store_true", help="part 1 without its index: slow")
    a = p.parse_args(argv)
    if a.page:
        print(page(*(json.loads(f.read_text(encoding="utf-8")) for f in a.page)))
        return 0
    if not a.sources:
        p.error("--sources or --page is needed")
    began = time.monotonic()
    tally = run(a.sources, a.workers, a.part or PARTS, a.every_pair)
    numbers = counts(tally)
    print(table(numbers))
    if a.pairs and tally.pairs:
        a.pairs.parent.mkdir(parents=True, exist_ok=True)
        with a.pairs.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(tally.pairs[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(tally.pairs)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(numbers, indent=1) + "\n", encoding="utf-8")
    by_part = ", ".join(f"{part} {s:.0f}" for part, s in tally.seconds.items())
    print(f"{time.monotonic() - began:.0f} s with {a.workers} workers; CPU: {by_part}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
