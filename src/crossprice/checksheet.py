"""Draw the check sheet a person fills: what the matchers propose, and close calls (D-022).

    python -m crossprice.checksheet --sources PRIVATE/sources.yml --out PRIVATE/check-sheet.csv

No request is made: the sources are files already read. ``sources.yml`` lives in the
private folder because it, like the sheet, names stores:

    groups:
      - category: ...            # matched alone, as one daily run would
        sources:
          - {kind: offers, path: data/latest/offers.csv, retailers: config/retailers.yml}
          - {kind: catalog, path: ... .csv.gz, id: ..., host: ...}
          - {kind: snapshots, path: folder of <day>/<host>.csv, hosts: [...]}

One row per pair of products, however many shades or sizes they share. Every pair a
matcher calls the same is in the sheet; as many of the closest pairs it refuses follow
the same random order (fixed seed), so any top part of the sheet is a fair sample.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from crossprice.compare import display_name, dollars
from crossprice.match import (
    Offer,
    Pair,
    candidate_pairs,
    check_barcodes,
    gtin_pairs,
    name_check,
    to_offer,
    vet,
)
from crossprice.models import OfferRow
from crossprice.overlap import load_catalog
from crossprice.passbar import DATE, MATCHERS, REASON, SAID_NO, SAID_SAME, VERDICT, rank_column
from crossprice.precision import MIN_THRESHOLD
from crossprice.retailers import load_retailers

SEED = "match-1222"
MATCHER_OF = {tier: name for name, tier in MATCHERS.items()}
SIDE = ("store", "name", "part_number", "barcode", "price_usd", "link")
COLUMNS = [
    "row",
    "pair",
    "category",
    "matcher",
    "matcher_said",
    "matcher_why",
    "score",
    "brand",
    *(f"{c}_a" for c in SIDE),
    *(f"{c}_b" for c in SIDE),
    VERDICT,
    REASON,
    DATE,
    *(rank_column(m) for m in MATCHERS),
]
ProductPair = tuple[tuple[str, int], tuple[str, int]]


@dataclass
class Shelf:
    """The listings of one category, with a link for each."""

    category: str
    rows: list[OfferRow] = field(default_factory=list)
    links: dict[tuple[str, int], str] = field(default_factory=dict)

    def add(self, row: OfferRow, link: str) -> None:
        self.rows.append(row)
        self.links[row.key] = link


def _variant_link(host: str, row: OfferRow) -> str:
    return f"https://{host}/products/{row.handle}?variant={row.variant_id}"


def _offers(shelf: Shelf, path: Path, hosts: dict[str, str]) -> None:
    """The daily run's own state file."""
    with path.open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            title = r["variant_title"]
            row = OfferRow(
                retailer_id=r["retailer_id"],
                product_id=int(r["product_id"]),
                variant_id=int(r["variant_id"]),
                handle=r["handle"],
                brand=r["brand"],
                product_type="",
                product_title=r["product_title"],
                variant_title=title,
                options=() if title == "Default Title" else tuple(title.split(" / "))[:3],
                sku=r["sku"],
                gtin14=r["gtin14"] or None,
                price_cents=int(r["price_cents"]),
                compare_at_cents=None,
                availability="in_stock" if r["available"] == "true" else "out_of_stock",
                observed_at=datetime.fromisoformat(r["valid_from"]),
            )
            if row.retailer_id in hosts:
                shelf.add(row, _variant_link(hosts[row.retailer_id], row))


def _snapshots(shelf: Shelf, folder: Path, hosts: list[str]) -> None:
    """Dated price lists (host, url, brand, title, price): the newest line of each page."""
    newest: dict[tuple[str, str], dict[str, str]] = {}
    for path in sorted(folder.glob("*/*.csv")):
        if path.stem not in hosts:
            continue
        with path.open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                newest[(r["domain"], r["url"])] = r
    for (host, url), r in sorted(newest.items()):
        try:
            cents = round(float(r["price"].replace(",", "")) * 100)
        except ValueError:
            continue
        if cents <= 0:
            continue
        number = zlib.crc32(url.encode())  # the lists carry no product id
        row = OfferRow(
            retailer_id=host,
            product_id=number,
            variant_id=number,
            handle=url.rsplit("/", 1)[-1],
            brand=r["brand"],
            product_type="",
            product_title=r["title"],
            variant_title="",
            options=(),
            sku="",
            gtin14=None,
            price_cents=cents,
            compare_at_cents=None,
            availability="in_stock" if r["stock"] == "in" else "out_of_stock",
            observed_at=datetime.fromisoformat(r["checked_date"]).replace(tzinfo=UTC),
        )
        shelf.add(row, url)


def load(sources: Path) -> list[Shelf]:
    shelves = []
    for group in yaml.safe_load(sources.read_text(encoding="utf-8"))["groups"]:
        shelf = Shelf(group["category"])
        for s in group["sources"]:
            path = (sources.parent / s["path"]).resolve()
            if s["kind"] == "offers":
                stores = load_retailers((sources.parent / s["retailers"]).resolve())
                _offers(shelf, path, {r.id: r.host for r in stores})
            elif s["kind"] == "catalog":
                for row in load_catalog(path, s["id"]):
                    shelf.add(row, _variant_link(s["host"], row))
            elif s["kind"] == "snapshots":
                _snapshots(shelf, path, s["hosts"])
            else:
                raise ValueError(f"unknown source kind {s['kind']!r}")
        shelves.append(shelf)
    return shelves


@dataclass
class Row:
    """One pair of products, as the sheet shows it."""

    shelf: Shelf
    pair: Pair
    said: str
    why: dict[str, str]  # matcher -> its reason
    products: ProductPair

    @property
    def id(self) -> str:
        text = "|".join(f"{rid}:{pid}" for rid, pid in self.products)
        return hashlib.sha256(text.encode()).hexdigest()[:10]

    def rank(self, matcher: str) -> str:
        return hashlib.sha256(f"{SEED}|{matcher}|{self.id}".encode()).hexdigest()


def _why(p: Pair, a: Offer, b: Offer) -> str:
    agree = name_check(a, b, p.tier).reason
    if p.tier == "gtin":
        return f"same barcode; {agree}"
    if p.tier == "mpn":
        return f"same brand and part number; {agree}"
    return f"same brand, name score {p.score:.2f}; {agree}"


def judge(shelf: Shelf) -> tuple[list[Row], list[Row]]:
    """The pairs the matchers call the same, and those they refuse, closest first."""
    offers = [to_offer(r) for r in shelf.rows]
    by_key = {o.key: o for o in offers}
    kept, held = check_barcodes(gtin_pairs(offers)[0], offers)
    pairs = vet(candidate_pairs(offers), by_key)
    apart = {h.pair.ordered for h in held}

    def products(p: Pair) -> ProductPair:
        x, y = (by_key[k] for k in p.ordered)
        return (x.retailer_id, x.product_id), (y.retailer_id, y.product_id)

    def proposed(p: Pair) -> bool:
        ga, gb = by_key[p.a].gtin14, by_key[p.b].gtin14
        return (
            p.reason == "mutual best"
            and p.score >= MIN_THRESHOLD[p.tier]
            and not (ga and gb and ga != gb)
            and p.ordered not in apart
        )

    yes: dict[ProductPair, Row] = {}
    for p in sorted([*kept, *filter(proposed, pairs)], key=lambda p: (-p.score, p.ordered)):
        why = {MATCHER_OF[p.tier]: _why(p, by_key[p.a], by_key[p.b])}
        row = yes.setdefault(products(p), Row(shelf, p, SAID_SAME, {}, products(p)))
        row.why = {**why, **row.why}

    no: dict[ProductPair, Row] = {}

    def refuse(p: Pair, why: str) -> None:
        if products(p) not in yes:
            no.setdefault(
                products(p), Row(shelf, p, SAID_NO, {MATCHER_OF[p.tier]: why}, products(p))
            )

    for h in held:
        refuse(h.pair, f"same barcode, but {h.status}: {h.reason}")
    for p in sorted(pairs, key=lambda p: (-p.score, p.ordered)):
        if proposed(p):
            ga, gb = by_key[p.a].gtin14, by_key[p.b].gtin14
            if ga != gb:
                refuse(p, f"names agree (score {p.score:.2f}), but the barcodes differ")
        elif p.reason == "mutual best":
            refuse(p, f"score {p.score:.2f} is too low")
        elif p.reason.startswith("names: "):
            refuse(p, f"score {p.score:.2f}, but {p.reason.removeprefix('names: ')}")
        else:
            other = "another product fits one of the two better or as well"
            refuse(p, f"score {p.score:.2f}, but {other}")
    return list(yes.values()), list(no.values())


def _shuffled(rows: list[Row], matcher: str) -> list[str]:
    """Ids of the matcher's rows in its own random order, the same on every draw."""
    return [r.id for r in sorted(rows, key=lambda r: r.rank(matcher)) if matcher in r.why]


def draw(shelves: list[Shelf]) -> list[dict[str, str]]:
    """All proposed pairs and as many close calls, in one fair order."""
    yes: list[Row] = []
    no: list[Row] = []
    for shelf in shelves:
        y, n = judge(shelf)
        yes += y
        no += n
    # As many close calls as proposals, for each matcher in each category: the closest ones.
    # Where a matcher refuses too few, the closest of all the others fill up.
    groups = Counter((r.shelf.category, m) for r in yes for m in r.why)
    share = len(yes) / max(1, sum(groups.values()))
    no.sort(key=lambda r: (-r.pair.score, r.id))
    taken: dict[str, Row] = {}
    for (category, m), size in sorted(groups.items()):
        mine = [r for r in no if r.shelf.category == category and m in r.why]
        taken |= {r.id: r for r in mine[: round(size * share)]}
    for r in no:
        if len(taken) >= len(yes):
            break
        taken.setdefault(r.id, r)

    # Each matcher has its own random order over its pairs. A row stands where it comes
    # first, so reading down the sheet completes every matcher's order without a gap.
    ranks: dict[str, dict[str, int]] = defaultdict(dict)
    for rows in (yes, list(taken.values())):
        for m in MATCHERS:
            for i, ident in enumerate(_shuffled(rows, m), start=1):
                ranks[ident][m] = i
    both = sorted([*yes, *taken.values()], key=lambda r: (min(ranks[r.id].values()), r.rank("")))
    listings = {id(s): {o.key: o for o in s.rows} for s in shelves}
    out = []
    for line_no, r in enumerate(both, start=1):
        rows_by_key = listings[id(r.shelf)]
        line = {
            "row": str(line_no),
            "pair": r.id,
            "category": r.shelf.category,
            "matcher": " + ".join(m for m in MATCHERS if m in r.why),
            "matcher_said": r.said,
            "matcher_why": " | ".join(r.why[m] for m in MATCHERS if m in r.why),
            "score": f"{r.pair.score:.2f}",
            "brand": rows_by_key[r.pair.ordered[0]].brand,
            VERDICT: "",
            REASON: "",
            DATE: "",
        }
        for side, key in zip("ab", r.pair.ordered, strict=True):
            o = rows_by_key[key]
            line |= {
                f"store_{side}": o.retailer_id,
                f"name_{side}": display_name(o),
                f"part_number_{side}": o.sku,
                f"barcode_{side}": o.gtin14 or "",
                f"price_usd_{side}": dollars(o.price_cents),
                f"link_{side}": r.shelf.links[key],
            }
        line |= {rank_column(m): str(ranks[r.id].get(m, "")) for m in MATCHERS}
        out.append(line)
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--sources", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    if a.out.exists():
        with a.out.open(encoding="utf-8-sig", newline="") as fh:
            if any(r[VERDICT].strip() for r in csv.DictReader(fh)):
                raise SystemExit(f"{a.out} already has verdicts in it: not overwritten")
    rows = draw(load(a.sources))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} pairs")
    counts: Counter[tuple[str, Any, Any]] = Counter()
    for r in rows:
        for m in r["matcher"].split(" + "):
            counts[(r["category"], m, r["matcher_said"])] += 1
    for (category, m, said), n in sorted(counts.items()):
        print(f"{category:<20} {m:<12} {said:<13} {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
