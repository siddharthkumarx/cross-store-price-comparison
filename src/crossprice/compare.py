"""Compare the same product at several store chains.

A product is one barcode (GTIN) that two chains or more list today. Before its prices
are compared, the chains' own names for it are read against each other
(:mod:`crossprice.products`): names that state another kind, size, pack, shade or
strength are set aside with the reason, and so are prices that are more than three
times apart. What is left gets its lowest and highest price and the gap between them.
"""

from __future__ import annotations

import csv
import statistics
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from crossprice import products
from crossprice.chains import Chain
from crossprice.pricelists import PriceListRow, plain

# Prices further apart than this are more often two packs than two prices (D-028).
MAX_RATIO = 3.0
# Under this a "price" is a till code: a gift with purchase is listed at 2 cents.
MIN_CENTS = 5
# The table and the texts call a gap of this size "worth a look".
LOOK_PCT = 10.0
INDEX_LOOK_PCT = 5.0

HELD_WHY = {
    "kind": "the names state another kind of product",
    "size": "the names state another size",
    "pack": "the names state another number of pieces",
    "shade": "the names state another shade",
    "strength": "the names state another strength",
    "price": "the prices are more than three times apart",
    "twice": "one chain lists the barcode at two prices",
}


@dataclass(frozen=True)
class Offer:
    chain: str
    name: str
    cents: int
    on_sale: bool


@dataclass(frozen=True)
class Product:
    gtin14: str
    group: str
    kind: str
    title: str
    offers: tuple[Offer, ...]

    @property
    def low(self) -> int:
        return min(o.cents for o in self.offers)

    @property
    def high(self) -> int:
        return max(o.cents for o in self.offers)

    @property
    def gap_pct(self) -> float:
        return round((self.high - self.low) / self.low * 100, 1)

    @property
    def lowest(self) -> tuple[str, ...]:
        return tuple(o.chain for o in self.offers if o.cents == self.low)


@dataclass(frozen=True)
class Held:
    gtin14: str
    reason: str
    offers: tuple[Offer, ...]


@dataclass
class Comparison:
    products: list[Product] = field(default_factory=list)
    held: list[Held] = field(default_factory=list)
    shared: int = 0
    out_of_scope: int = 0
    kind_unknown: int = 0

    def held_by(self) -> dict[str, int]:
        counts = Counter(h.reason for h in self.held)
        return {key: counts[key] for key in HELD_WHY if counts[key]}


def _by_barcode(
    catalogs: Mapping[str, Iterable[PriceListRow]],
) -> tuple[dict[str, dict[str, PriceListRow]], set[str]]:
    """(barcode -> chain -> row, barcodes that one chain lists at two prices)."""
    rows: dict[str, dict[str, PriceListRow]] = {}
    twice: set[str] = set()
    for chain, catalog in catalogs.items():
        for row in catalog:
            if not row.gtin14 or row.price_cents < MIN_CENTS:
                continue
            seen = rows.setdefault(row.gtin14, {})
            if chain in seen:
                if seen[chain].price_cents != row.price_cents:
                    twice.add(row.gtin14)
                continue
            seen[chain] = row
    return rows, twice


def build(catalogs: Mapping[str, Sequence[PriceListRow]], order: Sequence[str]) -> Comparison:
    """The comparison of one day. ``order`` is the chains' order on every page."""
    rows, twice = _by_barcode(catalogs)
    # The chains whose file has a category column: an empty one there is an answer too.
    with_category = {c for c, catalog in catalogs.items() if any(r.category for r in catalog)}
    outside = products.outside_brands(
        (r.brand, r.category) for c in with_category for r in catalogs[c]
    )
    out = Comparison()
    for gtin, by_chain in sorted(rows.items()):
        if len(by_chain) < 2:
            continue
        out.shared += 1
        offers = tuple(
            Offer(c, by_chain[c].name, by_chain[c].price_cents, by_chain[c].on_sale)
            for c in order
            if c in by_chain
        )
        names = [o.name for o in offers]
        categories = [r.category for c, r in by_chain.items() if c in with_category]
        brands = {plain(r.brand) for r in by_chain.values()}
        if products.left_out(names, categories) or (not categories and brands & outside):
            out.out_of_scope += 1
            continue
        said = [products.read(n) for n in names]
        kind, apart = products.one_kind(said)
        reason = "kind" if apart else ""
        if kind is None and not apart:
            out.kind_unknown += 1
            continue
        if kind is not None:
            reason = products.contradiction(said, kind)
        if not reason and gtin in twice:
            reason = "twice"
        cents = [o.cents for o in offers]
        if not reason and max(cents) / min(cents) > MAX_RATIO:
            reason = "price"
        if reason or kind is None:
            out.held.append(Held(gtin, reason or "kind", offers))
            continue
        out.products.append(
            Product(gtin, kind.group, kind.name, products.shown_name(said, kind), offers)
        )
    out.products.sort(key=lambda p: (-p.gap_pct, p.title, p.gtin14))
    return out


def summary(comparison: Comparison, chains: Sequence[Chain]) -> dict[str, Any]:
    """The numbers of one day, for runs.jsonl, the page and the README."""
    items = comparison.products
    gaps = [p.gap_pct for p in items]
    per_chain = Counter(o.chain for p in items for o in p.offers)
    return {
        "products_matched": len(items),
        "retailers": len({o.chain for p in items for o in p.offers}),
        "by_group": dict(Counter(p.group for p in items)),
        "by_chains": {str(n): c for n, c in sorted(Counter(len(p.offers) for p in items).items())},
        "by_chain": {c.id: per_chain[c.id] for c in chains},
        "avg_spread_pct": round(statistics.fmean(gaps), 1) if gaps else None,
        "median_spread_pct": round(statistics.median(gaps), 1) if gaps else None,
        "same_price": sum(1 for g in gaps if g == 0),
        "gap_worth_a_look": sum(1 for g in gaps if g >= LOOK_PCT),
        "lowest_is_a_sale": sum(
            1 for p in items if p.gap_pct and all(o.on_sale for o in p.offers if o.cents == p.low)
        ),
        "shared_barcodes": comparison.shared,
        "out_of_scope": comparison.out_of_scope,
        "kind_unknown": comparison.kind_unknown,
        "held": comparison.held_by(),
        "held_total": len(comparison.held),
    }


def money(cents: int) -> str:
    return f"{cents / 100:.2f}"


def columns(chains: Sequence[Chain]) -> list[str]:
    fixed = ["gtin", "group", "kind", "product", "chains", "lowest_eur", "lowest_at", "highest_eur"]
    return [
        *fixed,
        "gap_pct",
        *(f"{c.id}_{what}" for c in chains for what in ("eur", "on_sale", "name")),
    ]


def write_comparison(path: Path, items: Sequence[Product], chains: Sequence[Chain]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=columns(chains), lineterminator="\n")
        w.writeheader()
        for p in sorted(items, key=lambda x: x.gtin14):
            row: dict[str, Any] = {
                "gtin": p.gtin14,
                "group": p.group,
                "kind": p.kind,
                "product": p.title,
                "chains": len(p.offers),
                "lowest_eur": money(p.low),
                "lowest_at": " ".join(p.lowest),
                "highest_eur": money(p.high),
                "gap_pct": f"{p.gap_pct:.1f}",
            }
            for o in p.offers:
                row[f"{o.chain}_eur"] = money(o.cents)
                row[f"{o.chain}_on_sale"] = "yes" if o.on_sale else "no"
                row[f"{o.chain}_name"] = o.name
            w.writerow(row)


def read_comparison(path: Path, chains: Sequence[Chain]) -> list[Product]:
    if not path.exists():
        return []
    out: list[Product] = []
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            offers = tuple(
                Offer(
                    c.id,
                    row[f"{c.id}_name"],
                    round(float(row[f"{c.id}_eur"]) * 100),
                    row[f"{c.id}_on_sale"] == "yes",
                )
                for c in chains
                if row.get(f"{c.id}_eur")
            )
            out.append(Product(row["gtin"], row["group"], row["kind"], row["product"], offers))
    out.sort(key=lambda p: (-p.gap_pct, p.title, p.gtin14))
    return out


HELD_COLUMNS = ("gtin", "reason", "chain", "name", "eur", "on_sale")


def write_held(path: Path, held: Sequence[Held]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(HELD_COLUMNS)
        for h in sorted(held, key=lambda x: (list(HELD_WHY).index(x.reason), x.gtin14)):
            for o in h.offers:
                sale = "yes" if o.on_sale else "no"
                w.writerow([h.gtin14, h.reason, o.chain, o.name, money(o.cents), sale])


CHANGE_COLUMNS = ("gtin", "product", "event", "chain", "before", "now", "change_pct")


def changes(old: Sequence[Product], new: Sequence[Product]) -> list[dict[str, str]]:
    """What moved between two published comparisons: each chain's price, up or down, and
    a product whose lowest price is now at another chain. A product or a chain that is
    in only one of the two is no change of price and is not listed."""
    before = {p.gtin14: p for p in old}
    out: list[dict[str, str]] = []
    for p in new:
        was = before.get(p.gtin14)
        if was is None:
            continue
        prices = {o.chain: o.cents for o in was.offers}
        for o in p.offers:
            b = prices.get(o.chain)
            if b is None or b == o.cents:
                continue
            out.append(
                {
                    "gtin": p.gtin14,
                    "product": p.title,
                    "event": "price_down" if o.cents < b else "price_up",
                    "chain": o.chain,
                    "before": money(b),
                    "now": money(o.cents),
                    "change_pct": f"{(o.cents - b) / b * 100:.1f}",
                }
            )
        same_chains = {o.chain for o in was.offers} == {o.chain for o in p.offers}
        if same_chains and not set(was.lowest) & set(p.lowest):
            out.append(
                {
                    "gtin": p.gtin14,
                    "product": p.title,
                    "event": "new_lowest",
                    "chain": " ".join(p.lowest),
                    "before": " ".join(was.lowest),
                    "now": " ".join(p.lowest),
                    "change_pct": "",
                }
            )
    return out


def biggest(rows: Sequence[Mapping[str, str]], n: int) -> list[Mapping[str, str]]:
    """The largest price moves first, then the new lowest-price chains."""
    moves = sorted(
        (r for r in rows if r["change_pct"]),
        key=lambda r: (-abs(float(r["change_pct"])), r["product"], r["gtin"]),
    )
    return [*moves, *(r for r in rows if not r["change_pct"])][:n]


@dataclass(frozen=True)
class Against:
    """One product of "your store" against the middle price of the others."""

    kind: str
    title: str
    cents: int
    market: int
    on_sale: bool

    @property
    def difference_pct(self) -> float:
        return round((self.cents - self.market) / self.market * 100, 1)


@dataclass(frozen=True)
class IndexView:
    """The "your price against the others" view of one chain. The price index is the
    median of price / middle price of the other chains, times 100."""

    chain: str
    shared: int
    index: float
    dearest: int
    above: tuple[Against, ...]
    below: tuple[Against, ...]
    by_kind: tuple[tuple[str, float, int], ...]

    @property
    def span(self) -> float:
        """The chart's half width: its longest bar with a margin, at least 6 points."""
        return max([6.0, *(abs(index - 100) * 1.15 for _, index, _ in self.by_kind)])


def alike(rows: Sequence[Against], n: int) -> list[tuple[Against, int]]:
    """The first ``n`` rows that differ, each with how many more are like it: six shades
    of one foundation at one price are one line, not six."""
    out: dict[tuple[str, int, int], tuple[Against, int]] = {}
    for a in rows:
        key = (a.kind, a.cents, a.market)
        first, more = out.get(key, (a, -1))
        out[key] = (first, more + 1)
    return list(out.values())[:n]


def index_view(items: Sequence[Product], chain: str, kinds: int = 14) -> IndexView | None:
    rows: list[Against] = []
    dearest = 0
    for p in items:
        mine = next((o for o in p.offers if o.chain == chain), None)
        others = [o.cents for o in p.offers if o.chain != chain]
        if mine is None or not others:
            continue
        market = round(statistics.median(others))
        rows.append(Against(p.kind, p.title, mine.cents, market, mine.on_sale))
        dearest += mine.cents > max(others)
    if not rows:
        return None

    def index_of(some: Sequence[Against]) -> float:
        return round(statistics.median(a.cents / a.market for a in some) * 100, 1)

    by_kind: dict[str, list[Against]] = {}
    for a in rows:
        by_kind.setdefault(a.kind, []).append(a)
    most = sorted(by_kind.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:kinds]
    chart = sorted(((k, index_of(v), len(v)) for k, v in most), key=lambda x: (-x[1], x[0]))
    return IndexView(
        chain=chain,
        shared=len(rows),
        index=index_of(rows),
        dearest=dearest,
        above=tuple(
            sorted(
                (a for a in rows if a.difference_pct > INDEX_LOOK_PCT),
                key=lambda a: (-a.difference_pct, a.title),
            )
        ),
        below=tuple(
            sorted(
                (a for a in rows if a.difference_pct < -INDEX_LOOK_PCT),
                key=lambda a: (a.difference_pct, a.title),
            )
        ),
        by_kind=tuple(chart),
    )
