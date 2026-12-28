"""Live-checks runner for .github/workflows/checks.yml.

The development sandbox cannot reach shops, so a new chain is tried here first: the
check is described in ``checks/request.yml``, runs on one GitHub Actions runner started
by hand (``workflow_dispatch``) and commits its results to ``checks/results/<id>/``.

    python -m crossprice.checks checks/request.yml

``check: pricelists`` reads one price list page and one file per chain and reports what
the file holds, how many rows carry a usable barcode and how many products the chains
share.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from crossprice.chains import Chain
from crossprice.polite import USER_AGENT, EdgeGuard, PoliteConfig
from crossprice.pricelists import overlap_report
from crossprice.reading import ChainRead, run_reads

RESULTS_DIR = Path("checks/results")


def run_meta(request: dict[str, Any], started: datetime) -> dict[str, Any]:
    return {
        "id": request["id"],
        "check": request["check"],
        "purpose": request.get("purpose"),
        "started_utc": started.isoformat(timespec="seconds"),
        "finished_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": os.environ.get("GITHUB_SHA"),
        "run_url": (
            f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}"
            f"/actions/runs/{os.environ['GITHUB_RUN_ID']}"
            if "GITHUB_RUN_ID" in os.environ
            else None
        ),
        "runner": f"{platform.system()} {platform.machine()} / Python {platform.python_version()}",
        "user_agent": USER_AGENT,
    }


def result_of(read: ChainRead) -> dict[str, Any]:
    brands = Counter(r.brand for r in read.rows if r.brand)
    step = max(1, len(read.rows) // 6)
    return {
        **read.report(),
        "brands": len(brands),
        "rows_shown": [
            {"name": r.name, "brand": r.brand, "price_cents": r.price_cents, "gtin14": r.gtin14}
            for r in read.rows[::step][:6]
        ],
    }


def render_md(meta: dict[str, Any], reads: list[ChainRead], overlap: dict[str, Any]) -> str:
    lines = [
        f"# Price list check `{meta['id']}`",
        "",
        f"- purpose: {meta.get('purpose') or '-'}",
        f"- started: {meta['started_utc']}, finished: {meta['finished_utc']}",
        f"- run: {meta['run_url'] or 'local'}",
        "",
        "| chain | file date | rows | with barcode | on sale | problem |",
        "|---|---|---:|---:|---:|---|",
    ]
    for r in reads:
        rep = r.report()
        lines.append(
            f"| {r.chain} | {rep['file_date'] or '-'} | {rep['rows']} | {rep['with_barcode']} "
            f"| {rep['on_sale']} | {r.problem or '-'} |"
        )
    lines += [
        "",
        f"**{overlap['barcodes_in_2_or_more']} barcodes stand in two chains or more.** "
        f"Same price: {overlap['same_price']}. Median gap: {overlap['median_gap']}.",
        "",
        "| pair | shared barcodes |",
        "|---|---:|",
        *(f"| {pair} | {n} |" for pair, n in overlap["pairs"].items()),
    ]
    return "\n".join(lines) + "\n"


def run_request(request_path: Path) -> int:
    request = yaml.safe_load(request_path.read_text(encoding="utf-8"))
    if request["check"] != "pricelists":
        print(f"unknown check: {request['check']}", file=sys.stderr)
        return 2
    out_dir = RESULTS_DIR / str(request["id"])
    if out_dir.exists():
        print(f"{out_dir} exists: give the request a new id", file=sys.stderr)
        return 2
    started = datetime.now(UTC)
    chains = [
        Chain(id=c["shop"], alias=c["shop"], kind="", page=c["page"], branch=c.get("prefer", "."))
        for c in request["shops"]
    ]
    edge = EdgeGuard(interval_s=float(request.get("edge_interval_s", 3.0)), jitter_s=1.5)
    config = PoliteConfig(delay_s=float(request.get("delay_s", 4.0)), jitter_s=2.0)
    reads = run_reads(chains, started, config, edge)
    overlap = overlap_report({r.chain: r.rows for r in reads if r.rows})
    meta = run_meta(request, started)
    out_dir.mkdir(parents=True)
    body = {"meta": meta, "results": [result_of(r) for r in reads], "overlap": overlap}
    (out_dir / "pricelists.json").write_text(
        json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (out_dir / "pricelists.md").write_text(render_md(meta, reads, overlap), encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path, help="path to checks/request.yml")
    args = parser.parse_args(argv)
    return run_request(args.request)


if __name__ == "__main__":
    raise SystemExit(main())
