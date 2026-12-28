"""The store chains we compare: ``config/chains.yml``.

A chain is shown by its kind and a letter that it keeps ("Drugstore A"); its own name
is not shown on a public page (owner decision, 9 Dec 2026). ``branch`` is a pattern for
the one branch whose price file is read every day (D-028).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Chain:
    id: str
    alias: str
    kind: str
    page: str
    branch: str


def load_chains(path: Path) -> list[Chain]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    chains = [
        Chain(
            id=str(c["id"]),
            alias=str(c["alias"]),
            kind=str(c["kind"]),
            page=str(c["page"]),
            branch=str(c["branch"]),
        )
        for c in raw["chains"]
    ]
    if len({c.id for c in chains}) != len(chains) or len({c.alias for c in chains}) != len(chains):
        raise ValueError(f"{path}: two chains share an id or an alias")
    for c in chains:
        if not re.fullmatch(r"[a-z][a-z0-9-]*", c.id):
            raise ValueError(f"{path}: {c.id!r} is not a plain id")
        if not c.page.startswith("https://"):
            raise ValueError(f"{path}: {c.id}: the page must be an https address")
        re.compile(c.branch)
    return chains
