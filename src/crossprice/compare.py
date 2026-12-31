"""Compare the same product at several store chains.

A product is one barcode (GTIN) that two chains or more list today. Before its prices
are compared, the chains' own names for it are read against each other
(:mod:`crossprice.products`): names that state another kind, size, pack, shade or
strength are set aside with the reason, and so are prices that are more than three
times apart. What is left gets its lowest and highest price and the gap between them.
"""

from __future__ import annotations

import csv
import re
import statistics
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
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
    "size": "the names, or a file's own size column, state another size",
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

    def apart_by(self, pct: float) -> bool:
        """The dearest price is at least ``pct`` percent above the lowest: counted in
        cents, because the gap above is rounded and 9.96% is not 10%."""
        return (self.high - self.low) * 100 >= pct * self.low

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


@dataclass
class _Listed:
    """One barcode at one chain: its first row, and every other row the file has for it."""

    row: PriceListRow
    more: list[PriceListRow] = field(default_factory=list)

    @property
    def two_prices(self) -> bool:
        return any(r.price_cents != self.row.price_cents for r in self.more)

    @property
    def names(self) -> dict[str, str]:
        """Every name the file gives the barcode, with its net content column."""
        return {r.name: r.net for r in (*reversed(self.more), self.row)}


def _by_barcode(
    catalogs: Mapping[str, Iterable[PriceListRow]],
) -> dict[str, dict[str, _Listed]]:
    rows: dict[str, dict[str, _Listed]] = {}
    for chain, catalog in catalogs.items():
        for row in catalog:
            if not row.gtin14 or row.price_cents < MIN_CENTS or row.by_weight:
                continue
            seen = rows.setdefault(row.gtin14, {})
            if chain in seen:
                seen[chain].more.append(row)
            else:
                seen[chain] = _Listed(row)
    return {gtin: by_chain for gtin, by_chain in rows.items() if len(by_chain) > 1}


def _reliable_net(rows: Mapping[str, Mapping[str, _Listed]]) -> set[str]:
    """The chains whose net content column says what their own names say."""
    pairs: dict[str, list[tuple[str, str]]] = {}
    for by_chain in rows.values():
        for chain, listed in by_chain.items():
            if listed.row.net:
                pairs.setdefault(chain, []).append((listed.row.name, listed.row.net))
    return {chain for chain, said in pairs.items() if products.net_agrees(said)}


def build(catalogs: Mapping[str, Sequence[PriceListRow]], order: Sequence[str]) -> Comparison:
    """The comparison of one day. ``order`` is the chains' order on every page."""
    rows = _by_barcode(catalogs)
    # The chains whose file has a category column: an empty one there is an answer too.
    with_category = {c for c, catalog in catalogs.items() if any(r.category for r in catalog)}
    outside = products.outside_brands(
        (r.brand, r.category) for c in with_category for r in catalogs[c]
    )
    reliable = _reliable_net(rows)
    out = Comparison(shared=len(rows))
    for gtin, by_chain in sorted(rows.items()):
        chains = [c for c in order if c in by_chain]
        offers = tuple(
            Offer(c, r.name, r.price_cents, r.on_sale) for c in chains for r in (by_chain[c].row,)
        )
        named = [(n, net if c in reliable else "") for c in chains
                 for n, net in by_chain[c].names.items()]  # fmt: skip
        categories = [by_chain[c].row.category for c in chains if c in with_category]
        brands = {plain(by_chain[c].row.brand) for c in chains}
        if products.left_out([n for n, _ in named], categories) or (
            not categories and brands & outside
        ):
            out.out_of_scope += 1
            continue
        said = [products.read(n, net) for n, net in named]
        kind, apart = products.one_kind(said)
        reason = "kind" if apart else ""
        if kind is None and not apart:
            out.kind_unknown += 1
            continue
        if kind is not None:
            reason = products.contradiction(said, kind)
        if not reason and any(by_chain[c].two_prices for c in chains):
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
        "same_price": sum(1 for p in items if p.low == p.high),
        "gap_worth_a_look": sum(1 for p in items if p.apart_by(LOOK_PCT)),
        "lowest_is_a_sale": sum(
            1
            for p in items
            if p.low < p.high and all(o.on_sale for o in p.offers if o.cents == p.low)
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


def changes(
    old: Sequence[Product], new: Sequence[Product], unknown: Collection[str] = ()
) -> list[dict[str, str]]:
    """What moved between two published comparisons: each chain's price, up or down, and
    a product whose lowest price is now at another chain. A product or a chain that is
    in only one of the two is no change of price and is not listed. Of a chain in
    ``unknown`` the moves cannot be known: its file is not newer than the one before."""
    before = {p.gtin14: p for p in old}
    out: list[dict[str, str]] = []
    for p in new:
        was = before.get(p.gtin14)
        if was is None:
            continue
        # The barcode can stand for another product today: then nothing moved.
        names = {o.chain: o.name for o in was.offers}
        if any(
            o.chain in names and not products.same_thing(names[o.chain], o.name) for o in p.offers
        ):
            continue
        prices = {o.chain: o.cents for o in was.offers}
        for o in p.offers:
            b = prices.get(o.chain)
            if b is None or b == o.cents or o.chain in unknown:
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
        cheapest = {*was.lowest, *p.lowest}
        if same_chains and not set(was.lowest) & set(p.lowest) and not cheapest & set(unknown):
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


@dataclass(frozen=True)
class Moves:
    """The price moves of one kind of product at one chain in one direction."""

    kind: str
    chain: str
    up: bool
    rows: tuple[Mapping[str, str], ...]

    @property
    def least(self) -> str:
        return min((r["change_pct"].lstrip("-") for r in self.rows), key=float)

    @property
    def most(self) -> str:
        return max((r["change_pct"].lstrip("-") for r in self.rows), key=float)

    @property
    def steps(self) -> list[tuple[Mapping[str, str], str]]:
        """One line per step from one price to another, with every product that took it."""
        out: dict[tuple[str, str], list[Mapping[str, str]]] = {}
        for r in self.rows:
            out.setdefault((r["before"], r["now"]), []).append(r)
        return [(rows[0], told(rows)) for rows in out.values()]


def told(rows: Iterable[Mapping[str, str]]) -> str:
    """The products of one kind without the kind: "shade 1; shade 2 (2 products)"."""
    counts = Counter(r["product"].partition(", ")[2] or "no size or shade given" for r in rows)

    def order(item: tuple[str, int]) -> list[tuple[int, str]]:
        return [(int(x or 0) if x.isdigit() else -1, x) for x in re.split(r"(\d+)", item[0])]

    return "; ".join(
        what if n == 1 else f"{what} ({n:,} products)"
        for what, n in sorted(counts.items(), key=order)
    )


def moves(rows: Iterable[Mapping[str, str]]) -> list[Moves]:
    """Every price move, told once per kind, chain and direction: fourteen hair dyes that
    one chain made dearer are one line with fourteen rows. The most rows first."""
    groups: dict[tuple[str, str, bool], list[Mapping[str, str]]] = {}
    for r in rows:
        if r["change_pct"]:
            key = (r["product"].split(",")[0], r["chain"], r["event"] == "price_up")
            groups.setdefault(key, []).append(r)
    order = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    return [
        Moves(kind, chain, up, tuple(biggest(some, len(some)))) for (kind, chain, up), some in order
    ]


@dataclass(frozen=True)
class NewLowest:
    """Products whose cheapest chain was ``before`` and is ``now``: ids, space between."""

    before: str
    now: str
    rows: tuple[Mapping[str, str], ...]

    @property
    def kinds(self) -> list[tuple[str, int, str]]:
        """Each kind of product, how many, and which ones."""
        out: dict[str, list[Mapping[str, str]]] = {}
        for r in self.rows:
            out.setdefault(r["product"].partition(", ")[0], []).append(r)
        return [(kind, len(rows), told(rows)) for kind, rows in out.items()]


def new_lowest(rows: Iterable[Mapping[str, str]]) -> list[NewLowest]:
    groups: dict[tuple[str, str], list[Mapping[str, str]]] = {}
    for r in rows:
        if r["event"] == "new_lowest":
            groups.setdefault((r["before"], r["now"]), []).append(r)
    order = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    return [
        NewLowest(before, now, tuple(sorted(some, key=lambda r: (r["product"], r["gtin"]))))
        for (before, now), some in order
    ]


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

    def off_by(self, pct: float) -> bool:
        """More than ``pct`` percent above the others (below, for a negative one)."""
        apart = (self.cents - self.market) * 100
        return apart > pct * self.market if pct > 0 else apart < pct * self.market


@dataclass(frozen=True)
class IndexView:
    """The "your price against the others" view of one chain. The price index is the
    median of price / middle price of the other chains, times 100. ``below`` leaves the
    chain's own sale prices out: a sale is meant to be low."""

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


def widest(items: Sequence[Product]) -> list[tuple[Product, int]]:
    """The product with the widest gap of every kind, and how many products of that kind
    are compared: one line per kind, so no kind fills the list."""
    counts = Counter(p.kind for p in items)
    first: dict[str, Product] = {}
    for p in items:
        kept = first.get(p.kind)
        if kept is None or (p.high * kept.low, kept.title) > (kept.high * p.low, p.title):
            first[p.kind] = p
    rows = sorted(first.values(), key=lambda p: (-p.gap_pct, p.title))
    return [(p, counts[p.kind]) for p in rows]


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
                (a for a in rows if a.off_by(INDEX_LOOK_PCT)),
                key=lambda a: (-a.difference_pct, a.title),
            )
        ),
        below=tuple(
            sorted(
                (a for a in rows if a.off_by(-INDEX_LOOK_PCT) and not a.on_sale),
                key=lambda a: (a.difference_pct, a.title),
            )
        ),
        by_kind=tuple(chart),
    )
