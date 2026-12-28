"""The live check ``pricelists``: one price list page and one file per shop.

Started by hand like every check (D-003): what each shop's file holds, how many of its
rows carry a usable barcode, and how many products the shops share.
"""

from __future__ import annotations

import asyncio
import gzip
import html
import json
import re
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urljoin, urlsplit

import httpx

from crossprice.polite import (
    EdgeGuard,
    PoliteConfig,
    RobotsDisallowed,
    StoreSession,
    StoreStopped,
    detect_block,
    make_client,
)
from crossprice.pricelists import (
    _FILE,
    _STAMP,
    PriceListRow,
    decode,
    newest_link,
    overlap_report,
    parse,
)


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
        raise RobotsDisallowed(url)
    resp = await session._send(url, "text/html,text/csv,*/*")
    reason = detect_block(resp.status_code, str(resp.url), resp.text[:32_768])
    if reason:
        raise StoreStopped(f"blocked: {reason}")
    if resp.status_code != 200:
        raise StoreStopped(f"http {resp.status_code}")
    return resp


async def read_shop(
    client: httpx.AsyncClient, shop: dict[str, str], config: PoliteConfig, edge: EdgeGuard
) -> tuple[dict[str, Any], list[PriceListRow]]:
    out: dict[str, Any] = {"shop": shop["shop"], "page": shop["page"]}
    try:
        page = await read_url(client, shop["page"], config, edge)
        found = newest_link(page.text, str(page.url), shop.get("prefer", ""))
        if found is None:
            return out | {"problem": "no price list link on the page"}, []
        stamp, url = found
        out |= {"file_date": stamp, "file": url}
        body = (await read_url(client, url, config, edge)).content
        rows, stats, cols = parse(body)
        brands = Counter(r.brand for r in rows if r.brand)
        out |= {
            "bytes": len(body),
            "columns": cols,
            "stats": asdict(stats),
            "on_sale": sum(1 for r in rows if r.on_sale),
            "brands": len(brands),
            "examples": [asdict(r) for r in rows[:: max(1, len(rows) // 6)][:6]],
        }
        return out, rows
    except (StoreStopped, RobotsDisallowed, httpx.HTTPError) as exc:
        return out | {"problem": f"{type(exc).__name__}: {exc}"}, []


async def survey_shop(
    client: httpx.AsyncClient,
    shop: dict[str, Any],
    config: PoliteConfig,
    edge: EdgeGuard,
    out_dir: Path,
) -> list[dict[str, Any]]:
    """Scratch: the branch names on a shop's page, and the raw file of a few of them."""
    page = await read_url(client, shop["page"], config, edge)
    links = [urljoin(str(page.url), html.unescape(x).replace("\\/", "/")) for x in _FILE.findall(page.text)]
    today = max("".join(_STAMP.findall(unquote(u))[-1])[:8] for u in links if _STAMP.findall(unquote(u)))
    day = str(shop.get("day") or today)
    names = {}
    for u in links:
        s = _STAMP.findall(unquote(u))
        if s and "".join(s[-1])[:8] == day:
            names[re.sub(r"\?.*", "", unquote(u)).rsplit("/", 1)[-1]] = u
    liked = [n for n in sorted(names) if re.search(shop["prefer"], n)]
    out = [{"shop": shop["shop"], "day": day, "files": len(names), "liked": liked, "links": {n: names[n][:200] for n in liked[:3]}, "len": {n: len(names[n]) for n in liked[:5]}, "all": sorted(names)[:80]}]
    step = max(1, len(liked) // int(shop.get("take", 1)))
    for n in liked[::step][: int(shop.get("take", 1))]:
        body = (await read_url(client, names[n], config, edge)).content
        rows, stats, cols = parse(body)
        (out_dir / f"{shop['shop']}-{len(out)}.csv.gz").write_bytes(gzip.compress(body, 9))
        out.append({"file": n, "bytes": len(body), "stats": asdict(stats), "head": decode(body)[:300]})
        print(shop["shop"], n, len(body), stats.rows, flush=True)
    return out


async def read_all(request: dict[str, Any], edge: EdgeGuard) -> dict[str, Any]:
    config = PoliteConfig(
        delay_s=float(request.get("delay_s", 4.0)), jitter_s=float(request.get("jitter_s", 2.0))
    )
    results: list[dict[str, Any]] = []
    catalogs: dict[str, list[PriceListRow]] = {}
    async with make_client(timeout_s=90.0) as client:
        for shop in request["shops"]:
            result, rows = await read_shop(client, shop, config, edge)
            print(f"{shop['shop']}: {result.get('problem') or result.get('stats')}", flush=True)
            results.append(result)
            if rows:
                catalogs[shop["shop"]] = rows
    return {"results": results, "overlap": overlap_report(catalogs)}


def render_md(meta: dict[str, Any], payload: dict[str, Any]) -> str:
    lines = [
        f"# Price list check `{meta['id']}`",
        "",
        f"- purpose: {meta.get('purpose') or '-'}",
        f"- started: {meta['started_utc']}, finished: {meta['finished_utc']}",
        f"- run: {meta['run_url'] or 'local'}",
        "",
        "| shop | file date | rows | with barcode | on sale | brands | problem |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for r in payload["results"]:
        s = r.get("stats") or {}
        lines.append(
            f"| {r['shop']} | {r.get('file_date', '-')} | {s.get('rows', '-')} "
            f"| {s.get('with_barcode', '-')} | {r.get('on_sale', '-')} "
            f"| {r.get('brands', '-')} | {r.get('problem', '-')} |"
        )
    o = payload["overlap"]
    lines += [
        "",
        f"**{o['barcodes_in_2_or_more']} barcodes stand in two shops or more.** "
        f"By number of shops: {o['by_number_of_shops']}. Same price: {o['same_price']}. "
        f"Median gap: {o['median_gap']}. Gap over 100 %: {o['gap_over_100_pct']}.",
        "",
        "| pair | shared barcodes |",
        "|---|---:|",
    ]
    lines += [f"| {k} | {v} |" for k, v in o["pairs"].items()]
    return "\n".join(lines) + "\n"


def run_check(request: dict[str, Any], edge: EdgeGuard) -> dict[str, Any]:
    return asyncio.run(read_all(request, edge))


def write(out_dir: Path, meta: dict[str, Any], payload: dict[str, Any]) -> None:
    (out_dir / "pricelists.json").write_text(
        json.dumps({"meta": meta} | payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (out_dir / "pricelists.md").write_text(render_md(meta, payload), encoding="utf-8")


def survey(request: dict[str, Any], edge: EdgeGuard, out_dir: Path) -> None:
    async def go() -> list[Any]:
        config = PoliteConfig(delay_s=4.0, jitter_s=2.0)
        out = []
        async with make_client(timeout_s=120.0) as client:
            for shop in request["shops"]:
                try:
                    out.append(await survey_shop(client, shop, config, edge, out_dir))
                except Exception as exc:
                    out.append([{"shop": shop["shop"], "problem": repr(exc)}])
        return out

    (out_dir / "survey.json").write_text(json.dumps(asyncio.run(go()), indent=1, ensure_ascii=False))
