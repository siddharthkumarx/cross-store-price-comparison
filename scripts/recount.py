"""Count every published number again, from the raw files, with none of the page's code.

    python scripts/recount.py --data data --page site/index.html --readme README.md \\
        --card data/README.md --assets assets [--all]

Standard library only, and nothing is imported from ``crossprice``: a fault in the code
cannot hide in its own check (D-032). The raw files are ``latest/comparison.csv``,
``latest/held.csv``, ``changes/`` and ``runs.jsonl``. The published files are the page, the
README, the dataset card, the pictures, ``status.json``, the feed and the badges. It prints
one line per number (published, counted, source) and exits with 1 when one differs.

What it cannot count: a number that only the chains' own price files hold (barcodes read,
barcodes that two chains share, products of other groups). Those files are not kept here;
such a number is compared with the run log and says so.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ALIAS = re.compile(r"^(drugstore|supermarket|hypermarket)-([a-z])$")
WORDS = ("no", "one", "two", "three", "four", "five", "six")
LOG = "run log only"


def alias(chain: str) -> str:
    return ALIAS.sub(lambda m: f"{m[1].capitalize()} {m[2].upper()}", chain)


def cents(text: str) -> int:
    return round(float(text.replace("€", "").replace(",", "")) * 100)


def eur(value: int) -> str:
    return f"€{value / 100:,.2f}"


def words_of(markup: str) -> str:
    markup = re.sub(r"<(script|style|svg)\b.*?</\1>", " ", markup, flags=re.S)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def picture_words(path: Path) -> str:
    drawn = re.sub(r"<style\b.*?</style>", " ", path.read_text(encoding="utf-8"), flags=re.S)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", drawn)).split())


def long_day(day: str) -> str:
    at = datetime.strptime(day, "%Y-%m-%d")
    return f"{at.day} {at:%b %Y}"


class Raw:
    """The committed files of one state of the repository, read again from the start."""

    def __init__(self, data: Path) -> None:
        lines = (data / "runs.jsonl").read_text(encoding="utf-8").splitlines()
        self.runs = [json.loads(line) for line in lines if line]
        self.good = [
            r
            for r in self.runs
            if r["status"] in ("ok", "partial") and r["comparison"]["products_matched"]
        ]
        self.run = self.good[-1]
        self.day = self.run["started_at"][:10]
        with (data / "latest" / "comparison.csv").open(encoding="utf-8", newline="") as fh:
            self.rows = list(csv.DictReader(fh))
        with (data / "latest" / "held.csv").open(encoding="utf-8", newline="") as fh:
            self.held = {r["gtin"]: r["reason"] for r in csv.DictReader(fh)}
        path = data / "changes" / self.day[:4] / f"{self.day}.csv"
        self.day_changes: list[dict[str, str]] = []
        if path.exists():
            with path.open(encoding="utf-8", newline="") as fh:
                self.day_changes = list(csv.DictReader(fh))
        own = self.run["changes_total"]
        self.changes = self.day_changes[len(self.day_changes) - own :] if own else []
        self.moves = [r for r in self.changes if r["event"] in ("price_up", "price_down")]
        self.switches = [r for r in self.changes if r["event"] == "new_lowest"]
        self.chains = [c[:-4] for c in self.rows[0] if c.endswith("_eur") and ALIAS.match(c[:-4])]
        self.offers = [
            {c: (cents(r[f"{c}_eur"]), r[f"{c}_on_sale"]) for c in self.chains if r[f"{c}_eur"]}
            for r in self.rows
        ]
        self.low = [min(p for p, _ in o.values()) for o in self.offers]
        self.high = [max(p for p, _ in o.values()) for o in self.offers]
        self.gap = [(h - lo) / lo * 100 for lo, h in zip(self.low, self.high, strict=True)]

    def view(self, chain: str) -> dict[str, object]:
        """One chain as "your store", counted from the prices."""
        mine: list[tuple[str, str, int, int, str]] = []
        dearest = 0
        for r, o in zip(self.rows, self.offers, strict=True):
            others = [p for c, (p, _) in o.items() if c != chain]
            if chain in o and others:
                middle = round(statistics.median(others))
                mine.append((r["kind"], r["product"], o[chain][0], middle, o[chain][1]))
                dearest += o[chain][0] > max(others)
        by_kind = defaultdict(list)
        for kind, _, price, middle, _ in mine:
            by_kind[kind].append(price / middle)
        return {
            "index": round(statistics.median(p / m for _, _, p, m, _ in mine) * 100, 1),
            "shared": len(mine),
            "dearest": dearest,
            "above": [x for x in mine if (x[2] - x[3]) * 100 > 5 * x[3]],
            "below": [x for x in mine if (x[3] - x[2]) * 100 > 5 * x[3] and x[4] != "yes"],
            "kinds": {
                k: (round(statistics.median(v) * 100, 1), len(v)) for k, v in by_kind.items()
            },
        }


class Report:
    def __init__(self) -> None:
        self.lines: list[tuple[str, str, str, str, str, bool]] = []

    def add(self, where: str, what: str, published: object, counted: object, source: str) -> None:
        same = str(published) == str(counted)
        self.lines.append((where, what, str(published), str(counted), source, same))

    def find(
        self, where: str, what: str, pattern: str, text: str, counted: object, source: str
    ) -> None:
        found = re.search(pattern, text, re.S)
        self.add(where, what, found.group(1) if found else "not found", counted, source)

    def rows(self, where: str, what: str, published: list, counted: list, source: str) -> None:
        """Whole lists: the number of rows, and how many of them differ."""
        a, b = Counter(map(str, published)), Counter(map(str, counted))
        off = sum(((a - b) + (b - a)).values())
        self.add(
            where,
            what,
            f"{len(published):,} rows, {off} differ",
            f"{len(counted):,} rows, 0 differ",
            source,
        )


CSV_ = "comparison.csv"
HELD = "held.csv"
MOVED = "changes/"


def kind_and_rest(product: str) -> tuple[str, str]:
    kind, _, rest = product.partition(", ")
    return kind, rest or "no size or shade given"


def told_products(text: str) -> list[str]:
    """ "shade 1; shade 2 (3 products)" -> four products."""
    out = []
    for part in text.split("; "):
        m = re.fullmatch(r"(.*?)(?: \(([\d,]+) products\))?", part.strip())
        out += [m[1]] * int((m[2] or "1").replace(",", ""))
    return out


def check_page(rep: Report, raw: Raw, page: str, site: Path) -> None:
    text, run, comp = words_of(page), raw.run, raw.run["comparison"]
    n, day = f"{len(raw.rows):,}", long_day(raw.day)
    at = f"{day}, {run['started_at'][11:16]} UTC"
    read = [r for r in run["retailers"] if r["status"] == "ok"]
    stores = f"{WORDS[len(read)]} store chains"
    ten = f"{sum(g_ >= 10 for g_ in exact_gaps(raw)):,}"
    head = page[: page.index("</head>")]
    P = "page"
    rep.find(P, "description: products", r'name="description" content="([\d,]+) ', head, n, CSV_)
    rep.find(
        P,
        "description: chains",
        r'name="description"[^>]*products at (\w+ store chains)',
        head,
        stores,
        "runs.jsonl",
    )
    rep.find(
        P, "description: day", r'name="description"[^>]*read on ([^".]+)\.', head, day, "runs.jsonl"
    )
    rep.find(
        P, "heading: chains", r"The same product at (\w+ store chains)", text, stores, "runs.jsonl"
    )
    rep.find(P, "prices read on", r"Prices read on (.*?UTC)", text, at, "runs.jsonl")
    rep.find(P, "lead: products", r"shelf prices of ([\d,]+) ", text, n, CSV_)
    rep.find(P, "lead: at least 10% apart", r"On ([\d,]+) the dearest", text, ten, CSV_)
    last = raw.runs[-1]
    rep.find(
        P,
        "last run",
        r"Last run (\w+ [\d: -]+UTC)",
        text,
        f"{last['status']} {last['started_at'][:16].replace('T', ' ')} UTC",
        "runs.jsonl",
    )
    if "retailers_ok" in last:
        rep.find(
            P,
            "chains read",
            r"(\d of \d) chains read",
            text,
            f"{sum(r['status'] == 'ok' for r in last['retailers'])} of {len(last['retailers'])}",
            "runs.jsonl",
        )
    days = sorted({r["started_at"][:10] for r in raw.good})
    span = (
        datetime.fromisoformat(last["started_at"][:10]) - datetime.fromisoformat(days[0])
    ).days + 1
    if span > 1:
        rep.find(
            P,
            "days published",
            r"published on (.*? days since \d+ \w+ \d+)",
            text,
            f"{len(days)} of {span} days since {long_day(days[0])}",
            "runs.jsonl",
        )

    tile = r"<div class=\"label\">{}</div><div class=\"value\">([^<]*)</div>"
    ups = sum(r["event"] == "price_up" for r in raw.moves)
    first = len(raw.good) < 2
    sale = sum(
        lo < hi and all(s == "yes" for p, s in o.values() if p == lo)
        for o, lo, hi in zip(raw.offers, raw.low, raw.high, strict=True)
    )
    for label, value, source in (
        ("Products compared", n, CSV_),
        ("10% or more apart", ten, CSV_),
        ("Middle price gap", f"{statistics.median(round(g_, 1) for g_ in raw.gap):.1f}%", CSV_),
        ("Cheapest through a sale", f"{sale:,}", CSV_),
        ("Price moves", "–" if first else f"{len(raw.moves):,}", MOVED),
        ("New cheapest chain", "–" if first else f"{len(raw.switches):,}", MOVED),
    ):
        rep.find(P, f"tile: {label}", tile.format(re.escape(label)), page, value, source)

    # One line per kind: the widest gap, its prices, sale marks and the size of the kind.
    table = page[page.index('id="cmp"') : page.index("</table>", page.index('id="cmp"'))]
    size, widest = Counter(r["kind"] for r in raw.rows), {}
    for r, o, lo, hi, g_ in zip(raw.rows, raw.offers, raw.low, raw.high, raw.gap, strict=True):
        kept = widest.get(r["kind"])
        if kept is None or (-g_, r["product"]) < (-kept[4], kept[0]["product"]):
            widest[r["kind"]] = (r, o, lo, hi, g_)
    shown, counted = [], []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", table.split("<tbody>")[1], re.S):
        t = words_of(tr)
        m = re.match(
            r"(.*?) (Beauty|Personal care|Household) · ([\d,]+) products? of this kind (€[\d.,]+) ([\d.]+)% (.*)",
            t,
        )
        chips = re.findall(r'<span class="chip( low)?">([^<]+?) <b>([^<]+)</b>( <i>sale</i>)?', tr)
        shown.append(
            (
                m[1],
                m[2],
                m[3],
                m[4],
                m[5],
                sorted((c, p, bool(s), bool(low)) for low, c, p, s in chips),
            )
        )
    for r, o, lo, _, g_ in widest.values():
        prices = sorted((alias(c), eur(p), s == "yes", p == lo) for c, (p, s) in o.items())
        counted.append(
            (r["product"], r["group"], f"{size[r['kind']]:,}", eur(lo), f"{g_:.1f}", prices)
        )
    rep.rows(
        P,
        "one line per kind: product, group, size, lowest, gap, every price and sale mark",
        shown,
        counted,
        CSV_,
    )

    # "Your price against the others", for each chain.
    for chunk in re.split(r'<div class="demo s\d">', page)[1:]:
        chunk = chunk.split('<section class="band alt" aria-labelledby="h-changes"')[0]
        name = re.search(r"<h3>If (.*?) were your store", chunk)[1]
        v = raw.view(next(c for c in raw.chains if alias(c) == name))
        t, where = words_of(chunk), f"page, {name} as your store"
        rep.find(where, "price index", tile.format("Price index"), chunk, f"{v['index']:.1f}", CSV_)
        rep.find(
            where,
            "products shared",
            tile.format("Products shared"),
            chunk,
            f"{v['shared']:,}",
            CSV_,
        )
        rep.find(
            where,
            "the dearest",
            tile.format("You are the dearest"),
            chunk,
            f"{v['dearest']:,}",
            CSV_,
        )
        rep.find(
            where,
            "more than 5% cheaper",
            tile.format("Cheaper by more than 5%"),
            chunk,
            f"{len(v['below']):,}",
            CSV_,
        )
        rep.find(
            where,
            "more than 5% dearer",
            r"([\d,]+) products cost more than 5% above",
            t,
            f"{len(v['above']):,}",
            CSV_,
        )
        rep.find(
            where,
            "more than 5% cheaper, in the list",
            r"([\d,]+) products cost more than 5% below",
            t,
            f"{len(v['below']):,}",
            CSV_,
        )
        chart = re.findall(
            r'class="dbrand">([^<]+)</span>.*?class="dval \w+">([^<]+)%</b>.*?class="dn">(\d+)</span>',
            chunk,
            re.S,
        )
        published = [
            (html.unescape(k), f"{float(d.replace('−', '-').replace('±', '')) + 100:.1f}", int(c))
            for k, d, c in chart
        ]
        most = sorted(v["kinds"].items(), key=lambda kv: (-kv[1][1], kv[0]))[: len(chart)]
        rep.rows(
            where,
            "price index and products of each kind",
            published,
            [(k, f"{i:.1f}", c) for k, (i, c) in most],
            CSV_,
        )
        for key, sign in (("above", "+"), ("below", "−")):
            pool = Counter(
                (p, eur(a), eur(b), f"{abs(a - b) / b * 100:.1f}") for _, p, a, b, _ in v[key]
            )
            lists = re.findall(r'<ul class="list">(.*?)</ul>', chunk, re.S)
            items = re.findall(
                r'class="prod">([^<]+)</span>.*?>([+−])([\d.,]+)%</span>.*?you (€[\d.,]+), middle of the others (€[\d.,]+)',
                lists[key == "below"],
                re.S,
            )
            ok = [(p, a, b, d) in pool and s == sign for p, s, d, a, b in items]
            top = max((float(x[3]) for x in pool), default=0)
            ok_first = not items or float(items[0][2]) == top
            rep.add(
                where,
                f"list of prices {key} the others",
                f"{len(items)} rows, {ok.count(False) + (not ok_first)} differ",
                f"{len(items)} rows, 0 differ",
                CSV_,
            )

    # Every price move and every new cheapest chain, out of the folded text.
    part = page[page.index('id="h-changes"') : page.index('id="h-match"')]
    if not first and raw.changes:
        rep.find(P, "prices up", r"([\d,]+) prices? went up", words_of(part), f"{ups:,}", MOVED)
        rep.find(
            P,
            "prices down",
            r"and ([\d,]+) went down",
            words_of(part),
            f"{len(raw.moves) - ups:,}",
            MOVED,
        )
    shown, heads = [], []
    lists = re.findall(
        r"<ul class=\"moves\">(.*?)</ul>\s*(?:<div class=\"foldbar\"|</div>)", part, re.S
    )
    move_part = lists[0] if raw.moves else ""
    switch_part = lists[-1] if raw.switches else ""
    for li in re.split(r"\n        <li", move_part)[1:]:
        label = words_of(li.split('<ul class="folded">')[0].partition(">")[2])
        many = re.match(
            r"(.+) at (.+?) ([\d,]+) products (up|down) (?:([\d.]+)% to )?([\d.]+)%$", label
        )
        one = re.match(r"(.+) at (.+?) (€[\d.,]+) to (€[\d.,]+) (up|down) ([\d.]+)%$", label)
        if many:
            kind, chain, count_, way, least, most = many.groups()
            own = []
            for step in re.findall(r"<li>(.*?)</li>", li, re.S):
                m = re.match(r"(€[\d.,]+) to (€[\d.,]+) (up|down) ([\d.]+)% (.*)", words_of(step))
                own += [(kind, x, chain, m[1], m[2], m[3], m[4]) for x in told_products(m[5])]
            shown += own
            pcts = [float(x[6]) for x in own]
            heads.append(
                (
                    int(count_.replace(",", "")) == len(own),
                    float(least or most) == min(pcts),
                    float(most) == max(pcts),
                    {x[5] for x in own} == {way},
                )
            )
        else:
            shown.append((*kind_and_rest(one[1]), one[2], one[3], one[4], one[5], one[6]))
    counted = [
        (
            *kind_and_rest(r["product"]),
            alias(r["chain"]),
            eur(cents(r["before"])),
            eur(cents(r["now"])),
            r["event"][6:],
            r["change_pct"].lstrip("-"),
        )
        for r in raw.moves
    ]
    rep.rows(P, "every price move: product, chain, before, now, percent", shown, counted, MOVED)
    rep.add(
        P,
        "lines of price moves whose count or range differs",
        sum(not all(h) for h in heads),
        0,
        MOVED,
    )
    shown = []
    for li in re.split(r"\n        <li", switch_part)[1:]:
        label = words_of(li.split('<ul class="folded">')[0].partition(">")[2])
        many = re.match(r"(.+) was cheapest, now (.+?) ([\d,]+) products$", label)
        one = re.match(r"(.+) was cheapest, now (.+?): (.+)$", label)
        if many:
            own = []
            for step in re.findall(r"<li>(.*?)</li>", li, re.S):
                kind = html.unescape(re.search(r"<b>([^<]+)</b>", step)[1])
                own += [
                    (kind, x, many[1], many[2])
                    for x in told_products(words_of(step)[len(kind) + 1 :])
                ]
            shown += own if len(own) == int(many[3].replace(",", "")) else [("count differs",)]
        else:
            shown.append((*kind_and_rest(one[3]), one[1], one[2]))

    def names(ids: str) -> str:
        got = [alias(c) for c in ids.split()]
        return got[0] if len(got) == 1 else ", ".join(got[:-1]) + " and " + got[-1]

    rep.rows(
        P,
        "every new cheapest chain: product, before, now",
        shown,
        [(*kind_and_rest(r["product"]), names(r["before"]), names(r["now"])) for r in raw.switches],
        MOVED,
    )

    # How the products were matched.
    n_of = r"{}</div><div class=\"n\">([\d,]+)</div>"
    in_groups = comp["shared_barcodes"] - comp["out_of_scope"] - comp["kind_unknown"]
    rep.find(
        P,
        "same barcode at two chains",
        n_of.format("Same barcode"),
        page,
        f"{comp['shared_barcodes']:,}",
        LOG,
    )
    rep.find(
        P,
        "in our three groups",
        n_of.format("In our three groups"),
        page,
        f"{len(raw.rows) + len(raw.held):,}",
        f"{CSV_} + {HELD}",
    )
    rep.add(
        P,
        "in our three groups, by the run log",
        f"{in_groups:,}",
        f"{len(raw.rows) + len(raw.held):,}",
        f"{CSV_} + {HELD}",
    )
    rep.find(P, "names read", n_of.format("Names read against each other"), page, n, CSV_)
    rep.find(P, "set aside", n_of.format("Set aside"), page, f"{len(raw.held):,}", HELD)
    if raw.held:
        why = page[
            page.index('for="why-aside"') : page.index("</ul>", page.index('for="why-aside"'))
        ]
        rep.rows(
            P,
            "set aside, by reason",
            sorted(int(x.replace(",", "")) for x in re.findall(r'class="diffn">([\d,]+)<', why)),
            sorted(Counter(raw.held.values()).values()),
            HELD,
        )

    # The chains.
    table = page[
        page.index('<table class="stack two"') : page.index(
            "</table>", page.index('<table class="stack two"')
        )
    ]
    shown = [words_of(tr) for tr in re.findall(r"<tr>(.*?)</tr>", table.split("<tbody>")[1], re.S)]
    counted = []
    for r in run["retailers"]:
        chain = r["retailer_id"]
        kind = chain.split("-")[0]
        if r["status"] == "ok":
            stamp = re.search(r"(\d{8})_(\d{4})\.", r["file"])  # the file's own name, not our date
            made = datetime.strptime(stamp[1] + stamp[2], "%Y%m%d%H%M")
            counted.append(
                f"{alias(chain)} {kind} {made.day} {made:%b %Y}, {made:%H:%M} {r['with_barcode']:,} {sum(chain in o for o in raw.offers):,}"
            )
        else:
            counted.append(f"{alias(chain)} {kind} not used none none")
    rep.rows(
        P,
        "chains: file, barcodes read, products compared",
        shown,
        counted,
        f"{CSV_}, file names; barcodes: {LOG}",
    )

    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)[1])
    rep.add(
        "structured data",
        "day and time",
        f"{ld['temporalCoverage']} {ld['dateModified']}",
        f"{raw.day} {run['started_at']}",
        "runs.jsonl",
    )
    rep.find("structured data", "products", r"in euro of ([\d,]+) ", ld["description"], n, CSV_)
    rep.find(
        "sitemap.xml",
        "last change",
        r"<lastmod>(.*?)</lastmod>",
        (site / "sitemap.xml").read_text(),
        raw.day,
        "runs.jsonl",
    )
    small = json.loads((site / "data" / "products.json").read_text(encoding="utf-8"))
    shown = [
        (
            r[0],
            small["groups"][r[1]],
            r[2],
            f"{r[3]:.1f}",
            sorted((small["chains"][c], p, bool(s)) for c, p, s in r[4]),
        )
        for r in small["rows"]
    ]
    counted = [
        (
            r["product"],
            r["group"],
            r["kind"],
            f"{g_:.1f}",
            sorted((alias(c), p, s == "yes") for c, (p, s) in o.items()),
        )
        for r, o, g_ in zip(raw.rows, raw.offers, raw.gap, strict=True)
    ]
    rep.rows("products.json", "every product with every price", shown, counted, CSV_)


def exact_gaps(raw: Raw) -> list[float]:
    """10 stands for "at least 10%", decided in cents."""
    return [10 if (hi - lo) * 10 >= lo else 0 for lo, hi in zip(raw.low, raw.high, strict=True)]


def check_readme(rep: Report, raw: Raw, readme: str, card: str) -> None:
    R, n, run = "README", f"{len(raw.rows):,}", raw.run
    ten = f"{sum(g_ >= 10 for g_ in exact_gaps(raw)):,}"
    held = f"{len(raw.held):,}"
    read = sum(r["status"] == "ok" for r in run["retailers"])
    barcodes = f"{sum(r['with_barcode'] for r in run['retailers'] if r['status'] == 'ok'):,}"
    rep.find(R, "picture text: products", r"\. ([\d,]+) products compared across", readme, n, CSV_)
    rep.find(
        R,
        "lead: products and day",
        r"far the prices are apart\. ([\d,]+ products in the run of [\d-]+)",
        readme,
        f"{n} products in the run of {raw.day}",
        CSV_,
    )
    rep.find(R, "lead: at least 10% apart", r"on ([\d,]+) of them the dearest", readme, ten, CSV_)
    table = readme[readme.index("| product | ") : readme.index("Bold is the lowest price")]
    pool = Counter()
    used = {r["retailer_id"] for r in run["retailers"] if r["status"] == "ok"}
    for r, o, lo, g_ in zip(raw.rows, raw.offers, raw.low, raw.gap, strict=True):
        cells = []
        for c in raw.chains:
            if c in o:
                price = f"**{eur(o[c][0])}**" if o[c][0] == lo else eur(o[c][0])
                cells.append(price + (" (sale)" if o[c][1] == "yes" else ""))
            else:
                cells.append("" if c in used else "not used")
        pool["|".join([r["product"], *cells, f"{g_:.1f}%"])] += 1
    lines = [
        "|".join(x.strip() for x in line.strip("|").split("|"))
        for line in table.splitlines()[2:]
        if line.startswith("|")
    ]
    rep.add(
        R,
        "real rows",
        f"{len(lines)} rows, {sum(x not in pool for x in lines)} differ",
        f"{len(lines)} rows, 0 differ",
        CSV_,
    )
    moved = readme[readme.index("### What moved") : readme.index("## How do you know")]
    counts = Counter(r["event"] for r in raw.changes)
    if len(raw.good) > 1:
        for event, pattern in (
            ("price_down", r"([\d,]+) prices? went down"),
            ("price_up", r"([\d,]+) prices? went up"),
            ("new_lowest", r"([\d,]+) products? ha(?:s|ve) a new cheapest"),
        ):
            if counts[event]:
                rep.find(R, event.replace("_", " "), pattern, moved, f"{counts[event]:,}", MOVED)
    groups = defaultdict(list)
    for r in raw.moves:
        groups[kind_and_rest(r["product"])[0], alias(r["chain"]), r["event"][6:]].append(r)
    good, bad = 0, 0
    for name, chain, count_, what in re.findall(
        r"^\| ([^|]+) \| ([^|]+) \| ([\d,]+) \| ([^|]+) \|$", moved, re.M
    ):
        way = "up" if re.search(r"\bup\b", what) else "down"
        rows = groups[kind_and_rest(name)[0], chain, way]
        pcts = sorted(float(r["change_pct"].lstrip("-")) for r in rows)
        want = f"{way} {pcts[0]}% to {pcts[-1]}%" if pcts[0] != pcts[-1] else f"{way} {pcts[0]}%"
        if len(rows) == 1:
            want = (
                f"{eur(cents(rows[0]['before']))} to {eur(cents(rows[0]['now']))}, {way} {pcts[0]}%"
            )
        good, bad = good + 1, bad + (want != what or len(rows) != int(count_.replace(",", "")))
    if raw.moves:
        rep.add(
            R,
            "price moves by kind",
            f"{good} rows, {bad} differ",
            f"{min(6, len(groups))} rows, 0 differ",
            MOVED,
        )
        rep.find(
            R,
            "more lines on the page",
            r"([\d,]+) more lines",
            moved,
            f"{len(groups) - 6:,}" if len(groups) > 6 else "not found",
            MOVED,
        )
    rep.find(
        R,
        "same barcode at two chains",
        r"\*\*Same barcode\.\*\* ([\d,]+)",
        readme,
        f"{run['comparison']['shared_barcodes']:,}",
        LOG,
    )
    rep.find(R, "set aside", r"the product is set aside: ([\d,]+) on", readme, held, HELD)
    reasons = re.search(r"the product is set aside: [\d,]+ on [\d-]+ \((.*?)\)\. They", readme)
    rep.rows(
        R,
        "set aside, by reason",
        sorted(
            int(x.replace(",", ""))
            for x in re.findall(r"(?:^|; )([\d,]+): ", reasons[1] if reasons else "")
        ),
        sorted(Counter(raw.held.values()).values()),
        HELD,
    )
    for c in run["checks"]:
        value = f"{c['value']:,}" if isinstance(c["value"], int) else c["value"]
        if c["id"] == "set_aside":
            value, source = held, HELD
        elif c["id"] == "barcodes":
            value, source = barcodes, LOG
        elif c["id"] == "retailers_read":
            value, source = f"{read}/{len(run['retailers'])}", "runs.jsonl"
        elif c["id"] == "file_age":
            source = "file names and start of the run"
            stamps = [
                datetime.fromisoformat(r["file_date"])
                for r in run["retailers"]
                if r["status"] == "ok"
            ]
            value = round(
                (datetime.fromisoformat(run["started_at"].replace("Z", "+00:00")) - min(stamps))
                / timedelta(hours=1),
                1,
            )
        else:
            source = LOG
        rep.find(
            R,
            f"check: {c['label']}",
            re.escape(f"| {c['label']} | ") + r"(.*?) \|",
            readme,
            value,
            source,
        )
    rep.find(
        R,
        "picture text: files and barcodes",
        r"1 Read (\d+ price files with [\d,]+) barcodes",
        readme,
        f"{read} price files with {barcodes}",
        LOG,
    )
    rep.find(R, "picture text: products compared", r"3 Compare ([\d,]+) products", readme, n, CSV_)
    K = "dataset card"
    rep.find(K, "rows of comparison.csv", r"comparison\.csv` \| ([\d,]+) ", card, n, CSV_)
    rep.find(K, "rows of held.csv", r"held\.csv` \| ([\d,]+) products", card, held, HELD)
    rep.find(
        K,
        "rows of the day's changes",
        r"YYYY-MM-DD\.csv` \| ([\d,]+) on",
        card,
        f"{len(raw.day_changes):,}",
        MOVED,
    )
    rep.find(K, "runs", r"runs\.jsonl` \| ([\d,]+) ", card, f"{len(raw.runs):,}", "runs.jsonl")
    shown = re.findall(
        r"^\| ((?:Drugstore|Supermarket|Hypermarket) [A-Z] \| [^|]+ \| [^|]+) \|$", card, re.M
    )
    rep.rows(
        K,
        "chains: file day and barcodes read",
        shown,
        [
            f"{alias(r['retailer_id'])} | "
            + (
                f"{r['file_date'][:10]} | {r['with_barcode']:,}"
                if r["status"] == "ok"
                else "not used | none"
            )
            for r in run["retailers"]
        ],
        LOG,
    )


def check_pictures(rep: Report, raw: Raw, assets: Path) -> None:
    n, day = f"{len(raw.rows):,}", raw.day
    ten = f"{sum(g_ >= 10 for g_ in exact_gaps(raw)):,}"
    read = sum(r["status"] == "ok" for r in raw.run["retailers"])
    barcodes = f"{raw.run['offers_live']:,}"
    for name in ("hero.svg", "hero-still.svg"):
        t = picture_words(assets / name)
        rep.find(name, "chains", r"(\d+) store chains, compared", t, read, "runs.jsonl")
        rep.find(name, "products", r"([\d,]+) products compared \d", t, n, CSV_)
        rep.find(
            name,
            "at least 10% apart, day",
            r"([\d,]+) of them 10% or more apart, (?:[\d-]+)$",
            t,
            ten,
            CSV_,
        )
        rep.find(name, "day", r"or more apart, ([\d-]+)$", t, day, "runs.jsonl")
        title = re.search(
            r"different price (.+?) with one barcode at \d store chains on [\d-]+: (.*?)\. [\d,]+ products",
            t,
        )
        pool = {
            (r["product"], "; ".join(sorted(f"{alias(c)} {eur(p)}" for c, (p, _) in o.items())))
            for r, o in zip(raw.rows, raw.offers, strict=True)
        }
        rep.add(
            name,
            "the product and its prices",
            (title[1], "; ".join(sorted(title[2].split("; ")))) in pool,
            True,
            CSV_,
        )
    for name in ("pipeline.svg", "pipeline-still.svg"):
        t = picture_words(assets / name)
        rep.find(
            name,
            "files and barcodes",
            r"1 Read: (\d+ price files, [\d,]+) barcodes",
            t,
            f"{read} price files, {barcodes}",
            LOG,
        )
        rep.find(name, "set aside", r"([\d,]+) products set aside", t, f"{len(raw.held):,}", HELD)
        rep.find(name, "products", r"gap for ([\d,]+) products", t, n, CSV_)


def check_status(rep: Report, raw: Raw, data: Path) -> None:
    status = json.loads((data / "status.json").read_text(encoding="utf-8"))
    feed = json.loads((data / "public" / "feed.json").read_text(encoding="utf-8"))
    S, F, runs, last = "status.json", "feed.json", raw.runs, raw.runs[-1]
    n, held = len(raw.rows), len(raw.held)
    ok = [r for r in runs if r["status"] in ("ok", "partial")]
    made = datetime.fromisoformat(status["generated_at"].replace("Z", "+00:00"))
    begun = datetime.fromisoformat(ok[0]["started_at"].replace("Z", "+00:00"))
    days = (made.date() - begun.date()).days + 1
    # The daily slot is 07:43 UTC; on time is within two hours, late is later that day.
    slots, day = Counter(), begun.replace(hour=7, minute=43, second=0)
    while day <= made:
        same = [
            r
            for r in runs
            if day
            <= datetime.fromisoformat(r["started_at"].replace("Z", "+00:00"))
            < day.replace(hour=0, minute=0) + timedelta(days=1)
        ]
        done = [r for r in same if r["status"] in ("ok", "partial")]
        if done:
            started = datetime.fromisoformat(done[0]["started_at"].replace("Z", "+00:00"))
            slots["on_time" if started - day <= timedelta(hours=2) else "late"] += 1
        elif any(r["status"] == "held" for r in same):
            slots["held"] += 1
        elif made >= day.replace(hour=0, minute=0) + timedelta(days=1):
            slots["missed"] += 1
        day += timedelta(days=1)
    for key, value, source in (
        ("first_run", ok[0]["started_at"], "runs.jsonl"),
        ("days_running", days, "runs.jsonl"),
        ("runs_total", len(runs), "runs.jsonl"),
        ("runs_good", len(ok), "runs.jsonl"),
        ("runs_held", sum(r["status"] == "held" for r in runs), "runs.jsonl"),
        ("missed_runs", slots["missed"], "runs.jsonl"),
        ("products_matched", n, CSV_),
        ("held_total", held, HELD),
    ):
        rep.add(S, key, status[key], value, source)
    for key in ("on_time", "late", "held", "missed"):
        rep.add(S, f"schedule: {key}", status["schedule"][key], slots[key], "runs.jsonl")
    rep.add(
        S,
        "last run",
        f"{status['last_run']['started_at']} {status['last_run']['status']}",
        f"{last['started_at']} {last['status']}",
        "runs.jsonl",
    )
    offers = sum(r["with_barcode"] for r in raw.run["retailers"] if r["status"] == "ok")
    for key, value, source in (
        ("runs", len(runs), "runs.jsonl"),
        ("runs_good", len(ok), "runs.jsonl"),
        ("days_running", days, "runs.jsonl"),
        ("missed_runs", slots["missed"], "runs.jsonl"),
        ("runs_delivered", slots["on_time"] + slots["late"], "runs.jsonl"),
        ("retailers", len(raw.run["retailers"]), "runs.jsonl"),
        ("offers", offers, LOG),
    ):
        rep.add(F, f"totals: {key}", feed["totals"][key], value, source)
    gaps = [round(g_, 1) for g_ in raw.gap]
    for key, value, source in (
        ("products_matched", n, CSV_),
        ("retailers", len({c for o in raw.offers for c in o}), CSV_),
        ("avg_spread_pct", round(statistics.fmean(gaps), 1), CSV_),
        ("median_spread_pct", round(statistics.median(gaps), 1), CSV_),
        ("held_total", held, HELD),
    ):
        rep.add(F, f"comparison: {key}", feed["comparison"][key], value, source)
    rep.rows(
        F,
        "daily",
        [list(d.values()) for d in feed["daily"]],
        [
            [
                r["started_at"][:10],
                r["status"],
                r.get("offers_live", 0),
                (r.get("comparison") or {}).get("products_matched", 0),
                r.get("changes_total", 0),
            ]
            for r in runs[-30:]
        ],
        "runs.jsonl",
    )
    for name, value, source in (
        ("days-running", days, "runs.jsonl"),
        ("runs", len(runs), "runs.jsonl"),
        ("missed-runs", slots["missed"], "runs.jsonl"),
        ("matched-products", f"{n:,}", CSV_),
        (
            "last-run",
            f"{last['started_at'][:16].replace('T', ' ')} UTC {last['status']}",
            "runs.jsonl",
        ),
    ):
        badge = json.loads((data / "badges" / f"{name}.json").read_text(encoding="utf-8"))
        rep.add("badges", name, badge["message"], value, source)


def check_log(rep: Report, raw: Raw) -> None:
    """The counts of the run log that every other file repeats."""
    L, c = "runs.jsonl", raw.run["comparison"]
    same = sum(lo == hi for lo, hi in zip(raw.low, raw.high, strict=True))
    sale = sum(
        lo < hi and all(s == "yes" for p, s in o.values() if p == lo)
        for o, lo, hi in zip(raw.offers, raw.low, raw.high, strict=True)
    )
    rep.add(L, "same_price", c["same_price"], same, CSV_)
    rep.add(L, "lowest_is_a_sale", c["lowest_is_a_sale"], sale, CSV_)
    rep.add(
        L, "gap_worth_a_look", c["gap_worth_a_look"], sum(g_ >= 10 for g_ in exact_gaps(raw)), CSV_
    )
    rep.add(
        L,
        "by_group",
        dict(sorted(c["by_group"].items())),
        dict(sorted(Counter(r["group"] for r in raw.rows).items())),
        CSV_,
    )
    rep.add(
        L,
        "by_chains",
        dict(sorted(c["by_chains"].items())),
        dict(sorted(Counter(str(len(o)) for o in raw.offers).items())),
        CSV_,
    )
    rep.add(
        L,
        "by_chain",
        dict(sorted(c["by_chain"].items())),
        {x: sum(x in o for o in raw.offers) for x in sorted(raw.chains)},
        CSV_,
    )
    rep.add(
        L,
        "changes_total of the day",
        sum(r.get("changes_total", 0) for r in raw.runs if r["started_at"][:10] == raw.day),
        len(raw.day_changes),
        MOVED,
    )
    wrong = 0
    for r, o, lo, hi, g_ in zip(raw.rows, raw.offers, raw.low, raw.high, raw.gap, strict=True):
        at = sorted(x for x, (p, _) in o.items() if p == lo)
        want = (str(len(o)), eur(lo), eur(hi), f"{g_:.1f}", at)
        wrong += want != (
            r["chains"],
            eur(cents(r["lowest_eur"])),
            eur(cents(r["highest_eur"])),
            r["gap_pct"],
            sorted(r["lowest_at"].split()),
        )
    rep.add(
        CSV_,
        "rows whose lowest, highest, gap or cheapest chain differs",
        wrong,
        0,
        "its own prices",
    )


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--data", type=Path, default=Path("data"))
    p.add_argument("--page", type=Path, default=Path("site/index.html"))
    p.add_argument("--readme", type=Path, default=Path("README.md"))
    p.add_argument("--card", type=Path, default=Path("data/README.md"))
    p.add_argument("--assets", type=Path, default=Path("assets"))
    p.add_argument(
        "--all", action="store_true", help="print every number, not only the ones that differ"
    )
    a = p.parse_args()
    raw, rep = Raw(a.data), Report()
    check_page(rep, raw, a.page.read_text(encoding="utf-8"), a.page.parent)
    check_readme(rep, raw, a.readme.read_text(encoding="utf-8"), a.card.read_text(encoding="utf-8"))
    check_pictures(rep, raw, a.assets)
    check_status(rep, raw, a.data)
    check_log(rep, raw)
    off = [x for x in rep.lines if not x[5]]
    print("| where | number | published | counted | source | agrees |\n|---|---|---|---|---|---|")
    for where, what, published, counted, source, same in rep.lines if a.all else off:
        print(
            f"| {where} | {what} | {published} | {counted} | {source} | {'yes' if same else 'NO'} |"
        )
    log_only = sum(LOG in x[4] for x in rep.lines)
    print(
        f"\nRun of {raw.run['started_at']}: {len(rep.lines)} numbers and lists, {len(off)} differ; {log_only} could only be held against the run log."
    )
    return 1 if off else 0


if __name__ == "__main__":
    raise SystemExit(main())
