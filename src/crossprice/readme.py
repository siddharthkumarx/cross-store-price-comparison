"""Render README.md and the dataset card (data/README.md) from the latest real run.

    python -m crossprice.readme [--data data]

Run by the daily workflow after every run, so every number, real row and "what moved
today" line matches the newest committed data. Templates live in ``templates/``;
rendered files never contain template syntax or HTML comments (tests/test_readme.py).

The owner's wording rule: no public text uses a word in ``BANNED`` ("free sample" is
the one allowed use of "sample"; prose says "such as"). ``check_rendered`` fails the
render on one, in every branch of the templates and in both rendered files, before
anything is written.

Owner decision (9 Dec 2026): the README shows chains by their alias (config/chains.yml)
and products by kind, size and shade, never a chain's or a brand's own name.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from crossprice import compare
from crossprice.chains import load_chains
from crossprice.compare import Product
from crossprice.outputs import last_published, read_runs
from crossprice.site import LAW, today_changes

ROOT = Path(__file__).resolve().parents[2]
BANNED = re.compile(
    r"\b(?:exampl\w*|sampl\w*|illustrative|synthetic|invented|dumm(?:y|ies)|"
    r"placeholders?|mock\s+data|demo\s+data|fakes?|lorem)\b",
    re.IGNORECASE,
)
ALLOWED = re.compile(r"\bfree\s+samples?\b", re.IGNORECASE)
ROWS_SHOWN = 6
EVENT_WORDS = {
    "price_down": ("price went down", "prices went down"),
    "price_up": ("price went up", "prices went up"),
    "new_lowest": ("product has a new cheapest chain", "products have a new cheapest chain"),
}
FIELDS = [
    ("gtin", "14 digits", "The barcode (GTIN-14) that the chains share"),
    ("group", "text", "Beauty, Personal care or Household"),
    ("kind", "text", "The kind of product, read from the chains' own names"),
    ("product", "text", "Kind, size, pieces and shade in plain English"),
    ("chains", "integer", "Chains that list the barcode today"),
    ("lowest_eur", "EUR", "Lowest price"),
    ("lowest_at", "text", "Chain id(s) at the lowest price"),
    ("highest_eur", "EUR", "Highest price"),
    ("gap_pct", "percent", "(highest - lowest) / lowest x 100"),
    ("<chain>_eur", "EUR or empty", "That chain's price (one column per chain)"),
    ("<chain>_on_sale", "yes / no / empty", "Whether the chain's file marks it as a sale"),
    ("<chain>_name", "text or empty", "The product name in that chain's file, as published"),
]


def incidents(path: Path, first: int) -> list[dict[str, str]]:
    """Heading, what happened and fix of docs/incidents.md, from INC-``first`` on."""
    if not path.exists():
        return []
    out: list[dict[str, str]] = []
    for block in re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.MULTILINE)[1:]:
        head = block.splitlines()[0].strip()
        number = re.match(r"INC-(\d+)", head)
        if number is None or int(number.group(1)) < first:
            continue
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


def change_summary(rows: Sequence[dict[str, str]]) -> str:
    counts = Counter(r["event"] for r in rows)
    parts = [
        f"{counts[key]:,} {one if counts[key] == 1 else many}"
        for key, (one, many) in EVENT_WORDS.items()
        if counts[key]
    ]
    return ", ".join(parts) if parts else "no chain changed a price of a compared product"


def rows_to_show(items: Sequence[Product], n: int = ROWS_SHOWN) -> list[Product]:
    """Real rows for the README: one of each kind, most chains first, widest gap first."""
    out: list[Product] = []
    kinds: set[str] = set()
    for p in sorted(items, key=lambda p: (-len(p.offers), -p.gap_pct, p.title, p.gtin14)):
        if p.kind not in kinds:
            kinds.add(p.kind)
            out.append(p)
    return out[:n]


def context(data: Path, root: Path = ROOT) -> dict[str, Any]:
    public = yaml.safe_load((root / "config" / "public.yml").read_text(encoding="utf-8"))
    chains = load_chains(root / "config" / "chains.yml")
    runs = read_runs(data)
    shown = last_published(runs)
    if shown is None:
        raise ValueError("no good run yet: nothing to render")
    items = compare.read_comparison(data / "latest" / "comparison.csv", chains)
    changes = today_changes(data, shown)
    repo_url = f"https://github.com/{public['repo']}"
    good = [r for r in runs if r["status"] in ("ok", "partial")]
    return {
        "pub": public,
        "law": LAW,
        "repo_url": repo_url,
        "blob": f"{repo_url}/blob/{public['branch']}",
        "badge": f"https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/{public['repo']}/{public['branch']}/data/badges",
        "run": shown,
        "status": json.loads((data / "status.json").read_text(encoding="utf-8")),
        "comp": shown["comparison"],
        "chains": chains,
        "names": {c.id: c.alias for c in chains},
        "reports": {r["retailer_id"]: r for r in shown["retailers"]},
        "day": shown["started_at"][:10],
        "first_day": good[0]["started_at"][:10],
        "first": len(good) < 2,
        "rows": rows_to_show(items),
        "changes": compare.biggest([c for c in changes if c["change_pct"]], 6),
        "change_count": len(changes),
        "change_summary": change_summary(changes),
        "checks": shown.get("checks", []),
        "held_why": compare.HELD_WHY,
        "incidents": incidents(root / "docs" / "incidents.md", first=11),
        "fields": FIELDS,
    }


def banned_words(text: str) -> list[str]:
    """Words of the owner's wording rule in ``text``, as written ("free sample" allowed)."""
    return BANNED.findall(ALLOWED.sub(" ", text))


def template_words(source: str) -> list[str]:
    """Banned words in a template's own text: every branch, Jinja code left out."""
    return banned_words(re.sub(r"\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\}", " ", source, flags=re.S))


def check_rendered(text: str) -> list[str]:
    """Problems of a rendered file: template leftovers and banned words."""
    problems = [f"contains {x!r}" for x in ("{{", "{%", "<!--") if x in text]
    own = re.sub(r"\]\([^)\s]*\)", "]()", text)  # link targets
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
    env.filters["eur"] = lambda v: f"€{float(v) if isinstance(v, str) else v / 100:,.2f}"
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
        problems += [f"{name}: banned word {w!r}" for w in template_words(source.read_text())]
        texts[target] = render(source, ctx)
        problems += [f"rendered {name}: {p}" for p in check_rendered(texts[target])]
    # Every file is checked before any is written: a banned word fails the run.
    if problems:
        raise SystemExit(f"README did not render cleanly: {problems}")
    for target, text in texts.items():
        target.write_text(text, encoding="utf-8")
        print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
