"""Build the public page (``site/``) from the committed data.

    python -m crossprice.site --data data --out site

Rules for the page:

* Chains by alias, products by kind, size and shade: no chain's or brand's own name
  (owner decision, 9 Dec 2026). The data files keep the names as published.
* Prices are what the chains' own price files say. A gap is a number, not a judgment.
* A price file says nothing about stock, so the page says nothing about it either.
* When the last run did not publish, the page dates the prices it shows (INC-008).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from crossprice import compare
from crossprice.chains import Chain, load_chains
from crossprice.compare import INDEX_LOOK_PCT, LOOK_PCT, Against, IndexView, Product
from crossprice.outputs import last_published, parse_iso, read_runs
from crossprice.products import GROUPS

ASSETS = Path(__file__).parent / "site_assets"
TABLE_FIRST = 20
LIST_SHOWN = 6
CHANGES_SHOWN = 30
LAW = {
    "name": "Official Gazette of Croatia 132/2026",
    "url": "https://narodne-novine.nn.hr/clanci/sluzbeni/2026_11_132_1584.html",
}


def day(stamp: str | datetime) -> str:
    at = parse_iso(stamp) if isinstance(stamp, str) else stamp
    return f"{at.day} {at:%b %Y}"


def today_changes(data: Path, run: dict[str, Any] | None) -> list[dict[str, str]]:
    """The change rows of the shown run (a second run of a day adds to the day's file)."""
    if not run:
        return []
    at = parse_iso(run["started_at"])
    path = data / "changes" / f"{at:%Y}" / f"{at:%Y-%m-%d}.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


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
    runs = read_runs(data)
    status_path = data / "status.json"
    status = json.loads(status_path.read_text()) if status_path.exists() else {}
    last = runs[-1] if runs else {}
    shown = last_published(runs)
    items = compare.read_comparison(data / "latest" / "comparison.csv", chains) if shown else []
    views: list[IndexView] = [
        v for v in (compare.index_view(items, c.id) for c in chains) if v is not None
    ]
    views.sort(key=lambda v: (-v.shared, v.chain))
    # The last run did not publish: the prices are the last good run's (INC-008).
    stale = bool(shown) and last is not shown
    changes = today_changes(data, shown)
    return {
        "public": public,
        "law": LAW,
        "status": status,
        "last": last,
        "shown": shown or {},
        "stale": stale,
        "when": f"on {day(shown['started_at'])}" if stale and shown else "today",
        "since": day(status["first_run"]) if status.get("first_run") else "",
        "first": sum(1 for r in runs if r["status"] in ("ok", "partial")) < 2,
        "comp": (shown or {}).get("comparison") or {},
        "chains": list(chains),
        "names": {c.id: c.alias for c in chains},
        "reports": {r["retailer_id"]: r for r in (shown or {}).get("retailers", [])},
        "rows": items[:TABLE_FIRST],
        "total": len(items),
        "groups": [g for g in GROUPS if any(p.group == g for p in items)],
        "kinds": sorted(Counter(p.kind for p in items)),
        "views": views,
        "changes": compare.biggest(changes, CHANGES_SHOWN),
        "change_count": len(changes),
        "held_why": compare.HELD_WHY,
        "look": LOOK_PCT,
        "index_look": INDEX_LOOK_PCT,
    }


def eur(cents: float | str) -> str:
    value = float(cents) if isinstance(cents, str) else cents / 100
    return f"€{value:,.2f}"


def pct(value: float | None) -> str:
    return "–" if value is None else f"{value:.1f}%"


def count(value: int | None) -> str:
    return f"{value or 0:,}"


def alike(rows: Sequence[Against], own_sales: bool = True) -> list[tuple[Against, int]]:
    return compare.alike([a for a in rows if own_sales or not a.on_sale], LIST_SHOWN)


def environment() -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(ASSETS)),
        autoescape=select_autoescape(default=True, default_for_string=True),
        trim_blocks=True,
        lstrip_blocks=True,
        undefined=StrictUndefined,
    )
    env.filters.update(eur=eur, pct=pct, n=count, day=day, alike=alike)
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
    page = apart(environment().get_template("page.html.j2").render(**ctx))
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
    (out / "robots.txt").write_text("User-agent: *\nAllow: /\n", encoding="utf-8")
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
