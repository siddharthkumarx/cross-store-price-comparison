"""Read today's price file of each chain: one page and one download a chain, politely."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

import httpx

from crossprice.chains import Chain
from crossprice.polite import (
    EdgeGuard,
    PoliteConfig,
    RobotsDisallowed,
    StoreSession,
    StoreStopped,
    detect_block,
    make_client,
)
from crossprice.pricelists import ParseStats, PriceFile, PriceListRow, files_on_page, parse, pick


@dataclass
class ChainRead:
    """What one chain gave today. ``problem`` is empty when its file was read."""

    chain: str
    file: PriceFile | None = None
    rows: list[PriceListRow] = field(default_factory=list)
    stats: ParseStats = field(default_factory=ParseStats)
    size: int = 0
    problem: str = ""

    def report(self) -> dict[str, Any]:
        return {
            "retailer_id": self.chain,
            "status": "failed" if self.problem else "ok",
            "reason": self.problem,
            "file": self.file.name if self.file else None,
            "file_date": self.file.stamp.isoformat(timespec="minutes") if self.file else None,
            "bytes": self.size,
            "on_sale": sum(1 for r in self.rows if r.on_sale),
            **asdict(self.stats),
        }


async def read_url(
    client: httpx.AsyncClient, url: str, config: PoliteConfig, edge: EdgeGuard
) -> httpx.Response:
    """One GET at our pace, robots.txt of that host first."""
    parts = urlsplit(url)
    session = StoreSession(
        client=client, base_url=f"{parts.scheme}://{parts.netloc}", config=config, edge=edge
    )
    robots = await session.load_robots()
    if session.stopped_reason:
        raise StoreStopped(session.stopped_reason)
    if not robots.allows(url):
        raise RobotsDisallowed(f"robots.txt disallows {parts.netloc}{parts.path}")
    resp = await session._send(url, "text/html,text/csv,*/*")
    reason = detect_block(resp.status_code, str(resp.url), resp.text[:32_768])
    if reason:
        raise StoreStopped(f"blocked: {reason}")
    if resp.status_code != 200:
        raise StoreStopped(f"http {resp.status_code}")
    return resp


async def read_chain(
    client: httpx.AsyncClient, chain: Chain, now: datetime, config: PoliteConfig, edge: EdgeGuard
) -> ChainRead:
    out = ChainRead(chain.id)
    try:
        page = await read_url(client, chain.page, config, edge)
        files = files_on_page(page.text, str(page.url))
        out.file = pick(files, chain.branch, now)
        if out.file is None:
            out.problem = f"no price file of our branch among {len(files)} on the page"
            return out
        body = (await read_url(client, out.file.url, config, edge)).content
        out.size = len(body)
        out.rows, out.stats, _ = parse(body)
        if not out.stats.with_barcode:
            out.problem = "the file has no row with a usable barcode"
    except (StoreStopped, RobotsDisallowed, httpx.HTTPError, httpx.InvalidURL) as exc:
        out.problem = f"{type(exc).__name__}: {exc}"[:200]
    return out


async def read_all(
    chains: Sequence[Chain], now: datetime, config: PoliteConfig, edge: EdgeGuard
) -> list[ChainRead]:
    """The chains one after the other: four files a day need no hurry."""
    reads: list[ChainRead] = []
    async with make_client(timeout_s=90.0) as client:
        for chain in chains:
            got = await read_chain(client, chain, now, config, edge)
            print(
                f"{chain.id:<14} {got.problem or 'ok'} rows={got.stats.rows} "
                f"barcodes={got.stats.with_barcode} file={got.file.name if got.file else '-'}",
                flush=True,
            )
            reads.append(got)
    return reads


def run_reads(
    chains: Sequence[Chain], now: datetime, config: PoliteConfig, edge: EdgeGuard
) -> list[ChainRead]:
    return asyncio.run(read_all(chains, now, config, edge))
