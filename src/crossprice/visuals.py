"""README visuals, generated from the latest real run.

    python -m crossprice.visuals --data data --out assets

Writes ``hero.svg`` and ``pipeline.svg`` and a still copy of each
(``*-still.svg``: the final frame, no animation). Rules (F1 D-022 and D-025,
docs/decisions.md D-018):

* Loaded as an image in the README, so no external fonts or scripts: the
  dashboard's self-hosted subsets are embedded as base64 WOFF2.
* CSS animation only, an 8 s loop whose last 2 s hold the final frame. The final
  frame is every element's default style, so a renderer without animation, the
  still copy and ``prefers-reduced-motion`` all show the result.
* Phone-readable: in the 1000 px viewBox, headings at least 36 px and every other
  text at least 30 px.
* Every number and row comes from the run files; the alt text repeats them.
* Chains by alias and products by kind and size (owner decision, 9 Dec 2026): no
  chain's or brand's own name in any text or alt text.
* SteadyData light system: headings #0B1416, body #3D4B49, muted #5F716E, lower
  #0E8A7D, higher #D98E14 with text labels.
* Canvas rule (owner decision, 22 Nov 2026): the outermost background is the canvas
  #F3F8F7 (never pure white, never dark); cards inside are #FFFFFF with border
  #E2EAE8 and radius 14. ``scripts/check_canvas.cjs`` checks the first <rect>.
"""

from __future__ import annotations

import argparse
import base64
import html
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from crossprice.chains import load_chains
from crossprice.compare import read_comparison
from crossprice.outputs import last_published, read_runs
from crossprice.readme import rows_to_show

ASSETS = Path(__file__).parent / "site_assets" / "fonts"
PAGE, ALT, LINE = "#FFFFFF", "#F3F8F7", "#E2EAE8"
INK, BODY, MUTED = "#0B1416", "#3D4B49", "#5F716E"
ACCENT, LOWER, HIGHER, SOFT = "#0B7468", "#0E8A7D", "#D98E14", "#E3F3F0"
LOOP_S = 8
MIN_HEADING_PX = 36
MIN_TEXT_PX = 30
FONTS = {
    ("PJ", 400): "plus-jakarta-sans-400.woff2",
    ("PJ", 700): "plus-jakarta-sans-700.woff2",
    ("PJ", 800): "plus-jakarta-sans-800.woff2",
}

BASE_CSS = f"""
text{{font-family:PJ,"Plus Jakarta Sans",system-ui,sans-serif;font-variant-numeric:tabular-nums}}
.h{{fill:{INK};font-weight:800}}.t{{fill:{INK};font-weight:700}}.b{{fill:{BODY}}}.m{{fill:{MUTED}}}
.lower{{fill:{LOWER}}}.higher{{fill:{HIGHER}}}
"""


def _fonts_css() -> str:
    out = []
    for (family, weight), name in FONTS.items():
        data = base64.b64encode((ASSETS / name).read_bytes()).decode()
        out.append(
            f"@font-face{{font-family:{family};font-weight:{weight};"
            f"src:url(data:font/woff2;base64,{data}) format('woff2')}}"
        )
    return "".join(out)


@dataclass(frozen=True)
class Visual:
    width: int
    height: int
    title: str
    desc: str
    body: str
    animation: str
    final: str  # declarations of the final frame, the default state

    def render(self, animated: bool = True) -> str:
        css = _fonts_css() + BASE_CSS + self.final
        if animated:
            forced = re.sub(r"([^;{}]+:[^;{}]+)(?=[;}])", r"\1!important", self.final)
            css += (
                self.animation
                + "@media (prefers-reduced-motion:reduce){*{animation:none!important}"
                + forced
                + "}"
            )
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {self.height}" '
            f'width="{self.width}" height="{self.height}" role="img" '
            f'aria-labelledby="t d"><title id="t">{html.escape(self.title)}</title>'
            f'<desc id="d">{html.escape(self.desc)}</desc><style>{css}</style>'
            f'<rect width="100%" height="100%" fill="{ALT}"/>{self.body}</svg>'
        )


def _fade(cls: str, start: float, end: float) -> str:
    """Keyframes: hidden until ``start`` s, visible from ``end`` s to the loop's end."""
    a, b = start / LOOP_S * 100, end / LOOP_S * 100
    return (
        f"@keyframes k{cls}{{0%,{a:.1f}%{{opacity:0;transform:translateY(12px)}}"
        f"{b:.1f}%,100%{{opacity:1;transform:none}}}}"
        f".{cls}{{animation:k{cls} {LOOP_S}s ease-out infinite}}"
    )


def _grow(cls: str, start: float, end: float) -> str:
    a, b = start / LOOP_S * 100, end / LOOP_S * 100
    return (
        f"@keyframes k{cls}{{0%,{a:.1f}%{{transform:scaleX(0)}}{b:.1f}%,100%{{transform:scaleX(1)}}}}"
        f".{cls}{{transform-box:fill-box;transform-origin:left;"
        f"animation:k{cls} {LOOP_S}s ease-out infinite}}"
    )


def _esc(text: str) -> str:
    return html.escape(text, quote=True)


def _fit(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def money(cents: int) -> str:
    return f"€{cents / 100:,.2f}"


def hero(facts: dict[str, Any]) -> Visual:
    """Problem, one real product at every chain that sells it, result as one number."""
    offers = facts["hero_offers"]
    low = min(o["cents"] for o in offers)
    high = max(o["cents"] for o in offers)
    parts = [
        '<g class="b1"><text class="h" x="48" y="84" font-size="46">Same product, different price</text>'
        f'<text class="b" x="48" y="134" font-size="30">{facts["chains"]} store chains, compared every day</text></g>',
        f'<g class="b2"><rect x="32" y="168" width="936" height="{120 + 62 * len(offers)}" rx="14" fill="{PAGE}" stroke="{LINE}" stroke-width="2"/>'
        '<text class="m" x="64" y="214" font-size="30">Same barcode</text>'
        f'<text class="t" x="64" y="252" font-size="32">{_esc(_fit(facts["hero_title"], 46))}</text></g>',
    ]
    animation = _fade("b1", 0.0, 0.6) + _fade("b2", 0.8, 1.4)
    for i, o in enumerate(offers):
        y = 300 + 62 * i
        is_low = o["cents"] == low
        bar_w = 300 * o["cents"] / high
        cls = f"r{i}"
        label = "lowest" if is_low else f"+{(o['cents'] - low) / low * 100:.0f}%"
        parts.append(
            f'<g class="{cls}"><text class="b" x="64" y="{y + 12}" font-size="30">{_esc(_fit(o["chain"], 16))}</text>'
            f'<rect class="{cls}bar {"lower" if is_low else "higher"}" x="330" y="{y - 12}" width="{bar_w:.0f}" height="28" rx="4"/>'
            f'<text class="t" x="{330 + bar_w + 16:.0f}" y="{y + 12}" font-size="30">{money(o["cents"])}</text>'
            f'<text class="{"t" if is_low else "m"}" x="936" y="{y + 12}" font-size="30" text-anchor="end">{label}</text></g>'
        )
        animation += _fade(cls, 1.6 + 0.6 * i, 2.1 + 0.6 * i) + _grow(
            f"{cls}bar", 1.8 + 0.6 * i, 2.6 + 0.6 * i
        )
    y0 = 168 + 120 + 62 * len(offers) + 66
    parts.append(
        f'<g class="b3"><text class="h" x="48" y="{y0}" font-size="44">{facts["products"]:,} products compared</text>'
        f'<text class="b" x="48" y="{y0 + 46}" font-size="30">{facts["apart"]:,} of them 10% or more apart, {facts["run_date"]}</text></g>'
    )
    end = 1.6 + 0.6 * len(offers) + 0.8
    animation += _fade("b3", end, end + 0.6)
    rows_text = "; ".join(f"{o['chain']} {money(o['cents'])}" for o in offers)
    return Visual(
        width=1000,
        height=y0 + 86,
        title="Same product, different price",
        desc=(
            f"{facts['hero_title']} with one barcode at {len(offers)} store chains on "
            f"{facts['run_date']}: {rows_text}. {facts['products']:,} products compared in that "
            f"run, {facts['apart']:,} of them 10% or more apart."
        ),
        body="".join(parts),
        animation=animation,
        final="",
    )


def pipeline(facts: dict[str, Any]) -> Visual:
    """The four steps, each with its number from the latest run."""
    steps = [
        ("1 Read", f"{facts['chains_ok']} price files a day", f"{facts['barcodes']:,} barcodes"),
        ("2 Match", "barcode, then the names", f"{facts['held']:,} set aside"),
        ("3 Compare", "lowest price and gap", f"{facts['products']:,} products"),
        ("4 Publish", "CSV, page, change log", "every day"),
    ]
    w, h = 1000, 700
    parts = ['<text class="h" x="48" y="76" font-size="44">How it works, every day</text>']
    animation = ""
    for i, (head, line1, line2) in enumerate(steps):
        x, y = 32 + (i % 2) * 484, 116 + (i // 2) * 280
        cls = f"s{i}"
        parts.append(
            f'<g class="{cls}"><rect x="{x}" y="{y}" width="452" height="248" rx="14" fill="{PAGE}" stroke="{LINE}" stroke-width="2"/>'
            f'<rect x="{x}" y="{y}" width="10" height="248" rx="4" fill="{ACCENT}"/>'
            f'<text class="h" x="{x + 40}" y="{y + 70}" font-size="40">{_esc(head)}</text>'
            f'<text class="b" x="{x + 40}" y="{y + 134}" font-size="30">{_esc(line1)}</text>'
            f'<text class="t" x="{x + 40}" y="{y + 190}" font-size="32">{_esc(line2)}</text></g>'
        )
        animation += _fade(cls, 0.3 + 1.1 * i, 0.9 + 1.1 * i)
    return Visual(
        width=w,
        height=h,
        title="How it works, every day",
        desc=(
            f"1 Read: {facts['chains_ok']} price files, {facts['barcodes']:,} barcodes. "
            f"2 Match: by barcode, then the chains' names are read against each other; "
            f"{facts['held']:,} products set aside. "
            f"3 Compare: lowest price and gap for {facts['products']:,} products. "
            f"4 Publish: CSV, page and change log. Run of {facts['run_date']}."
        ),
        body="".join(parts),
        animation=animation,
        final="",
    )


def collect(data: Path, chains_path: Path) -> dict[str, Any]:
    """The facts the visuals show, from runs.jsonl and comparison.csv only."""
    shown = last_published(read_runs(data))
    if shown is None:
        raise ValueError("no good run yet: nothing to draw")
    chains = load_chains(chains_path)
    names = {c.id: c.alias for c in chains}
    # The first row of the README too: the widest gap among the products of most chains.
    best = rows_to_show(read_comparison(data / "latest" / "comparison.csv", chains), 1)[0]
    comp = shown["comparison"]
    return {
        "chains": len(chains),
        "chains_ok": shown["retailers_ok"],
        "barcodes": shown["offers_live"],
        "products": comp["products_matched"],
        "apart": comp["gap_worth_a_look"],
        "held": comp["held_total"],
        "run_date": shown["started_at"][:10],
        "hero_title": best.title,
        "hero_offers": sorted(
            ({"chain": names[o.chain], "cents": o.cents} for o in best.offers),
            key=lambda o: (o["cents"], o["chain"]),
        ),
    }


def write_all(data: Path, chains: Path, out: Path) -> list[Path]:
    facts = collect(data, chains)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name, v in {"pipeline": pipeline(facts), "hero": hero(facts)}.items():
        for suffix, animated in (("", True), ("-still", False)):
            path = out / f"{name}{suffix}.svg"
            path.write_text(v.render(animated), encoding="utf-8")
            written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("data"))
    p.add_argument("--chains", type=Path, default=Path("config/chains.yml"))
    p.add_argument("--out", type=Path, default=Path("assets"))
    a = p.parse_args(argv)
    for path in write_all(a.data, a.chains, a.out):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
