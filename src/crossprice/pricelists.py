"""Price lists that shops publish for software to read.

Croatia's rules on publishing price lists (Official Gazette 132/2026, in force since
17 November 2026) oblige every trader with a website to publish its current prices as a
``.csv`` or ``.xml`` file, name, brand, price and barcode included, and to let automated
programs collect them (Article 5). Reading such a file needs one page and one download a
shop a day, and no shop has to be asked for pages it does not want read.

This module finds the newest file on a shop's price list page and turns it into rows.
"""

from __future__ import annotations

import csv
import html
import io
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote, urljoin

from crossprice.gtin import normalize_gtin

# A link in a page, or a file named in the JSON that a page loads its list from.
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
    """The file's text. The law asks for UTF-8; older exports are Windows-1250."""
    try:
        return body.decode("utf-8-sig")
    except UnicodeDecodeError:
        return body.decode("cp1250", errors="replace")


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
            )
        )
    stats.rows = len(rows)
    return rows, stats, cols


def newest_link(page: str, base_url: str, prefer: str = "") -> tuple[str, str] | None:
    """(date and time, address) of the newest list on a price list page. ``prefer`` is a
    pattern for the one branch we follow, so that the same branch is read every day."""
    found: list[tuple[bool, str, str]] = []
    for raw in _FILE.findall(page):
        url = urljoin(base_url, html.unescape(raw).replace("\\/", "/"))
        readable = unquote(url)
        stamps = _STAMP.findall(readable)
        if not stamps:
            continue
        liked = bool(prefer and re.search(prefer, readable, re.I))
        found.append((liked, "".join(stamps[-1]), url))
    if not found:
        return None
    _, stamp, url = max(found, key=lambda f: (f[0], f[1], f[2]))
    return stamp, url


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
