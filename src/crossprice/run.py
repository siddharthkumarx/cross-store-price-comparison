"""The daily run: read four price files, compare them, publish or hold.

    python -m crossprice.run [--chains config/chains.yml] [--data data] [--slot ISO]

Exit codes: 0 every chain read and published, 2 published without one chain, 3 held
(nothing published), 1 crashed. Every run writes one line to ``data/runs.jsonl``.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from crossprice import __version__, compare, guard
from crossprice.chains import Chain, load_chains
from crossprice.outputs import (
    append_changes,
    append_run,
    build_feed,
    build_status,
    file_order,
    iso,
    last_published,
    published,
    read_runs,
    write_json,
    write_status,
)
from crossprice.polite import EdgeGuard, PoliteConfig
from crossprice.reading import ChainRead, run_reads
from crossprice.schedule import dispatch_slot

EXIT_OK, EXIT_CRASHED, EXIT_PARTIAL, EXIT_HELD = 0, 1, 2, 3
# Page and file of four chains with their robots.txt take about a minute; the run stops
# asking after this.
BUDGET_S = 900.0

Reader = Callable[[Sequence[Chain], datetime], list[ChainRead]]


@dataclass(frozen=True)
class RunConfig:
    chains: Path = Path("config/chains.yml")
    public: Path = Path("config/public.yml")
    data: Path = Path("data")
    slot: str | None = None


def live_reader(chains: Sequence[Chain], now: datetime) -> list[ChainRead]:
    # A 429 means slow down: that chain is not asked again in this run (D-021).
    edge = EdgeGuard(
        interval_s=3.0,
        jitter_s=1.5,
        deadline=time.monotonic() + BUDGET_S,
        store_scoped=True,
        retry_429=False,
    )
    return run_reads(chains, now, PoliteConfig(delay_s=4.0, jitter_s=2.0), edge)


def _env_run_meta() -> dict[str, Any]:
    server, repo, run_id = (
        os.environ.get("GITHUB_SERVER_URL"),
        os.environ.get("GITHUB_REPOSITORY"),
        os.environ.get("GITHUB_RUN_ID"),
    )
    meta: dict[str, Any] = {
        "trigger": os.environ.get("GITHUB_EVENT_NAME", "local"),
        "git_sha": os.environ.get("GITHUB_SHA"),
        "run_url": f"{server}/{repo}/actions/runs/{run_id}" if server and repo and run_id else None,
        "version": __version__,
    }
    # A dispatch that named its slot: the on-time trigger, or the watchdog (F1 INC-009).
    slot = dispatch_slot(os.environ.get("DISPATCH_SLOT", ""))
    if meta["trigger"] == "workflow_dispatch" and slot:
        meta["dispatch"] = {"slot": slot, "by": os.environ.get("DISPATCH_BY") or "trigger"}
    return meta


def _last_rows(last: dict[str, Any] | None) -> dict[str, int]:
    return {
        r["retailer_id"]: int(r["with_barcode"])
        for r in (last or {}).get("retailers", [])
        if r["status"] == "ok"
    }


def checks(
    reads: Sequence[ChainRead], summary: dict[str, Any], now: datetime
) -> list[dict[str, Any]]:
    ok = [r for r in reads if not r.problem]
    ages = [(now - r.file.stamp).total_seconds() / 3600 for r in ok if r.file]
    twice = sum(r.stats.barcode_twice for r in ok)
    return [
        {
            "id": "retailers_read",
            "label": "Chains read completely",
            "ok": len(ok) == len(reads),
            "value": f"{len(ok)}/{len(reads)}",
        },
        {
            "id": "file_age",
            "label": "Oldest price file used, hours",
            "ok": bool(ages) and max(ages) <= 48,
            "value": round(max(ages), 1) if ages else None,
        },
        {
            "id": "barcodes",
            "label": "Rows with a usable barcode",
            "ok": True,
            "value": sum(r.stats.with_barcode for r in ok),
        },
        {
            "id": "barcode_twice",
            "label": "Barcodes that one file lists twice",
            "ok": True,
            "value": twice,
        },
        {
            "id": "set_aside",
            "label": "Products set aside because the chains' names or prices disagree",
            "ok": True,
            "value": summary["held_total"],
        },
        {"id": "currency", "label": "Prices in euro", "ok": True, "value": "EUR"},
    ]


def process(
    cfg: RunConfig, chains: Sequence[Chain], reads: list[ChainRead], now: datetime, started: float
) -> tuple[int, dict[str, Any]]:
    data = cfg.data
    path = data / "latest" / "comparison.csv"
    last = last_published(read_runs(data))
    old = compare.read_comparison(path, chains) if last else []
    rows_before = _last_rows(last)
    for read in reads:
        before = {p.gtin14: o.cents for p in old for o in p.offers if o.chain == read.chain}
        read.problem = guard.chain_problem(read, now, rows_before.get(read.chain), before)
    usable = {r.chain: r for r in reads if not r.problem}
    for chain, why in guard.against_others(usable).items():
        usable.pop(chain).problem = why
    result = compare.build({c: r.rows for c, r in usable.items()}, [c.id for c in chains])
    summary = compare.summary(result, chains)
    last_products = (last or {}).get("comparison", {}).get("products_matched")
    holds = guard.run_holds(result.products, len(usable), len(chains), last_products)
    failed = [r for r in reads if r.problem]
    status = "held" if holds else ("partial" if failed else "ok")
    moved: list[dict[str, str]] = []
    if not holds:
        runs = published(read_runs(data))
        unknown = [c for c, r in usable.items() if r.file and file_order(runs, c, r.file.stamp)]
        moved = compare.changes(old, result.products, unknown)
        append_changes(data, moved, now)
        compare.write_comparison(path, result.products, chains)
        compare.write_held(data / "latest" / "held.csv", result.held)
    record: dict[str, Any] = {
        "run_id": now.strftime("%Y%m%dT%H%M%SZ"),
        "started_at": iso(now),
        "finished_at": iso(datetime.now(UTC)),
        "duration_s": round(time.monotonic() - started, 1),
        "status": status,
        "slot": cfg.slot,
        **_env_run_meta(),
        "retailers_ok": len(usable),
        "retailers_total": len(chains),
        "retailers_not_updated": [
            {"retailer_id": r.chain, "status": "failed", "reason": r.problem} for r in failed
        ],
        "offers_live": sum(r.stats.with_barcode for r in usable.values()),
        "changes_total": len(moved),
        "comparison": summary,
        "guard": {"holds": [{"key": h.key, "message": h.message} for h in holds]},
        "checks": checks(reads, summary, now),
        "retailers": [r.report() for r in reads],
    }
    append_run(data, record)
    finish_outputs(cfg)
    code = EXIT_HELD if holds else (EXIT_PARTIAL if failed else EXIT_OK)
    return code, record


def finish_outputs(cfg: RunConfig) -> None:
    """status.json, badges and the public feed, from runs.jsonl only."""
    now = datetime.now(UTC)
    runs = read_runs(cfg.data)
    status = build_status(runs, now)
    write_status(cfg.data, status)
    public = yaml.safe_load(cfg.public.read_text(encoding="utf-8")) if cfg.public.exists() else {}
    if public:
        write_json(cfg.data / "public" / "feed.json", build_feed(runs, status, public, now))


def run(cfg: RunConfig, now: datetime | None = None, reader: Reader = live_reader) -> int:
    started = time.monotonic()
    run_at = (now or datetime.now(UTC)).replace(microsecond=0)
    try:
        chains = load_chains(cfg.chains)
        code, record = process(cfg, chains, reader(chains, run_at), run_at, started)
    except Exception as exc:
        append_run(
            cfg.data,
            {
                "run_id": run_at.strftime("%Y%m%dT%H%M%SZ"),
                "started_at": iso(run_at),
                "finished_at": iso(datetime.now(UTC)),
                "duration_s": round(time.monotonic() - started, 1),
                "status": "crashed",
                "slot": cfg.slot,
                **_env_run_meta(),
                "error": f"{type(exc).__name__}: {exc}"[:500],
            },
        )
        finish_outputs(cfg)
        traceback.print_exc()
        return EXIT_CRASHED
    c = record["comparison"]
    print(
        f"status={record['status']} chains={record['retailers_ok']}/{record['retailers_total']} "
        f"products={c['products_matched']} held={c['held_total']} "
        f"changes={record['changes_total']} duration_s={record['duration_s']}",
        flush=True,
    )
    return code


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--chains", type=Path, default=Path("config/chains.yml"))
    p.add_argument("--data", type=Path, default=Path("data"))
    p.add_argument("--slot", default=None, help="the schedule slot this run fills (ISO, UTC)")
    a = p.parse_args(argv)
    return run(RunConfig(chains=a.chains, data=a.data, slot=a.slot or None))


if __name__ == "__main__":
    sys.exit(main())
