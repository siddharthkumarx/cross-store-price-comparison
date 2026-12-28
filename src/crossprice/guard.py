"""What must hold before a day's prices are published (D-029).

A chain whose file fails a check is left out of the day (its problem is shown); when too
little is left, the whole run is held and the last good comparison stays up, dated.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from crossprice.compare import Product
from crossprice.reading import ChainRead

# The law asks for a new file on the day of a change, so a quiet day may have none.
MAX_AGE = timedelta(days=3)
# A file, or a comparison, with less than this share of the last good one is held.
MIN_SHARE = 0.5
# A chain is compared with three others; with fewer than three chains there is no page.
MIN_CHAINS = 3
# The middle price move of a chain in a day, and its middle price against the others:
# outside these a column or a unit changed, not the prices.
DAY_MOVE = (0.8, 1.25)
AGAINST_OTHERS = (0.5, 2.0)
MIN_PRICES = 100


@dataclass(frozen=True)
class Hold:
    key: str
    message: str


def chain_problem(
    read: ChainRead, now: datetime, last_rows: int | None, before: Mapping[str, int]
) -> str:
    """Why this chain's file is not used today, or "". ``before`` is barcode -> cents of
    the chain in the last published comparison."""
    if read.problem:
        return read.problem
    if read.file is None:
        return "no file"
    age = now - read.file.stamp
    if age > MAX_AGE:
        return f"its newest file is {age.days} days old"
    if last_rows and read.stats.with_barcode < MIN_SHARE * last_rows:
        return (
            f"only {read.stats.with_barcode:,} rows with a barcode, {last_rows:,} in the last run"
        )
    moves = [
        r.price_cents / before[r.gtin14] for r in read.rows if r.gtin14 and before.get(r.gtin14)
    ]
    if len(moves) >= MIN_PRICES:
        middle = statistics.median(moves)
        if not DAY_MOVE[0] <= middle <= DAY_MOVE[1]:
            return f"its middle price moved by a factor of {middle:.2f} since the last run"
    return ""


def against_others(catalogs: Mapping[str, ChainRead]) -> dict[str, str]:
    """Chains whose prices do not fit the other chains' for the same barcodes at all."""
    prices: dict[str, dict[str, int]] = {}
    for chain, read in catalogs.items():
        for r in read.rows:
            if r.gtin14:
                prices.setdefault(r.gtin14, {}).setdefault(chain, r.price_cents)
    out: dict[str, str] = {}
    for chain in catalogs:
        ratios = [
            by[chain] / statistics.median(c for other, c in by.items() if other != chain)
            for by in prices.values()
            if chain in by and len(by) > 1
        ]
        if len(ratios) < MIN_PRICES:
            continue
        middle = statistics.median(ratios)
        if not AGAINST_OTHERS[0] <= middle <= AGAINST_OTHERS[1]:
            out[chain] = f"its middle price is {middle:.2f} times that of the other chains"
    return out


def run_holds(
    items: Sequence[Product], chains_ok: int, chains_total: int, last_products: int | None
) -> list[Hold]:
    holds = []
    if chains_ok < min(MIN_CHAINS, chains_total):
        holds.append(Hold("chains", f"{chains_ok} of {chains_total} chains read"))
    if not items:
        holds.append(Hold("products", "no product to compare"))
    elif last_products and len(items) < MIN_SHARE * last_products:
        holds.append(
            Hold("products", f"{len(items):,} products, {last_products:,} in the last good run")
        )
    return holds
