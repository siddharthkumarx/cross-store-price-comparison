"""Build the public page (``site/``) from the committed data.

    python -m crossprice.site --data data --out site

Rules for the page:

* Chains by alias, products by kind, size and shade: no chain's or brand's own name
  (owner decision, 9 Dec 2026). The data files keep the names as published.
* Prices are what the chains' own price files say. A gap is a number, not a judgment.
* A price file says nothing about stock, so the page says nothing about it either.
* The page is a still file: it names the day of its prices and never says "today"
  (INC-008, INC-012). What it may say of a day is in ``facts.py``.
* A long list is folded behind a checkbox and its label, and every row stays in the text
  (D-032). Only the search over all products needs the script.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from crossprice import compare
from crossprice.chains import Chain, load_chains
from crossprice.compare import INDEX_LOOK_PCT, LOOK_PCT, Against, IndexView, Product
from crossprice.facts import Facts, day, listing, number
from crossprice.outputs import parse_iso, read_runs
from crossprice.products import GROUPS

ASSETS = Path(__file__).parent / "site_assets"
# Lines that stand open before a fold; the rest is in the text behind it.
OPEN = {"kinds_open": 6, "chart_open": 6, "list_open": 3, "moves_open": 6, "switches_open": 4}
LIST_SHOWN = 6
LAW = {
    "name": "Official Gazette of Croatia 132/2026",
    "url": "https://narodne-novine.nn.hr/clanci/sluzbeni/2026_11_132_1584.html",
}


def changes_of_day(data: Path, run: dict[str, Any] | None) -> list[dict[str, str]]:
    """Every change row of the day of ``run``: a second run of a day adds to its file."""
    if not run:
        return []
    at = parse_iso(run["started_at"])
    path = data / "changes" / f"{at:%Y}" / f"{at:%Y-%m-%d}.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def changes_of(data: Path, run: dict[str, Any] | None) -> list[dict[str, str]]:
    """The change rows of the newest published run: the last ones of its day's file."""
    rows = changes_of_day(data, run)
    own = int((run or {}).get("changes_total") or 0)
    return rows[len(rows) - own :] if own else []


def rises(moves: Sequence[compare.Moves]) -> Counter[str]:
    """How many prices went up, by chain."""
    out: Counter[str] = Counter()
    for g in moves:
        out[g.chain] += len(g.rows) if g.up else 0
    return out


def payload(items: Sequence[Product], chains: Sequence[Chain]) -> dict[str, Any]:
    """Every compared product for the page's table, small: columns by position."""
    position = {c.id: i for i, c in enumerate(chains)}
    return {
        "chains": [c.alias for c in chains],
        "groups": list(GROUPS),
        "rows": [
            [
                p.title,
                GROUPS.index(p.group),
                p.kind,
                p.gap_pct,
                [[position[o.chain], o.cents, int(o.on_sale)] for o in p.offers],
            ]
            for p in items
        ],
    }


def context(data: Path, chains: Sequence[Chain], public: dict[str, Any]) -> dict[str, Any]:
    facts = Facts(read_runs(data), {c.id: c.alias for c in chains})
    shown = facts.shown
    items = compare.read_comparison(data / "latest" / "comparison.csv", chains) if shown else []
    views: list[IndexView] = [
        v for v in (compare.index_view(items, c.id) for c in chains) if v is not None
    ]
    views.sort(key=lambda v: (-v.shared, v.chain))
    changes = changes_of(data, shown)
    moves, switches = compare.moves(changes), compare.new_lowest(changes)
    return {
        "public": public,
        "law": LAW,
        "facts": facts,
        "shown": shown,
        "comp": shown.get("comparison") or {},
        "chains": list(chains),
        "names": facts.names,
        "rows": compare.widest(items),
        "total": len(items),
        "groups": [g for g in GROUPS if any(p.group == g for p in items)],
        "views": views,
        "moves": moves,
        "ups": sum(len(g.rows) for g in moves if g.up),
        "downs": sum(len(g.rows) for g in moves if not g.up),
        "ended_sales": facts.ended_sales(rises(moves)),
        "switches": switches,
        "switched": sum(len(g.rows) for g in switches),
        "held_why": compare.HELD_WHY,
        "look": LOOK_PCT,
        "index_look": INDEX_LOOK_PCT,
        "structured": structured(facts, len(items), public),
        **OPEN,
    }


def structured(facts: Facts, total: int, public: dict[str, Any]) -> dict[str, Any]:
    """The page as a schema.org Dataset, for search engines."""
    home, stores = public["dashboard"], f"{number(facts.chains)} store chains"
    body: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": "Cross-store price comparison",
        "description": (
            f"Shelf prices in euro of {f'{total:,} ' if total else ''}beauty, personal care and "
            f"household products at {stores} in Croatia, each sold by at least two of them, "
            "matched by barcode and compared once a day: every chain's price, the lowest, the "
            "highest and the gap."
        ),
        "url": home,
        "sameAs": f"https://github.com/{public['repo']}",
        "license": "https://creativecommons.org/licenses/by-nc/4.0/",
        "isAccessibleForFree": True,
        "keywords": ["price comparison", "price monitoring", "retail prices", "barcode", "GTIN"],
        "spatialCoverage": {"@type": "Country", "name": "Croatia"},
        "variableMeasured": ["Shelf price in euro", "Lowest price", "Price gap in percent"],
        "creator": {
            "@type": "Organization",
            "name": public["company"],
            "alternateName": "Steady Data",
            "url": public["company_site"],
        },
    }
    if facts.shown:
        body["dateModified"] = facts.shown["started_at"]
        body["temporalCoverage"] = facts.shown["started_at"][:10]
        body["distribution"] = [
            {"@type": "DataDownload", "encodingFormat": kind, "contentUrl": f"{home}data/{name}"}
            for name, kind in (("comparison.csv", "text/csv"), ("feed.json", "application/json"))
        ]
    return body


def eur(cents: float | str) -> str:
    value = float(cents) if isinstance(cents, str) else cents / 100
    return f"€{value:,.2f}"


def pct(value: float | None) -> str:
    return "–" if value is None else f"{value:.1f}%"


def count(value: int | None) -> str:
    return f"{value or 0:,}"


def alike(rows: Sequence[Against]) -> list[tuple[Against, int]]:
    return compare.alike(rows, LIST_SHOWN)


def environment(names: dict[str, str]) -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(ASSETS)),
        autoescape=select_autoescape(default=True, default_for_string=True),
        trim_blocks=True,
        lstrip_blocks=True,
        undefined=StrictUndefined,
    )
    env.filters.update(
        eur=eur,
        pct=pct,
        n=count,
        day=day,
        alike=alike,
        number=number,
        listing=listing,
        who=lambda ids: listing([names.get(c, c) for c in ids.split()]),
    )
    return env


# A label and its number, a chip and the next one, stand side by side by their style alone. Who
# reads the page without it (a search engine, a screen reader) needs a space: "€5.90 Hypermarket".
# A closing sign after the element keeps its place: "<b>10</b>%".
_SIDE_BY_SIDE = re.compile(r"(</(?:span|b|i|a|option|select)>)(?=<(?!/|br|img)|[^\s<.,;:!?)%])")


def apart(html: str) -> str:
    return _SIDE_BY_SIDE.sub(r"\1 ", html)


def build(
    data: Path, chains_path: Path, public_path: Path, out: Path, preview: Path | None = None
) -> Path:
    chains = load_chains(chains_path)
    public = yaml.safe_load(public_path.read_text(encoding="utf-8"))
    ctx = context(data, chains, public)
    page = apart(environment(ctx["names"]).get_template("page.html.j2").render(**ctx))
    if out.exists():
        shutil.rmtree(out)
    (out / "assets").mkdir(parents=True)
    (out / "index.html").write_text(page, encoding="utf-8")
    for name in ("style.css", "app.js"):
        shutil.copy(ASSETS / name, out / "assets" / name)
    shutil.copytree(ASSETS / "fonts", out / "assets" / "fonts")
    # The SteadyData icon set, copied from the steadydata.co repo (not edited here).
    for f in (ASSETS / "icons").iterdir():
        shutil.copy(f, out / "assets" / f.name)
    if preview and preview.exists():
        shutil.copy(preview, out / "assets" / "social-preview.png")
    (out / "data").mkdir()
    items = (
        compare.read_comparison(data / "latest" / "comparison.csv", chains) if ctx["total"] else []
    )
    (out / "data" / "products.json").write_text(
        json.dumps(payload(items, chains), separators=(",", ":"), ensure_ascii=False),
        encoding="utf-8",
    )
    for src in ("latest/comparison.csv", "public/feed.json"):
        if (data / src).exists():
            shutil.copy(data / src, out / "data" / Path(src).name)
    home, shown = public["dashboard"], ctx["shown"]
    (out / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {home}sitemap.xml\n", encoding="utf-8"
    )
    changed = f"<lastmod>{shown['started_at'][:10]}</lastmod>" if shown else ""
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"<url><loc>{home}</loc>{changed}</url></urlset>\n",
        encoding="utf-8",
    )
    (out / ".nojekyll").write_text("", encoding="utf-8")
    return out / "index.html"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("data"))
    p.add_argument("--chains", type=Path, default=Path("config/chains.yml"))
    p.add_argument("--public", type=Path, default=Path("config/public.yml"))
    p.add_argument("--preview", type=Path, default=Path("assets/social-preview.png"))
    p.add_argument("--out", type=Path, default=Path("site"))
    a = p.parse_args(argv)
    print(build(a.data, a.chains, a.public, a.out, a.preview))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
