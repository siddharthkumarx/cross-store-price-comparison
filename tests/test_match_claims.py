"""No page, README or badge says our matches are checked before the pass bar is passed.

Owner rule of 22 Dec 2026 (D-022): a barcode shared by two stores is strong evidence and
not more, so until ``data/precision/checked.json`` says "passed" for every matcher, no
public text may promise that the matches are right.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from crossprice.passbar import load
from tests.test_public_names import ROOT, _surfaces, site  # noqa: F401  (fixture)

_MATCH = r"(?:match(?:es|ed|ing)?|pairs?|same products?|same items?)"
_PROMISE = (
    r"(?:proven|proved|verified|guarantee[ds]?|certified|confirmed by hand|checked by hand|"
    r"hand-checked|manually checked|checked in public|double-checked|always right|"
    r"never wrong|error-free|100 ?% (?:accurate|right|correct)|exact(?:ly)?|"
    r"certain enough|with certainty)"
)
CLAIM = re.compile(
    rf"\b{_MATCH}\b[^.|<>\n]{{0,60}}\b{_PROMISE}\b|\b{_PROMISE}\b[^.|<>\n]{{0,40}}\b{_MATCH}\b",
    re.IGNORECASE,
)


def claims(text: str) -> list[str]:
    return [m[0] for m in CLAIM.finditer(text)]


@pytest.mark.parametrize(
    "text",
    [
        "Every match is verified.",
        "matched by barcode, with stock for every product, and checked in public",
        "proven matches",
        "Same products, guaranteed",
        "A product is compared only when the match is certain enough",
        "100 compared pairs are checked by hand",
    ],
)
def test_the_guard_finds_a_promise(text: str) -> None:
    assert claims(text)


def test_no_public_text_promises_the_matches_before_the_bar(site: Path) -> None:  # noqa: F811
    if load(ROOT / "data")["passed"]:
        pytest.skip("the pass bar is passed")
    surfaces = {
        name: text
        for name, text in _surfaces(site).items()
        # The logs of decisions, incidents and results say what was checked, when and how.
        if not name.startswith("docs/") or name == "docs/repo-settings.md"
    }
    for badge in sorted((ROOT / "data" / "badges").glob("*.json")):
        body = json.loads(badge.read_text(encoding="utf-8"))
        surfaces[badge.name] = f"{body['label']} {body['message']}"
    assert {n: c for n, t in surfaces.items() if (c := claims(t))} == {}
    assert "not passed yet" in surfaces["README.md"]
    assert "not passed yet" in surfaces["data/README.md"]
    assert "not passed yet" in surfaces["site/index.html"]
