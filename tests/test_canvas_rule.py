"""Canvas rule (owner decision, 22 Nov 2026): every image's outermost background is
#F3F8F7 (never pure white, never dark), cards inside #FFFFFF with border #E2EAE8 and
radius 14. scripts/check_canvas.cjs checks the edge pixels of every tracked PNG and the
first <rect> fill of every SVG (exceptions listed there). Needs Node (no packages)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from crossprice.visuals import Visual, hero, pipeline

ROOT = Path(__file__).resolve().parents[1]


def _check(cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["node", str(ROOT / "scripts" / "check_canvas.cjs")],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.skipif(not shutil.which("node"), reason="Node not installed")
def test_every_image_sits_on_the_canvas() -> None:
    result = _check(ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "0 failing" in result.stdout


@pytest.mark.skipif(not shutil.which("node"), reason="Node not installed")
def test_the_check_fails_on_a_white_svg_background(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(ROOT / "scripts" / "check_canvas.cjs", repo / "scripts" / "check_canvas.cjs")
    (repo / "white.svg").write_text('<svg><rect width="100%" height="100%" fill="#FFFFFF"/></svg>')
    (repo / "canvas.svg").write_text('<svg><rect width="100%" height="100%" fill="#F3F8F7"/></svg>')
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    result = subprocess.run(
        ["node", "scripts/check_canvas.cjs"], cwd=repo, capture_output=True, text=True, check=False
    )
    assert result.returncode == 1
    assert "FAIL white.svg: first <rect> fill is #FFFFFF" in result.stdout
    assert "canvas.svg" not in result.stdout


FACTS = {
    "vertical": "outdoor",
    "retailers": 6,
    "retailers_ok": 5,
    "offers": 1234,
    "products_matched": 321,
    "precision_text": "barcodes only",
    "match_line": "barcode matches",
    "changes": 12,
    "run_date": "2026-12-08",
    "hero_row": {
        "product": "Serum, 30 ml",
        "matched": "Same barcode",
        "offers": [
            {"retailer": "Beauty store A", "cents": 1000},
            {"retailer": "Beauty store B", "cents": 1200},
        ],
    },
}


@pytest.mark.parametrize("make", [hero, pipeline])
def test_visuals_draw_the_canvas_first_and_white_cards(make: object) -> None:
    v: Visual = make(FACTS)  # type: ignore[operator]
    for svg in (v.render(), v.render(animated=False)):
        first = svg[svg.index("<rect") : svg.index(">", svg.index("<rect"))]
        assert 'fill="#F3F8F7"' in first
        cards = [r for r in svg.split("<rect")[2:] if 'stroke="#E2EAE8"' in r]
        assert cards
        for card in cards:
            assert 'fill="#FFFFFF"' in card
            assert 'rx="14"' in card
