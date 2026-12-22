"""The pass bar for "our matches are checked", computed from a filled check sheet (D-022).

    python -m crossprice.passbar SHEET.csv --out data/precision/checked.json

A person fills the sheet drawn by ``crossprice.checksheet``: same, not the same or
unsure. Each matcher (barcode, part number, name) is judged alone, on the pairs it
called the same, and passes only when all three hold:

* at least ``MIN_CHECKED`` of its pairs are checked;
* at least ``MIN_RIGHT`` of them are the same product, "unsure" counted as wrong;
* the lower end of the exact (Clopper-Pearson) 95% interval is at least ``MIN_LOWER``.

Pairs count in the sheet's fixed random order and only up to the first one left empty,
so nobody can pass by checking the easy ones. The output holds counts only: the sheet
itself names stores and stays private.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Iterable, Mapping
from datetime import date
from math import comb
from pathlib import Path
from typing import Any

MIN_CHECKED = 200
MIN_RIGHT = 0.98
MIN_LOWER = 0.95
CONFIDENCE = 0.95

MATCHERS = {"barcode": "gtin", "part number": "mpn", "name": "fuzzy"}
SAME, NOT_SAME, UNSURE = "same", "not the same", "unsure"
VERDICT = "same / not the same / unsure"
REASON, DATE = "reason", "date"
SAID_SAME, SAID_NO = "same", "not compared"


def rank_column(matcher: str) -> str:
    """The sheet column with a pair's place in one matcher's random order."""
    return f"order_{matcher.replace(' ', '_')}"


def lower_limit(right: int, checked: int, confidence: float = CONFIDENCE) -> float:
    """Lower end of the exact two-sided interval for ``right`` of ``checked``."""
    if not 0 <= right <= checked:
        raise ValueError("right must be between 0 and checked")
    if right == 0:
        return 0.0
    tail = (1 - confidence) / 2

    def at_least(p: float) -> float:
        """P(X >= right), summed over the wrong ones: few terms when most are right."""
        wrong = checked - right
        return sum(comb(checked, k) * (1 - p) ** k * p ** (checked - k) for k in range(wrong + 1))

    low, high = 0.0, 1.0
    for _ in range(60):
        mid = (low + high) / 2
        low, high = (low, mid) if at_least(mid) > tail else (mid, high)
    return low


def read_sheet(path: Path) -> list[dict[str, str]]:
    """The sheet's rows; a verdict that is not one of the three words is an error."""
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    seen: set[str] = set()
    for n, row in enumerate(rows, start=2):
        verdict = " ".join(row[VERDICT].lower().split())
        if verdict not in ("", SAME, NOT_SAME, UNSURE):
            raise ValueError(f"line {n}: {row[VERDICT]!r} is not same, not the same or unsure")
        if verdict:
            date.fromisoformat(row[DATE].strip())  # a verdict carries the day it was made
        if row["pair"] in seen:
            raise ValueError(f"line {n}: pair {row['pair']} is in the sheet twice")
        seen.add(row["pair"])
        row[VERDICT] = verdict
    return rows


def judge(rows: Iterable[Mapping[str, str]], matcher: str) -> dict[str, Any]:
    """One matcher against the bar."""
    column = rank_column(matcher)
    mine = [r for r in rows if r.get(column)]
    said = sorted((r for r in mine if r["matcher_said"] == SAID_SAME), key=lambda r: int(r[column]))
    counted: list[Mapping[str, str]] = []
    for r in said:
        if not r[VERDICT]:
            break
        counted.append(r)
    checked = len(counted)
    right = sum(1 for r in counted if r[VERDICT] == SAME)
    share = right / checked if checked else None
    lower = lower_limit(right, checked) if checked else None
    refused = [r for r in mine if r["matcher_said"] == SAID_NO and r[VERDICT]]
    missing = []
    if checked < MIN_CHECKED:
        missing.append(f"{MIN_CHECKED - checked} more pairs to check")
    if share is not None and share < MIN_RIGHT:
        missing.append(f"{share:.1%} right, {MIN_RIGHT:.0%} needed")
    if lower is not None and lower < MIN_LOWER:
        missing.append(f"lower 95% limit {lower:.1%}, {MIN_LOWER:.0%} needed")
    return {
        "in_sheet": len(said),
        "checked": checked,
        "right": right,
        "not_the_same": sum(1 for r in counted if r[VERDICT] == NOT_SAME),
        "unsure": sum(1 for r in counted if r[VERDICT] == UNSURE),
        "share_right": round(share, 4) if share is not None else None,
        "lower_95": round(lower, 4) if lower is not None else None,
        "passed": not missing,
        "missing": missing,
        # Close calls: pairs the matcher refused. No part of the bar; they show what it misses.
        "refused_checked": len(refused),
        "refused_but_same": sum(1 for r in refused if r[VERDICT] == SAME),
    }


def report(rows: list[dict[str, str]]) -> dict[str, Any]:
    matchers = {m: judge(rows, m) for m in MATCHERS}
    days = sorted(r[DATE].strip() for r in rows if r[VERDICT])
    return {
        "bar": {"checked": MIN_CHECKED, "share_right": MIN_RIGHT, "lower_95": MIN_LOWER},
        "last_checked": days[-1] if days else None,
        "matchers": matchers,
        "passed": all(m["passed"] for m in matchers.values()),
    }


def load(data: Path) -> dict[str, Any]:
    """The committed result; nothing checked yet when there is none."""
    path = data / "precision" / "checked.json"
    if not path.exists():
        return report([])
    body: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return body


def summary(checked: Mapping[str, Any]) -> str:
    """One line for the README and the dashboard, the same words in both."""
    parts = []
    for name, m in checked["matchers"].items():
        if m["passed"]:
            parts.append(f"{name} matches passed ({m['right']:,} of {m['checked']:,} right)")
        else:
            parts.append(f"{name} {m['checked']:,} of {checked['bar']['checked']} pairs")
    return ("passed: " if checked["passed"] else "not passed yet: ") + ", ".join(parts)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("sheet", type=Path)
    p.add_argument("--out", type=Path, default=None, help="write the counts here (JSON)")
    a = p.parse_args(argv)
    result = report(read_sheet(a.sheet))
    for name, m in result["matchers"].items():
        state = "PASSED" if m["passed"] else "not passed: " + "; ".join(m["missing"])
        print(
            f"{name:<12} {m['right']}/{m['checked']} right of {m['in_sheet']} in the sheet, {state}"
        )
        del m["in_sheet"]  # what a private sheet holds is not published, only what was read
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
