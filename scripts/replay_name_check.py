"""What the name check (D-022) would have changed in the committed runs. No request.

    uv run python scripts/replay_name_check.py --runs 7 [--details PRIVATE/replay.csv]

For each of the last runs that published, the committed
``data/latest/comparison.csv`` and ``offers.csv`` of that commit are read from git, and every
compared product is judged by the rules of today, with the thresholds that run used. The
table printed names no store; the details (names and links) go only to the file given with
``--details``.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

from crossprice.checksheet import Shelf, add_offers
from crossprice.compare import display_name
from crossprice.identity import CONFLICT, NO_SIZE
from crossprice.match import Thresholds, match, to_offer
from crossprice.retailers import load_retailers

LATEST = "data/latest"
SAME = "compared as before"


def git(*args: str) -> str:
    done = subprocess.run(  # noqa: S603 - fixed git subcommands, no shell
        ["git", *args],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout


def runs(n: int) -> list[tuple[str, str]]:
    """The last ``n`` runs that published, held and crashed ones left out: (sha, run id)."""
    log = git("log", "--format=%h %s", "--grep=^data: run")
    found = re.findall(r"^(\w+) data: run (\w+) \((?:ok|partial)\)$", log, re.MULTILINE)
    return found[:n][::-1]


def replay(sha: str, hosts: dict[str, str]) -> tuple[Counter[str], list[dict[str, str]]]:
    before = list(csv.DictReader(io.StringIO(git("show", f"{sha}:{LATEST}/comparison.csv"))))
    record = json.loads(git("show", f"{sha}:data/runs.jsonl").splitlines()[-1])["comparison"]
    shelf = Shelf("")
    add_offers(shelf, git("show", f"{sha}:{LATEST}/offers.csv"), hosts)
    links = {link: key for key, link in shelf.links.items()}
    by_key = {r.key: r for r in shelf.rows}
    # Only the stores and listings compared that day: resting stores stay out.
    members = [
        {rid: links[r[f"{rid}_url"]] for rid in hosts if r.get(f"{rid}_url")} for r in before
    ]
    read = {rid for m in members for rid in m}
    offers = [to_offer(r) for r in shelf.rows if r.retailer_id in read]
    result = match(offers, Thresholds(**record["matching_precision"]["thresholds"]))
    held = {k: h for h in result.held for k in (h.pair.ordered, h.pair.ordered[::-1])}
    group = {k: i for i, p in enumerate(result.products) for k in p.members.values()}
    counts: Counter[str] = Counter()
    details = []
    for row, stores in zip(before, members, strict=True):
        keys = sorted(stores.values())
        pairs = [(a, b) for i, a in enumerate(keys) for b in keys[i + 1 :]]
        together = len({group.get(k, k) for k in keys}) == 1
        found = [held[p] for p in pairs if p in held]
        status = (
            SAME
            if together
            else (
                CONFLICT
                if any(h.status == CONFLICT for h in found)
                else NO_SIZE
                if found
                else "other"
            )
        )
        counts[status] += 1
        if status != SAME:
            for h in found:
                a, b = (by_key[k] for k in h.pair.ordered)
                details.append(
                    {
                        "run": sha, "status": h.status, "reason": h.reason, "brand": a.brand,
                        "store_a": a.retailer_id, "name_a": display_name(a),
                        "link_a": shelf.links[a.key],
                        "store_b": b.retailer_id, "name_b": display_name(b),
                        "link_b": shelf.links[b.key], "gap_shown_pct": row["spread_pct"],
                    }
                )  # fmt: skip
    return counts, details


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--runs", type=int, default=7)
    p.add_argument("--retailers", type=Path, default=Path("config/retailers.yml"))
    p.add_argument("--details", type=Path)
    a = p.parse_args()
    hosts = {r.id: r.host for r in load_retailers(a.retailers)}
    rows: list[dict[str, str]] = []
    print("| run | compared | stay | conflict | size not stated | other | gaps no longer shown |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for sha, run_id in runs(a.runs):
        counts, details = replay(sha, hosts)
        rows += details
        gaps = sum(1 for d in details if d["gap_shown_pct"] not in ("", "0.0"))
        print(
            f"| {run_id} | {counts.total()} | {counts[SAME]} | "
            f"{counts[CONFLICT]} | {counts[NO_SIZE]} | {counts['other']} | {gaps} |"
        )
    if a.details and rows:
        with a.details.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
