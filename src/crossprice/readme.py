"""Render README.md and the dataset card (data/README.md) from the latest real run.

    python -m crossprice.readme [--data data]

Run by the daily workflow after every run, so every number, real row and
"what changed today" line matches the newest committed data. Templates live in
``templates/``; rendered files never contain template syntax or HTML comments
(tests/test_readme.py).

The owner's wording rule: no public text uses a word in ``BANNED`` ("free sample" is
the one allowed use of "sample"; prose says "such as"). ``check_rendered`` fails the
render on one, in every branch of the templates and in both rendered files, before
anything is written; the stores' own text (store, brand and product names, links) is
theirs and is left out of that check.

Owner decision (9 Dec 2026): the README shows stores by their alias (category and
letter, config/retailers.yml) and products by a generic name (crossprice.naming),
never a store's or a brand's own name; the data files keep the store ids.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from crossprice.naming import brands, generic_name
from crossprice.outputs import last_published
from crossprice.passbar import load as load_checked
from crossprice.passbar import summary as checked_summary
from crossprice.precision import held_back
from crossprice.retailers import aliases, load_retailers

ROOT = Path(__file__).resolve().parents[2]
BANNED = re.compile(
    r"\b(?:exampl\w*|sampl\w*|illustrative|synthetic|invented|dumm(?:y|ies)|"
    r"placeholders?|mock\s+data|demo\s+data|fakes?|lorem)\b",
    re.IGNORECASE,
)
ALLOWED = re.compile(r"\bfree\s+samples?\b", re.IGNORECASE)
TEMPLATES = ("README.md.j2", "DATASET_CARD.md.j2")
EVENT_WORDS = {
    "price_down": ("price drop", "price drops"),
    "price_up": ("price rise", "price rises"),
    "new_lowest": ("new lowest-price store", "new lowest-price stores"),
    "out_of_stock": ("sold out at a store", "sold out at a store"),
    "back_in_stock": ("back in stock at a store", "back in stock at a store"),
}
COMPARISON_FIELDS = [
    (
        "product_key",
        "text",
        "The product's GTIN-14 barcode, or `M` + a stable id for a non-barcode match",
    ),
    ("brand", "text", "Brand, as the first store lists it"),
    ("product", "text", "Product name and option (shade, size), as the first store lists it"),
    ("gtin", "14 digits or empty", "GTIN-14 barcode when the two stores share one"),
    (
        "match_tier",
        "text",
        "`gtin` (barcode), `mpn` (brand + part number) or `fuzzy` (brand + name)",
    ),
    ("match_confidence", "0 to 1", "Score of the weakest link in the match; 1.00 for barcode"),
    ("retailers", "integer", "Stores that sell the product"),
    ("retailers_in_stock", "integer", "Stores that have it in stock"),
    ("lowest_price_usd", "USD", "Lowest in-stock price (lowest of all when none is in stock)"),
    ("lowest_price_retailers", "text", "Store id(s) at the lowest price"),
    ("highest_price_usd", "USD", "Highest in-stock price"),
    (
        "spread_pct",
        "percent or empty",
        "(highest - lowest) / lowest x 100, in-stock prices, 2+ stores",
    ),
    ("<store>_price_usd", "USD or empty", "That store's price (one column per store)"),
    ("<store>_in_stock", "yes / no / empty", "That store's stock"),
    ("<store>_url", "URL or empty", "The product page at that store"),
]


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def incidents(path: Path) -> list[dict[str, str]]:
    """Headings and fix lines of docs/incidents.md."""
    if not path.exists():
        return []
    out: list[dict[str, str]] = []
    for block in re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.MULTILINE)[1:]:
        head = block.splitlines()[0].strip()
        fix = re.search(r"\*\*Fix:\*\*\s*(.+?)(?:\n- \*\*|\Z)", block, re.DOTALL)
        what = re.search(r"\*\*What happened:\*\*\s*(.+?)(?:\n- \*\*|\Z)", block, re.DOTALL)
        out.append(
            {
                "id": head.split(" - ")[0],
                "title": head.split(" - ", 1)[-1],
                "what": " ".join(what.group(1).split()) if what else "",
                "fix": " ".join(fix.group(1).split()) if fix else "",
            }
        )
    return out


def change_summary(rows: list[dict[str, str]]) -> str:
    counts = Counter(r["event"] for r in rows)
    parts = []
    for key, (one, many) in EVENT_WORDS.items():
        n = counts.get(key, 0)
        if n:
            parts.append(f"{n:,} {one if n == 1 else many}")
    return ", ".join(parts) if parts else "no changes on the compared products"


# Fields whose real value is a brand, a store's own text or a store id: the data
# dictionary says where to find them instead of showing them.
IN_FILE_ONLY = ("brand", "product", "lowest_price_retailers")


def sample_rows(
    rows: list[dict[str, str]],
    names: dict[str, str],
    n: int = 5,
    avoid: Iterable[str] = (),
) -> list[dict[str, Any]]:
    """Real rows for the README: products with a price gap first, then most stores in
    stock, barcode matches, and the widest gaps. ``names`` maps store ids to aliases."""

    def key(r: dict[str, str]) -> tuple[bool, int, bool, float]:
        spread = float(r["spread_pct"])
        return (spread > 0, int(r["retailers_in_stock"]), r["match_tier"] == "gtin", spread)

    picked = sorted((r for r in rows if r["spread_pct"]), key=key, reverse=True)[:n]
    out = []
    for r in picked:
        lows = [names.get(x, x) for x in r["lowest_price_retailers"].split()]
        out.append(
            {
                **r,
                "lowest_names": ", ".join(lows),
                "title": generic_name(r["product"], r["brand"], avoid),
            }
        )
    return out


def context(data: Path, root: Path = ROOT) -> dict[str, Any]:
    public = yaml.safe_load((root / "config" / "public.yml").read_text(encoding="utf-8"))
    retailers = load_retailers(root / "config" / "retailers.yml")
    names = aliases(retailers)
    avoid = sorted(brands(data) | {r.name for r in retailers})
    runs = [json.loads(x) for x in (data / "runs.jsonl").read_text().splitlines() if x]
    last, last_good = runs[-1], last_published(runs)
    if last_good is None:
        raise ValueError("no good run yet: nothing to render")
    status = json.loads((data / "status.json").read_text())
    comparison = _read_csv(data / "latest" / "comparison.csv")
    day = last_good["started_at"][:10]
    changes = _read_csv(data / "changes" / day[:4] / f"{day}.csv")
    precision_path = data / "precision" / "latest.json"
    precision = json.loads(precision_path.read_text()) if precision_path.exists() else None
    comp = last_good["comparison"]
    checked = load_checked(data)
    repo_url = f"https://github.com/{public['repo']}"
    blob = f"{repo_url}/blob/{public['branch']}"
    first = runs[0]["started_at"][:10]
    vertical = retailers[0].vertical.replace("-", " ") if retailers else ""
    return {
        "pub": public,
        "repo_url": repo_url,
        "blob": blob,
        "badge": f"https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/{public['repo']}/{public['branch']}/data/badges",
        "last": last,
        "lg": last_good,
        "status": status,
        "comp": comp,
        "precision": precision,
        "held": held_back(precision),
        # Barcode pairs not compared for their names (D-022); absent in older records.
        "apart": comp.get("held"),
        "checked": checked,
        "checked_summary": checked_summary(checked),
        "precision_file": f"{blob}/data/precision/{day[:4]}/{day}.json",
        "retailers": retailers,
        "names": names,
        "vertical": vertical,
        "day": day,
        "first_day": first,
        "rows": sample_rows(comparison, names, avoid=avoid),
        "changes": [
            {**c, "title": generic_name(c["product"], c["brand"], avoid)} for c in changes[:6]
        ],
        "change_count": len(changes),
        "change_summary": change_summary(changes),
        "checks": last_good.get("checks", []),
        "incidents": incidents(root / "docs" / "incidents.md"),
        "fields": COMPARISON_FIELDS,
        # The data dictionary's "Real value" column: the first row of the comparison.
        "real_row": comparison[0] if comparison else {},
        "in_file_only": IN_FILE_ONLY,
        # The stores' own words shown in the README (check_rendered leaves them out):
        # the real values of the first row and the options in the generic names.
        "store_text": [
            str(v)
            for k, v in (comparison[0] if comparison else {}).items()
            if v and k not in IN_FILE_ONLY
        ]
        + [r["title"] for r in sample_rows(comparison, names, avoid=avoid)]
        + [generic_name(c["product"], c["brand"], avoid) for c in changes[:6]]
        + list(names.values()),
    }


def banned_words(text: str) -> list[str]:
    """Words of the owner's wording rule in ``text``, as written ("free sample" allowed)."""
    return BANNED.findall(ALLOWED.sub(" ", text))


def template_words(source: str) -> list[str]:
    """Banned words in a template's own text: every branch, Jinja code left out."""
    return banned_words(re.sub(r"\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\}", " ", source, flags=re.S))


def check_rendered(text: str, store_text: list[str] | tuple[str, ...] = ()) -> list[str]:
    """Problems of a rendered file: template leftovers, and banned words outside the
    stores' own text (longest first, so a product name goes before its words)."""
    problems = [f"contains {x!r}" for x in ("{{", "{%", "<!--") if x in text]
    own = re.sub(r"\]\([^)\s]*\)", "]()", text)  # link targets: store URLs
    for value in sorted(set(store_text), key=len, reverse=True):
        if len(value) >= 3:
            own = own.replace(value, " ")
    return problems + [f"banned word {w!r}" for w in banned_words(own)]


def render(template: Path, ctx: dict[str, Any]) -> str:
    # Markdown, not HTML: autoescaping would corrupt it. Table cells use the `md` filter.
    env = Environment(
        loader=FileSystemLoader(str(template.parent)),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
        autoescape=False,  # noqa: S701  (Markdown output, see above)
    )
    env.filters["md"] = lambda v: str(v).replace("|", "\\|")
    env.filters["usd"] = lambda v: f"${float(v):,.2f}" if v not in ("", None) else ""
    env.filters["n"] = lambda v: f"{int(v):,}"
    text = env.get_template(template.name).render(**ctx)
    return "\n".join(line.rstrip() for line in text.splitlines()).strip() + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=ROOT / "data")
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--out", type=Path, default=None)
    a = p.parse_args(argv)
    ctx = context(a.data, a.root)
    out = a.out or a.root
    targets = {"README.md.j2": out / "README.md", "DATASET_CARD.md.j2": a.data / "README.md"}
    texts: dict[Path, str] = {}
    problems: list[str] = []
    for name, target in targets.items():
        source = a.root / "templates" / name
        if source.exists():
            problems += [f"{name}: banned word {w!r}" for w in template_words(source.read_text())]
            texts[target] = render(source, ctx)
            problems += [
                f"rendered {name}: {p}" for p in check_rendered(texts[target], ctx["store_text"])
            ]
    # Every file is checked before any is written: a banned word fails the run.
    if problems:
        raise SystemExit(f"README did not render cleanly: {problems}")
    for target, text in texts.items():
        target.write_text(text, encoding="utf-8")
        print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
