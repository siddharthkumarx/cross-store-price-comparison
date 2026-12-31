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
# How a file writes "sold by the piece", and the share of its rows that must say so before
# another unit in that column means a price a kilo.
_PIECE = frozenset({"ko", "kom", "kos", "komad", "st", "pc", "pcs"})
_PIECE_SHARE = 0.9
_MEASURE = frozenset({"kg", "g", "l", "lit", "m", "m2"})
_NET = re.compile(r"\d+(?:[.,]\d+)? ?(?:ml|cl|lt|lit|l|kg|gr|g)")

# "Nema posebnog oblika", "nije na akciji": the words for no sale.
_NO_SALE_WORDS = re.compile(r"(?:nema|bez|nije)\b")
# What only some buyers pay: a price for members, with a card, a coupon or the shop's app,
# for the newsletter or online only. "Članak" is an article and no member.
_MEMBERS = re.compile(
    r"\b(clan(?!ak|k|c)\w*|klub\w*|club|kartic\w*|\w*card|lojaln\w*|vjernost\w*|loyalty|"
    r"aplikacij\w*|app|kupon\w*|newsletter\w*|umirovljeni\w*|student\w*|"
    r"online|web|webshop|internet\w*)\b"
)
# A price without the tax, or in the old currency, is not what a buyer pays.
_OTHER_MONEY = re.compile(r"\bbez pdv|\b(kn|hrk)\b|\bkun\w*\b")
# Column names differ from shop to shop; the law fixes the order and the content. The
# first rule that matches a header wins, so the more exact words come first.
_COLUMNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("members", _MEMBERS),
    ("other_money", _OTHER_MONEY),
    ("unit_price", re.compile(r"cijena.*(jedinicu|jed\.? ?mj)|jedinicna")),
    ("unit_price", re.compile(r"(cijena|mpc).*\b(za|po) (kg|kilogram|l|lit\w*|100|m|kom)\b")),
    ("weight", re.compile(r"\(kg\)")),
    ("sale_name", re.compile(r"= ?akcij")),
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
    # The net content as the file states it in a column of its own ("50 ml"), or "".
    net: str = ""
    # The price is for a kilo, a litre or a metre and not for one piece.
    by_weight: bool = False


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


def _price_today(shelf: int | None, sale: int | None, sale_name: str) -> int | None:
    """What every buyer pays today, or ``None`` when the row does not say it.

    A sale for members or card holders only is not everybody's price: the shelf price
    counts, and a row that gives only one price beside such a sale says nothing. A sale
    price above the shelf price contradicts itself."""
    if _MEMBERS.search(sale_name):
        return shelf if sale else None
    if sale and shelf and sale > shelf:
        return None
    return sale or shelf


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
    lines = [line for line in reader if any(c.strip() for c in line)]

    def cell(line: list[str], field: str) -> str:
        i = cols.get(field)
        return line[i].strip() if i is not None and i < len(line) else ""

    # "50 ml" in one cell, or "50" with "ML" in the next: a file writes it one way.
    in_one_cell = any(_NET.fullmatch(plain(cell(line, "quantity"))) for line in lines)

    units = [plain(cell(line, "unit")) for line in lines]
    by_piece = sum(u in _PIECE for u in units) >= _PIECE_SHARE * len(units) > 0

    def net(line: list[str]) -> str:
        unit = "" if in_one_cell else cell(line, "unit")
        found = plain(f"{cell(line, 'quantity')} {unit}")
        return found if _NET.fullmatch(found) else ""

    for line, sold_by in zip(lines, units, strict=True):
        stats.lines += 1
        name = _SPACES.sub(" ", cell(line, "name"))
        if not name:
            stats.no_name += 1
            continue
        sale_name = plain(cell(line, "sale_name"))
        if _NO_SALE_WORDS.match(sale_name):
            sale_name = ""
        sale = price_cents(cell(line, "sale_price"))
        price = _price_today(price_cents(cell(line, "price")), sale, sale_name)
        if price is None:
            stats.no_price += 1
            continue
        gtin = normalize_gtin(cell(line, "barcode")) or normalize_gtin(cell(line, "ean"))
        if gtin:
            stats.with_barcode += 1
            if gtin in seen:
                stats.barcode_twice += 1
            seen.add(gtin)
        said = {sale_name, plain(cell(line, "sale_price"))} - _NO_SALE
        rows.append(
            PriceListRow(
                name=name,
                brand=_SPACES.sub(" ", cell(line, "brand")),
                price_cents=price,
                gtin14=gtin,
                on_sale=bool(said) and not _MEMBERS.search(sale_name),
                category=cell(line, "category"),
                net=net(line),
                by_weight=by_piece and sold_by in _MEASURE,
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
