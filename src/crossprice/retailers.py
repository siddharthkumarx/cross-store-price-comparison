"""The compared retailer list (config/retailers.yml, generated from recon evidence).

Public alias (owner decision, 9 Dec 2026): every store has an ``alias`` next to it in
the config, made of its category and a letter in config order, such as "Beauty store
A". The README, the dashboard and the visuals show the alias, never the store's name
or host; the data files keep the store ids. A store keeps its alias for life, a new
store takes the next free letter of its category, and a removed store's alias goes to
``retired_aliases`` so that its letter is never used again (``assign_aliases``).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

# The public category of a vertical, as the aliases say it.
CATEGORIES = {"skincare": "Beauty"}
ALIAS = re.compile(r"^(?P<category>[A-Z][A-Za-z -]*) store (?P<letter>[A-Z]+)$")


@dataclass(frozen=True)
class Retailer:
    id: str
    name: str
    vertical: str
    host: str
    screen_reviewed: frozenset[str] = frozenset()
    alias: str = ""

    @property
    def base_url(self) -> str:
        return f"https://{self.host}"

    def product_url(self, handle: str, variant_id: int | None = None) -> str:
        url = f"{self.base_url}/products/{handle}"
        return f"{url}?variant={variant_id}" if variant_id else url


def category(vertical: str) -> str:
    """The public category of a vertical, such as "Beauty" for skincare."""
    return CATEGORIES.get(vertical) or vertical.replace("-", " ").capitalize()


def letter(n: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA: the letters of the aliases, in order."""
    out = ""
    n += 1
    while n:
        n, rest = divmod(n - 1, 26)
        out = chr(ord("A") + rest) + out
    return out


def assign_aliases(
    stores: Iterable[tuple[str, str]],
    current: Mapping[str, str],
    retired: Iterable[str] = (),
) -> tuple[dict[str, str], list[str]]:
    """Aliases for ``stores`` (id, vertical) in config order, and the retired aliases.

    A store in ``current`` keeps its alias; a store that is no longer listed retires
    its alias; a new store takes the first letter of its category that no store has
    or had.
    """
    stores = list(stores)
    ids = {sid for sid, _ in stores}
    retired_out = list(dict.fromkeys(retired))
    retired_out += [a for sid, a in current.items() if sid not in ids and a not in retired_out]
    taken = set(retired_out) | {current[sid] for sid in ids if sid in current}
    out: dict[str, str] = {}
    for sid, vertical in stores:
        if sid in current:
            out[sid] = current[sid]
            continue
        n = 0
        while (alias := f"{category(vertical)} store {letter(n)}") in taken:
            n += 1
        out[sid] = alias
        taken.add(alias)
    return out, retired_out


def check_aliases(raw: Mapping[str, Any]) -> None:
    """Every store has a well-formed alias of its own, never a retired one."""
    retired = set(raw.get("retired_aliases") or [])
    seen: set[str] = set()
    for r in raw["retailers"]:
        alias = str(r.get("alias") or "")
        if not ALIAS.match(alias):
            raise ValueError(f"retailer {r['id']}: alias {alias!r} is not 'Category store X'")
        if alias in seen or alias in retired:
            raise ValueError(f"retailer {r['id']}: alias {alias!r} is taken or retired")
        seen.add(alias)


def load_retailers(path: Path) -> list[Retailer]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    check_aliases(raw)
    retailers = [
        Retailer(
            id=str(r["id"]),
            name=str(r["name"]),
            vertical=str(r["vertical"]),
            host=str(r["host"]),
            screen_reviewed=frozenset(str(t) for t in r.get("screen_reviewed") or []),
            alias=str(r["alias"]),
        )
        for r in raw["retailers"]
    ]
    ids = [r.id for r in retailers]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate retailer ids in retailers.yml")
    return retailers


def aliases(retailers: Iterable[Retailer]) -> dict[str, str]:
    """Store id -> public alias."""
    return {r.id: r.alias for r in retailers}
