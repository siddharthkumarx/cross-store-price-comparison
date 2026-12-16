"""Resting stores: a store that keeps answering 429 is left alone for a week.

The F1 way (its D-080), adopted in D-021 after INC-008: a 429 means "slow down",
so a store that answered 429 in ``REST_AFTER_RUNS`` runs in a row, counting only
runs that asked it something, rests for ``REST_DAYS`` days. A resting store gets no
request at all; the run record lists it under ``retailers_resting`` and the
dashboard shows it as resting. The share of stores read is counted on the stores
that are not resting.

Computed only from ``data/runs.jsonl``, so every run, test and reader gets the same
answer from the same record. Runs inside a store's rest window are not counted
for it, and the count starts again after a rest.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta
from typing import Any

from crossprice.outputs import iso, parse_iso

REST_AFTER_RUNS = 2
REST_DAYS = 7
REST_REASON = f"answered 429 in {REST_AFTER_RUNS} runs in a row"


def answered_429(report: Mapping[str, Any]) -> bool | None:
    """Whether a store answered 429 in a run; ``None`` if the run asked it nothing."""
    log = report.get("request_log") or []
    if not log:
        return None
    return any(str(entry[2]) == "429" for entry in log)


def rest_windows(runs: Iterable[Mapping[str, Any]]) -> dict[str, datetime]:
    """The latest rest end per store that has ever rested, from the run records."""
    until: dict[str, datetime] = {}
    streak: dict[str, int] = {}
    for run in runs:
        reports = run.get("retailers") or []
        if not reports:
            continue  # a crashed run asked nothing that was recorded
        started = parse_iso(str(run["started_at"]))
        for report in reports:
            rid = str(report["retailer_id"])
            if rid in until and started < until[rid]:
                continue  # inside its rest: not counted
            hit = answered_429(report)
            if hit is None:
                continue  # not asked (for example a halt before its first request)
            streak[rid] = streak.get(rid, 0) + 1 if hit else 0
            if streak[rid] >= REST_AFTER_RUNS:
                until[rid] = started + timedelta(days=REST_DAYS)
                streak[rid] = 0
    return until


def resting(runs: Iterable[Mapping[str, Any]], now: datetime) -> dict[str, datetime]:
    """Stores resting at ``now``, with the end of their rest."""
    return {rid: end for rid, end in rest_windows(runs).items() if now < end}


def resting_report(rest: Mapping[str, datetime]) -> list[dict[str, str]]:
    """The run record's ``retailers_resting`` list."""
    return [
        {"retailer_id": rid, "until": iso(rest[rid]), "reason": REST_REASON} for rid in sorted(rest)
    ]
