"""Four small price files, written the way the four chains write theirs."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path

from crossprice.chains import Chain
from crossprice.gtin import check_digit_ok
from crossprice.pricelists import ZAGREB, PriceFile, parse
from crossprice.reading import ChainRead
from crossprice.run import Reader

ROOT = Path(__file__).resolve().parents[1]
CHAINS = ROOT / "config" / "chains.yml"
PUBLIC = ROOT / "config" / "public.yml"
T0 = datetime(2026, 12, 28, 9, 0, tzinfo=ZAGREB)
A, B, C, D = "drugstore-a", "drugstore-b", "supermarket-c", "hypermarket-d"

# number -> (name at each chain, price at each chain); a price with "*" is a sale.
Goods = dict[int, dict[str, tuple[str, str]]]
GOODS: Goods = {
    1: {
        A: ("MARKA ŠAMPON KOPRIVA 950ML", "5,50"),
        B: ("MARKA ŠAMPON ZA KOSU KOPRIVA 950 ml *INT", "4,70"),
        C: ("ŠAMPON MARKA KOPR 950ml", "5,29"),
        D: ("Marka Šam.za kosu Kopriva 950ml", "1,99*"),
    },
    2: {
        A: ("MARKA RUŽ ZA USNE 030", "10,00"),
        B: ("MARKA LIPSTICK RUŽ 30", "10,00"),
    },
    3: {
        A: ("DRUGA DET.ZA SUĐE LIMUN 450ML", "2,00"),
        C: ("DET DRUGA LIMUN 450 ml", "1,50*"),
        D: ("Druga Det.za suđe limun, 450 ml", "1,80"),
    },
    4: {  # two shades under one barcode
        A: ("MARKA PUDER U KAM.01", "8,00"),
        B: ("MARKA PUDER U KAMENU 002", "7,00"),
    },
    5: {  # a piece and a case
        A: ("MARKA PALETA SJENILA", "1,00"),
        B: ("MARKA PALETA SJENILA", "9,50"),
    },
    6: {C: ("KREKER RIŽA 100g", "1,20"), D: ("Kreker riža 100 g", "1,10")},
    7: {A: ("MARKA NEPOZNATO XQ", "3,00"), B: ("MARKA NEPOZNATO XQ", "3,10")},
    8: {A: ("SAMO OVDJE ŠAMPON 200ML", "3,00")},
}
CATEGORY = {6: "HRANA"}


def dyes(n: int, price: str) -> Goods:
    """``n`` shades of one hair dye: at one chain for ``price``, at another for 6 euro."""
    name = "MARKA BOJA ZA KOSU"
    return {
        200 + i: {A: (f"{name} {i + 1}", price), B: (f"{name} {i + 1}", "6,00")} for i in range(n)
    }


def gtin(number: int) -> str:
    body = f"40059{number:07d}"
    return next(body + str(d) for d in range(10) if check_digit_ok(body + str(d)))


def price_file(chain: str, goods: Goods) -> bytes:
    category = chain == D
    head = "naziv proizvoda;šifra;marka;MPC;poseban oblik prodaje;barkod"
    lines = [head + (";kategorija proizvoda" if category else "")]
    for number, names in goods.items():
        if chain not in names:
            continue
        name, price = names[chain]
        sale = "DA" if price.endswith("*") else "NE"
        line = f"{name};{number};Marka;{price.rstrip('*')};{sale};{gtin(number)}"
        lines.append(line + (f";{CATEGORY.get(number, 'KOZMETIKA')}" if category else ""))
    return "\n".join(lines).encode()


def read(
    chain: str, goods: Goods, now: datetime = T0, age: timedelta = timedelta(hours=2)
) -> ChainRead:
    body = price_file(chain, goods)
    rows, stats, _ = parse(body)
    stamp = now.astimezone(ZAGREB) - age
    file = PriceFile(f"{chain}_{stamp:%Y%m%d_%H%M}.csv", stamp, f"https://x.example/{chain}.csv")
    return ChainRead(chain, file, rows, stats, len(body))


def reader(goods: Goods, problems: dict[str, str] | None = None) -> Reader:
    """A reader that gives every chain its file of ``goods``, or its problem."""

    def reads(chains: Sequence[Chain], now: datetime) -> list[ChainRead]:
        return [
            ChainRead(c.id, problem=(problems or {})[c.id])
            if c.id in (problems or {})
            else read(c.id, goods, now)
            for c in chains
        ]

    return reads
