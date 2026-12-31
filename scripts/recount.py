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


def moment(stamp: str) -> str:
    return f"{long_day(stamp[:10])}, {stamp[11:16]} UTC"


def listing(names: list[str]) -> str:
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def some(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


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

        self.before = self.good[-2] if len(self.good) > 1 else None
        self.since = ""
        if self.before:
            was = self.before["started_at"]
            self.since = long_day(was[:10]) if was[:10] != self.day else moment(was)

    def files(self, run: dict | None) -> dict[str, dict]:
        """The chains that a run read, with what it says of their files."""
        got = (run or {}).get("retailers", [])
        return {r["retailer_id"]: r for r in got if r["status"] == "ok"}

    def sentences(self) -> list[str]:
        """What must be said of this day beside the prices: chains left out, old files, a late
        run, and of whom the price moves cannot be known. Told from the run log alone."""
        out, day, now = [], long_day(self.day), self.files(self.run)
        chains = sorted((r["retailer_id"] for r in self.run["retailers"]), key=self.place)
        for c in (c for c in chains if c not in now):
            why = next(r["reason"] for r in self.run["retailers"] if r["retailer_id"] == c)
            old = re.match(r"its newest file is (\d+ days old)", why)
            out.append(f"was {old[1]} on {day}." if old else f" on {day}.")
        stale = [
            f"{alias(c)}'s of {long_day(now[c]['file_date'][:10])}"
            for c in chains
            if c in now and now[c]["file_date"][:10] < self.day
        ]
        if stale:
            some_ = "No" if len(stale) == len(now) else "Not every"
            out.append(f"{some_} price file was of that day: {listing(stale)}.")
        first = min(r["started_at"] for r in self.good if r["started_at"][:10] == self.day)
        planned = f"{self.day}T07:43:00Z"
        if self.run["started_at"] == first and minutes(planned, first) > 120:
            out.append(
                f"The run of {day} came late: it was planned for {moment(planned)} "
                f"and started {moment(first)}."
            )
        if self.runs[-1] is not self.run:
            last = self.runs[-1]
            what = "stopped with an error"
            if last["status"] == "held":
                holds = "; ".join(h["message"] for h in last["guard"]["holds"])
                what = f"was held by our own checks ({holds})"
            out.append(f"The run of {moment(last['started_at'])} {what}, so nothing new was")
        return out

    def place(self, chain: str) -> int:
        """The order of the chains on the page: the order of the run log."""
        return [r["retailer_id"] for r in self.run["retailers"]].index(chain)

    def moves_said(self) -> tuple[list[str], list[str]]:
        """The chains whose price moves can be known, and what is said of the others."""
        if not self.before:
            return [], []
        now, then = self.files(self.run), self.files(self.before)
        known, out, same = [], [], []
        for c in sorted(now, key=self.place):
            if c not in then:
                out.append(f"{alias(c)} was not in the comparison of {self.since}, so its")
                continue
            made, was = now[c]["file_date"], then[c]["file_date"]
            seen = max(f[c]["file_date"] for r in self.good[:-1] if c in (f := self.files(r)))
            if made == was:
                same.append(alias(c))
            elif made < was:
                out.append(
                    f"{alias(c)}'s price file of {long_day(made[:10])} is older than the one"
                )
            elif was < seen:
                out.append(f"The comparison of {self.since} held an older price file of {alias(c)}")
            else:
                known.append(c)
        if same:
            out.append(f"{listing(same)} had published no new price file")
        ups = Counter(r["chain"] for r in self.moves if r["event"] == "price_up")
        for c in known:
            marks, now_marks = then[c]["on_sale"], now[c]["on_sale"]
            if ups[c] >= 10 and marks - now_marks >= ups[c]:
                out.append(
                    f"{alias(c)} marked {marks:,} products as a sale in its file of "
                    f"{long_day(then[c]['file_date'][:10])} and "
                    f"{f'{now_marks:,}' if now_marks else 'none'} in that of "
                    f"{long_day(now[c]['file_date'][:10])}:"
                )
        if not self.moves and not self.switches and known:
            between = f"between {self.since} and {long_day(self.day)}."
            who = "No chain changed a price"
            if len(known) < len(self.run["retailers"]):
                who = f"{listing([alias(c) for c in known])} changed no price"
            out.append(f"{who} of a compared product {between}")
        return known, out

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


def minutes(a: str, b: str) -> float:
    one, other = (datetime.fromisoformat(x.replace("Z", "+00:00")) for x in (a, b))
    return (other - one) / timedelta(minutes=1)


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

    def whole(self, where: str, text: str, said: list[tuple[str, int]]) -> None:
        """Every number of a text belongs to a sentence that is counted here. ``said`` holds
        each sentence with its counted numbers, and how often it must stand there. A number
        that is left over is one that nobody counts, or a wrong one."""
        text = " ".join(text.split())
        for phrase, times in sorted(said, key=lambda x: -len(x[0])):
            found = text.count(phrase)
            if found != times:
                self.add(where, f'says "{phrase}"', found, times, "how often")
            text = text.replace(phrase, " _ ")
        left = re.findall(r"\S*\d\S*", text)
        self.add(where, "numbers that nothing counts", " ".join(left) or "none", "none", "its text")


LAW = "Official Gazette of Croatia 132/2026"
LICENCES = [("PolyForm Noncommercial 1.0.0", 1), ("CC BY-NC 4.0", 1)]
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
    known, moves_said = raw.moves_said()
    sale = sum(
        lo < hi and all(s == "yes" for p, s in o.values() if p == lo)
        for o, lo, hi in zip(raw.offers, raw.low, raw.high, strict=True)
    )
    for label, value, source in (
        ("Products compared", n, CSV_),
        ("10% or more apart", ten, CSV_),
        ("Middle price gap", f"{statistics.median(round(g_, 1) for g_ in raw.gap):.1f}%", CSV_),
        ("Cheapest through a sale", f"{sale:,}", CSV_),
        ("Price moves", "–" if first else f"{len(raw.moves):,}" if known else "not known", MOVED),
        (
            "New cheapest chain",
            "–" if first else f"{len(raw.switches):,}" if known else "not known",
            MOVED,
        ),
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
            r"You ask over 5% more than the middle of the others for ([\d,]+) products?\.",
            t,
            f"{len(v['above']):,}",
            CSV_,
        )
        rep.find(
            where,
            "more than 5% cheaper, in the list",
            r"You ask over 5% less than the middle of the others for ([\d,]+) products?,",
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
        most = sorted(v["kinds"].items(), key=lambda kv: (-kv[1][1], kv[0]))[:14]
        rep.rows(
            where,
            "price index and products of each kind",
            published,
            [(k, f"{i:.1f}", c) for k, (i, c) in most],
            CSV_,
        )
        rep.add(where, "middle of the chart", chunk.count(">against 100<"), 1, "how often")
        lengths = {}
        for key, sign in (("above", "+"), ("below", "−")):
            # One line for the products of a kind that cost the same here and elsewhere, the
            # widest difference first: at most six lines, each with how many more are like it.
            like: dict[tuple[str, int, int], list[str]] = defaultdict(list)
            for kind, title, price, middle, _ in v[key]:
                like[kind, price, middle].append(title)
            widest_first = sorted(
                (-round(abs(a - b) / b * 100, 1), min(titles), a, b, len(titles) - 1)
                for (_, a, b), titles in like.items()
            )[:6]
            counted = [
                f"{title} {sign}{-off:.1f}% you {eur(a)}, middle of the others {eur(b)}"
                + (f" · {more} more like it" if more else "")
                for off, title, a, b, more in widest_first
            ]
            markup = re.findall(r'<ul class="list">(.*?)</ul>', chunk, re.S)[key == "below"]
            published = [words_of(x) for x in re.findall(r"<li[^>]*>(.*?)</li>", markup, re.S)]
            rep.rows(where, f"list of prices {key} the others", published, counted, CSV_)
            lengths[key] = len(counted)
        above, below = len(v["above"]), len(v["below"])
        lines = [some(x, "line", "lines") for x in (lengths["above"], lengths["below"]) if x]
        bare = re.sub(
            r'<ul class="list">.*?</ul>|<div class="drow.*?(?=</div>\s*<div class="foldbar"|</div>\s*</div>)',
            " ",
            chunk,
            flags=re.S,
        )
        rep.whole(
            where,
            words_of(bare),
            [
                (f"Price index {v['index']:.1f} 100 = middle price of the others", 1),
                (f"Products shared {v['shared']:,} sold here", 1),
                (f"You are the dearest {v['dearest']:,} products", 1),
                (f"Cheaper by more than 5% {below:,} products", 1),
                (f"The {len(most)} kinds with the most products", 1),
                (f"Show the other {len(most) - 6} kinds", int(len(most) > 6)),
                (
                    "You ask over 5% more than the middle of the others for "
                    f"{some(above, 'product', 'products')}.",
                    1,
                ),
                (
                    "You ask over 5% less than the middle of the others for "
                    f"{some(below, 'product', 'products')},",
                    1,
                ),
                *((f"The widest differences, {x}:", n_) for x, n_ in Counter(lines).items()),
            ],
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
    move_lines = re.split(r"\n        <li", move_part)[1:]
    for li in move_lines:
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
    switch_lines = re.split(r"\n        <li", switch_part)[1:]
    for li in switch_lines:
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
    said = f"{n} beauty, personal care and household products at {stores} in Croatia"
    for name in ('name="description"', 'property="og:description"'):
        rep.find(
            P,
            name,
            name + r' content="([^"]*)"',
            head,
            f"{said}, each sold by at least two of them. Shelf prices read on {day}.",
            CSV_,
        )
    dated = r'"(?:temporalCoverage|dateModified)": "[^"]*"|"@?[a-z]+": "https?:[^"]*"'
    by_nc = "https://creativecommons.org/licenses/by-nc/4.0/"
    rep.add("structured data", "licence", ld["license"], by_nc, "LICENSE-DATA.md")
    rep.whole(
        "structured data",
        re.sub(dated, " ", json.dumps(ld, ensure_ascii=False)),
        [(f"in euro of {n} beauty", 1)],
    )
    # And the whole text of the page, without the tables and lists that were read above.
    left = page[page.index("<body") :]
    for part_ in (
        r"<table.*?</table>",
        r'<div class="demo s\d">.*?(?=<section class="band alt" aria-labelledby="h-changes")',
        r'<ul class="moves">.*?\n      </ul>',
        r'<ul class="list folded">.*?</ul>',
    ):
        left = re.sub(part_, " ", left, flags=re.S)
    kinds, own = len(size), raw.since
    nothing = f"no new price file since {own}"
    last_day = last["started_at"][:10]
    ahead = last["started_at"][11:19] >= "07:43:00"
    following = datetime.fromisoformat(last_day) + timedelta(days=ahead)
    rep.whole(
        P,
        words_of(left),
        [
            (f"Prices read on {at}", 1),
            (f"shelf prices of {n} beauty", 1),
            (f"On {ten} the dearest chain asks at least 10% more", 1),
            (f"Last run {last['status']} {last['started_at'][:16].replace('T', ' ')} UTC", 1),
            (
                f"{len(raw.files(last))} of {len(last.get('retailers', []))} chains read",
                int("retailers" in last),
            ),
            (
                f"Prices from {run['started_at'][:16].replace('T', ' ')} UTC",
                int(last is not run),
            ),
            (f"These are still the prices of {day}.", int(last is not run)),
            (
                f"published on {len(days)} of {span} days since {long_day(days[0])}"
                if span > 1
                else f"first published on {long_day(days[0])}",
                1,
            ),
            (f"next run planned for {long_day(str(following.date()))}, 07:43 UTC", 1),
            (f"Products compared {n} same barcode at 2 or more chains", 1),
            (f"10% or more apart {ten} dearest", 1),
            (f"Middle price gap {statistics.median(round(g_, 1) for g_ in raw.gap):.1f}% the", 1),
            (f"Cheapest through a sale {sale:,} products", 1),
            (
                f"Price moves {len(raw.moves):,} {ups:,} up, {len(raw.moves) - ups:,} down since {own}",
                int(bool(known)),
            ),
            (
                f"New cheapest chain {len(raw.switches):,} "
                f"{'product' if len(raw.switches) == 1 else 'products'} since {own}",
                int(bool(known)),
            ),
            (nothing, 0 if first or known else 2),
            (f"Where was each product cheapest on {day}?", 1),
            (f"Show the other {kinds - 6} kinds of product", int(kinds > 6)),
            (f"List all {n} products, 20 at a time All {n} products with every price", 1),
            ("The price index is 100 when", 1),
            (f"Which prices moved since {own}?", int(not first)),
            (f"This comparison started on {day}.", int(first)),
            (
                f"{some(ups, 'price', 'prices')} went up and {len(raw.moves) - ups:,} went down "
                f"between {own} and {day}.",
                int(bool(raw.changes)),
            ),
            (f"Show the other {len(move_lines) - 6} lines", int(len(move_lines) > 6)),
            (f"Show the other {len(switch_lines) - 4} lines", int(len(switch_lines) > 4)),
            (f"The numbers are of {day}.", 1),
            (f"1 · Same barcode {comp['shared_barcodes']:,} ", 1),
            (f"2 · In our three groups {len(raw.rows) + len(raw.held):,} ", 1),
            (f"3 · Names read against each other {n} ", 1),
            (f"Set aside {len(raw.held):,} ", 1),
            (
                f"Why {some(len(raw.held), 'product was', 'products were')} set aside",
                int(bool(raw.held)),
            ),
            ("Since 17 November 2026 traders", 1),
            (LAW, 1),
            (f"The comparison of {day}: one row", 1),
            *LICENCES,
            *((x, 1) for x in [*raw.sentences(), *moves_said]),
        ],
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


def order_of(group: tuple[str, str, str]) -> tuple[str, str, bool]:
    """The order of the lines with as many rows: by kind, by chain, falls before rises."""
    kind, chain, way = group
    return kind, chain.lower().replace(" ", "-"), way == "up"


def bare_markdown(text: str) -> str:
    """The text of a Markdown file with its picture texts, without tags and addresses."""
    text = re.sub(r"\]\([^)\s]*\)", "]", text)
    text = re.sub(r'<[^>]*?alt="([^"]*)"[^>]*>', r" \1 ", text)
    return re.sub(r"<[^>]+>", " ", text)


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
    used = raw.files(run)

    def row(r: dict, o: dict, lo: int, g_: float) -> str:
        cells = []
        for c in raw.chains:
            if c in o:
                price = f"**{eur(o[c][0])}**" if o[c][0] == lo else eur(o[c][0])
                cells.append(price + (" (sale)" if o[c][1] == "yes" else ""))
            else:
                cells.append("" if c in used else "not used")
        return "|".join([r["product"], *cells, f"{g_:.1f}%"])

    lines = [
        "|".join(x.strip() for x in line.strip("|").split("|"))
        for line in table.splitlines()[2:]
        if line.startswith("|")
    ]
    # One row of each kind: the most chains first, then the widest gap, then by name.
    order = sorted(
        zip(raw.rows, raw.offers, raw.low, raw.gap, strict=True),
        key=lambda x: (-len(x[1]), -round(x[3], 1), x[0]["product"], x[0]["gtin"]),
    )
    kinds, want = set(), []
    for r, o, lo, g_ in order:
        if r["kind"] not in kinds:
            kinds.add(r["kind"])
            want.append((r, o, lo, g_))
    rep.rows(R, "real rows", lines, [row(*x) for x in want[:6]], CSV_)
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
    counted = []
    for (kind, chain, way), rows in sorted(
        groups.items(), key=lambda x: (-len(x[1]), *order_of(x[0]))
    ):
        pcts = sorted(float(r["change_pct"].lstrip("-")) for r in rows)
        what = f"{way} {pcts[0]}% to {pcts[-1]}%" if pcts[0] != pcts[-1] else f"{way} {pcts[0]}%"
        if len(rows) == 1:
            kind = rows[0]["product"]
            before, now = (eur(cents(rows[0][x])) for x in ("before", "now"))
            what = f"{before} to {now}, {what}"
        counted.append((kind, chain, f"{len(rows):,}", what))
    lines_ = re.findall(r"^\| ([^|]+) \| ([^|]+) \| ([\d,]+) \| ([^|]+) \|$", moved, re.M)
    if raw.moves:
        rep.rows(R, "price moves by kind", lines_, counted[:6], MOVED)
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
    moves_said = raw.moves_said()[1]
    day, long_, held_n = raw.day, long_day(raw.day), len(raw.held)
    before = raw.before["started_at"][:10] if raw.before else ""
    r, o, lo, g_ = want[0]
    stores = f"{WORDS[read]} store chains"
    # The text without its two tables of rows and its reasons, which were read above.
    left = readme.replace(table, " ").split("## What broke")[0]
    left += "## Want this" + readme.partition("## Want this")[2]
    left = left.replace(reasons[1], " ") if reasons else left
    left = re.sub(r"^\| [^|]+ \| [^|]+ \| [\d,]+ \| [^|]+ \|$", " ", left, flags=re.M)
    own = [*raw.sentences(), *moves_said]
    stale = int(raw.runs[-1] is not run)
    events = [
        f"{some(counts[e], *names_)}"
        for e, names_ in (
            ("price_down", ("price went down", "prices went down")),
            ("price_up", ("price went up", "prices went up")),
            (
                "new_lowest",
                ("product has a new cheapest chain", "products have a new cheapest chain"),
            ),
        )
        if counts[e]
    ]
    span = f"### What moved between {before} and {day}"
    if before == day:
        span = f"### What moved since {raw.since}"
    path = f"[`data/changes/{day[:4]}/{day}.csv`]"
    rep.whole(
        R,
        bare_markdown(left),
        [
            (
                f"{r['product']} costs {eur(lo)} at one chain and "
                f"{eur(max(p for p, _ in o.values()))} at another ({g_:.1f}% apart) on {day}. "
                f"{n} products compared across {stores} in that run.",
                1,
            ),
            (f"{n} products in the run of {day}; on {ten} of them", 1),
            ("asked at least 10% more than the cheapest", 1),
            (f"These are still the numbers of {long_}.", stale),
            (f"[Download the comparison of {day} (CSV)]", 1),
            (LAW, 2),
            (f"Real rows from the run of {day}", 1),
            (span, int(bool(before))),
            (f"The comparison started on {day}.", int(not before)),
            (", ".join(events) + "." if events else "no event", int(bool(events))),
            (f"{len(groups) - 6:,} more lines like these", int(len(groups) > 6)),
            (f"Every move of {day}, one per row: {path}", int(bool(raw.changes))),
            (
                f"{run['comparison']['shared_barcodes']:,} barcodes stood at two chains or more on {day}",
                1,
            ),
            (f"the product is set aside: {held_n:,} on {day}", 1),
            (f"The run of {day}: ", 1),
            (f"Chains read completely | {read}/{len(run['retailers'])} |", 1),
            *(
                (f"| {c['label']} | {c['value']:,} |", 1)
                for c in run["checks"]
                if isinstance(c["value"], int | float)
            ),
            ("([decision D-029])", 1),
            (
                f"How it works: 1 Read {read} price files with {barcodes} barcodes. 2 Match by "
                "barcode, then read the names against each other. 3 Compare "
                f"{n} products: lowest price and gap. 4 Publish",
                1,
            ),
            ("planned for 07:43 UTC; GitHub", 1),
            ("(Articles 3 and 5 of", 1),
            ("in force since 17 November 2026", 1),
            ("| 14 digits | The barcode (GTIN-14)", 1),
            ("/ lowest x 100 |", 1),
            ("Python 3.12", 1),
            ("Jinja2", 1),
            *(
                (f"{i}. **{head}", 1)
                for heads in (
                    ("Same barcode.", "Our three groups.", "The names are read"),
                    ("Read.", "Match.", "Compare.", "Publish."),
                )
                for i, head in enumerate(heads, 1)
            ),
            ("(Nov and Dec 2026)", 1),
            ("[`v1-us-beauty`]", 1),
            *LICENCES,
            *((x, 1) for x in own),
        ],
    )
    K = "dataset card"
    rep.whole(
        K,
        re.sub(
            r"^\| (?:Drugstore|Supermarket|Hypermarket) [A-Z] \| .*$",
            " ",
            bare_markdown(card),
            flags=re.M,
        ),
        [
            ("license: cc-by-nc-4.0", 1),
            ("- 1K<n<10K", 1),
            (f"Rendered from the run of {day}.", 1),
            (f"These are still the numbers of {long_}.", stale),
            (f"| `latest/comparison.csv` | {n} |", 1),
            (f"| `latest/held.csv` | {held} products |", 1),
            (f"| {len(raw.day_changes):,} on {day} |", 1),
            (f"| `runs.jsonl` | {len(raw.runs):,} |", 1),
            (LAW, 1),
            *LICENCES,
            *((x, 1) for x in raw.sentences()),
        ],
    )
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


def hero_said(raw: Raw, text: str, n: str, ten: str) -> list[tuple[str, int]]:
    """The sentences of the picture. Its one product is any product of the file that has
    just the prices of the picture; every number of it is then written from the file."""
    chains, day = len(raw.files(raw.run)), raw.day
    said = [
        (f"Same product, different price {chains} store chains, compared once a day", 1),
        (f"{n} products compared in that run, {ten} of them 10% or more apart.", 1),
        (f"{n} products compared {ten} of them 10% or more apart, {day}", 1),
    ]
    for r, o in zip(raw.rows, raw.offers, strict=True):
        prices = sorted(((p, alias(c)) for c, (p, _) in o.items()), key=lambda x: x[0])
        low, title = prices[0][0], r["product"]
        if f"{title} with one barcode at {len(o)} store chains on {day}: " not in text:
            continue
        # Chains with the same price can stand in either order.
        orders = [
            prices,
            sorted(prices),
            sorted(prices, key=lambda x: (x[0], [-ord(y) for y in x[1]])),
        ]
        for order in orders:
            listed = "; ".join(f"{c} {eur(p)}" for p, c in order)
            if f"{day}: {listed}." in text:
                short = title if len(title) <= 46 else title[:45].rstrip() + "…"
                drawn = " ".join(
                    f"{c} {eur(p)} {'lowest' if p == low else f'+{(p - low) / low * 100:.0f}%'}"
                    for p, c in order
                )
                opening = f"{title} with one barcode at {len(o)} store chains on {day}: {listed}."
                return [*said, (opening, 1), (f"Same barcode {short} {drawn}", 1)]
    return said


def check_pictures(rep: Report, raw: Raw, assets: Path) -> None:
    n, day = f"{len(raw.rows):,}", raw.day
    ten = f"{sum(g_ >= 10 for g_ in exact_gaps(raw)):,}"
    read = sum(r["status"] == "ok" for r in raw.run["retailers"])
    barcodes = f"{raw.run['offers_live']:,}"
    for name in ("hero.svg", "hero-still.svg"):
        t = picture_words(assets / name)
        rep.whole(name, t, hero_said(raw, t, n, ten))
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
        held = f"{len(raw.held):,}"
        rep.whole(
            name,
            t,
            [
                (f"1 Read: {read} price files, {barcodes} barcodes. 2 Match: by", 1),
                (f"{held} products set aside. 3 Compare: lowest price and gap for {n} products", 1),
                (f"4 Publish: CSV, page and change log. Run of {day}.", 1),
                (f"1 Read {read} price files a day {barcodes} barcodes 2 Match barcode,", 1),
                (f"{held} set aside 3 Compare lowest price and gap {n} products 4 Publish", 1),
            ],
        )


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
