"""Price lists that shops publish for software to read.

Croatia's rules on publishing price lists (Official Gazette 132/2026, in force since
17 November 2026) oblige every trader with a website to publish its current prices as a
``.csv`` or ``.xml`` file, name, brand, price and barcode included, and to let automated
programs collect them (Article 5). Reading such a file needs one page and one download a
chain a day.

This module finds the newest file of one branch on a chain's price list page and turns it
into rows.
"""

from __future__ import annotations

import csv
import html
import io
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import unquote, urljoin
from zoneinfo import ZoneInfo

from crossprice.gtin import normalize_gtin

# The file names carry the shop's local time.
ZAGREB = ZoneInfo("Europe/Zagreb")
# A link in a page, or a file named in the JSON that a page loads its list from. The
# lengths are bounded: a page can hold one quoted block that contains every link.
_FILE = re.compile(r"""["']([^"'<>]{1,400}?\.csv(?:\?[^"'<>]{0,4000})?)["']""", re.I)
_STAMP = re.compile(r"(20\d{6})[_-](\d{4})")
_SPACES = re.compile(r"\s+")
_NO_SALE = frozenset({"", "ne", "n", "0", "0,00", "0.00", "false", "-"})

# Column names differ from shop to shop; the law fixes the order and the content. The
# first rule that matches a header wins, so the more exact words come first.
_COLUMNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("unit_price", re.compile(r"cijena.*(jedinicu|jed\.? ?mj)|jedinicna")),
    ("base_price", re.compile(r"sidren|bazna|referent")),
    ("low_30", re.compile(r"najniz")),
    ("sale_price", re.compile(r"(mpc|cijena).*(poseb|akcij|sniz)")),
    ("sale_name", re.compile(r"naziv poseb|poseb\w* oblik|akcij")),
    ("price", re.compile(r"maloprod\w*\.? ?cijena|^mpc|^cijena$|prodajna cijena")),
    ("ean", re.compile(r"\bean\b")),
    ("barcode", re.compile(r"bar ?kod|bar-kod")),
    ("name", re.compile(r"naziv")),
    ("code", re.compile(r"sifra")),
    ("brand", re.compile(r"mark|brand|robna")),
    ("quantity", re.compile(r"neto|kolicina")),
    ("unit", re.compile(r"jedinica mjere|^jm$")),
    ("category", re.compile(r"kategorij")),
)


@dataclass(frozen=True)
class PriceListRow:
    name: str
    brand: str
    price_cents: int
    gtin14: str | None
    on_sale: bool
    # The shop's own category, where its file has one (the law does not ask for it).
    category: str = ""


@dataclass
class ParseStats:
    lines: int = 0
    rows: int = 0
    no_name: int = 0
    no_price: int = 0
    with_barcode: int = 0
    barcode_twice: int = 0


def plain(text: str) -> str:
    """Lower case, without accents, one space between words."""
    folded = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D"))
    ascii_only = "".join(c for c in folded if not unicodedata.combining(c))
    return _SPACES.sub(" ", ascii_only.replace("_", " ")).strip().lower()


def decode(body: bytes) -> str:
    """The file's text. The law asks for UTF-8; two chains' exports are older code pages.

    ISO 8859-2 and Windows-1250 share most Croatian letters but not Š and Ž: Windows
    puts those at 0x80 to 0x9F, where ISO has only control codes. A file without such a
    byte is ISO 8859-2 (read as Windows-1250 its "DRAŽEJA" came out as "DRA®EJA").
    """
    try:
        return body.decode("utf-8-sig")
    except UnicodeDecodeError:
        windows = re.search(rb"[\x80-\x9f]", body) is not None
        return body.decode("cp1250" if windows else "iso8859_2", errors="replace")


def columns(header: Iterable[str]) -> dict[str, int]:
    """Field name -> column number, the first matching column for each field."""
    out: dict[str, int] = {}
    for i, raw in enumerate(header):
        name = plain(raw.strip('" '))
        for field, rule in _COLUMNS:
            if rule.search(name):
                out.setdefault(field, i)
                break
    return out


def price_cents(raw: str) -> int | None:
    """Cents of "1.234,50", "1234.50", "1,85" or "0.8"; ``None`` when it is no price."""
    text = raw.replace("\u00a0", "").replace("€", "").replace("EUR", "").strip()
    if not re.fullmatch(r"\d[\d.,]*", text):
        return None
    if "," in text and "." in text:
        thousands = "." if text.rfind(",") > text.rfind(".") else ","
        text = text.replace(thousands, "")
    whole, _, part = text.replace(",", ".").partition(".")
    if not whole.isdigit() or (part and not part.isdigit()) or len(part) > 4:
        return None
    cents = round(int(whole) * 100 + int((part or "0").ljust(4, "0")[:4]) / 100)
    return cents if cents > 0 else None


def parse(body: bytes) -> tuple[list[PriceListRow], ParseStats, dict[str, int]]:
    """Every row with a name and a price. The price is what a buyer pays today: the
    price during a sale where the shop writes both."""
    text = decode(body)
    first = text.split("\n", 1)[0]
    delimiter = max(";\t,|", key=first.count)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    cols = columns(next(reader, []))
    stats = ParseStats()
    rows: list[PriceListRow] = []
    seen: set[str] = set()

    def cell(line: list[str], field: str) -> str:
        i = cols.get(field)
        return line[i].strip() if i is not None and i < len(line) else ""

    for line in reader:
        if not any(c.strip() for c in line):
            continue
        stats.lines += 1
        name = _SPACES.sub(" ", cell(line, "name"))
        if not name:
            stats.no_name += 1
            continue
        sale = price_cents(cell(line, "sale_price"))
        price = sale or price_cents(cell(line, "price"))
        if price is None:
            stats.no_price += 1
            continue
        gtin = normalize_gtin(cell(line, "barcode")) or normalize_gtin(cell(line, "ean"))
        if gtin:
            stats.with_barcode += 1
            if gtin in seen:
                stats.barcode_twice += 1
            seen.add(gtin)
        said = {plain(cell(line, "sale_name")), plain(cell(line, "sale_price"))}
        rows.append(
            PriceListRow(
                name=name,
                brand=_SPACES.sub(" ", cell(line, "brand")),
                price_cents=price,
                gtin14=gtin,
                on_sale=bool(said - _NO_SALE),
                category=cell(line, "category"),
            )
        )
    stats.rows = len(rows)
    return rows, stats, cols


@dataclass(frozen=True)
class PriceFile:
    """One file on a price list page: its name, when the shop dated it, its address."""

    name: str
    stamp: datetime
    url: str


def files_on_page(page: str, base_url: str) -> list[PriceFile]:
    """Every dated price file that a page links to, newest first."""
    found: dict[str, PriceFile] = {}
    # A list in JSON can give a file's name and its address: the address is the one with
    # a path, so those come first and a bare name counts only where there is no other.
    for raw in sorted(_FILE.findall(page), key=lambda r: "/" not in r.split("?", 1)[0]):
        url = urljoin(base_url, html.unescape(raw).replace("\\/", "/"))
        name = unquote(url.split("?", 1)[0]).rsplit("/", 1)[-1]
        if not _STAMP.search(name):  # a download address that names the file in its query
            name = unquote(url).rsplit("/", 1)[-1]
        stamps = _STAMP.findall(name)
        if not stamps:
            continue
        try:
            stamp = datetime.strptime("".join(stamps[-1]), "%Y%m%d%H%M").replace(tzinfo=ZAGREB)
        except ValueError:
            continue
        found.setdefault(name, PriceFile(name, stamp, url))
    return sorted(found.values(), key=lambda f: (f.stamp, f.name), reverse=True)


def pick(files: Iterable[PriceFile], branch: str, now: datetime) -> PriceFile | None:
    """The newest file of the one branch we follow. ``branch`` is a pattern for its name:
    another branch is never read in its place, because its prices can differ. A file
    dated after ``now`` is not used: one chain publishes tomorrow's prices a day ahead."""
    mine = [f for f in files if re.search(branch, f.name, re.I) and f.stamp <= now]
    return max(mine, key=lambda f: (f.stamp, f.name)) if mine else None


def shared(catalogs: Mapping[str, Iterable[PriceListRow]]) -> dict[str, dict[str, PriceListRow]]:
    """Barcode -> shop -> row, for barcodes that two shops or more list."""
    by_code: dict[str, dict[str, PriceListRow]] = {}
    for shop, rows in catalogs.items():
        for row in rows:
            if row.gtin14:
                by_code.setdefault(row.gtin14, {}).setdefault(shop, row)
    return {code: shops for code, shops in by_code.items() if len(shops) > 1}


def overlap_report(catalogs: Mapping[str, list[PriceListRow]]) -> dict[str, Any]:
    """What two or more shops share: counts, pairs and how far the prices are apart."""
    common = shared(catalogs)
    shops = sorted(catalogs)
    spreads = sorted(
        (max(r.price_cents for r in s.values()) - min(r.price_cents for r in s.values()))
        / min(r.price_cents for r in s.values())
        for s in common.values()
    )
    return {
        "barcodes_in_2_or_more": len(common),
        "by_number_of_shops": {
            str(n): sum(1 for s in common.values() if len(s) == n) for n in range(2, len(shops) + 1)
        },
        "pairs": {
            f"{a} + {b}": sum(1 for s in common.values() if a in s and b in s)
            for i, a in enumerate(shops)
            for b in shops[i + 1 :]
        },
        "same_price": sum(1 for x in spreads if x == 0),
        "median_gap": round(spreads[len(spreads) // 2], 4) if spreads else None,
        "gap_over_100_pct": sum(1 for x in spreads if x > 1.0),
    }
