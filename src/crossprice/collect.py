"""Collect: every compared retailer's catalog, then the day's GTIN probes.

Two phases inside one run, on one runner, sharing one run-wide pacer:

1. **Catalogs.** robots.txt, then every ``/products.json`` page (at most
   ``MAX_PAGES``). Products in an excluded category are dropped here; a retailer
   above the excluded share is stopped (D-007).
2. **Probes.** After all catalogs are in, the matchers say which products are
   worth a GTIN (:func:`crossprice.gtincache.plan_probes`); each probe reads the
   product ``.js`` (variant barcodes, and integer-cent prices that cross-check the
   catalog). One product page per retailer gives the USD currency proof.

Raw bodies are parsed and dropped; only slim product dicts survive.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

import httpx

from crossprice.gtin import normalize_gtin
from crossprice.normalize import slim_product
from crossprice.polite import THROTTLED_STOP, RobotsDisallowed, StoreSession, StoreStopped
from crossprice.retailers import Retailer
from crossprice.screen import STORE_DROP_SHARE, is_excluded, screen_content
from crossprice.witness import (
    is_products_payload,
    jsonld_currencies,
    jsonld_gtins,
    price_to_cents,
    shopify_active_currency,
)

PAGE_LIMIT = 250
# Stops that only mean "not now, too many requests" (INC-007, INC-008): in the probe
# phase they end the probes, not the retailer.
RATE_STOPS = ("retries exhausted: http 429", THROTTLED_STOP, "run halted")
MAX_PAGES = 16
# A retailer's .js prices may differ from its catalog for a product that changed
# between the two requests; more than this share of compared variants is a mismatch.
WITNESS_MAX_DIFF_SHARE = 0.05

Status = Literal["ok", "failed", "mismatch", "excluded"]


@dataclass
class Probe:
    product_id: int
    handle: str
    status: str = "ok"  # ok | missing
    gtins: dict[int, str | None] = field(default_factory=dict)
    compared: int = 0
    price_diffs: int = 0
    jsonld_gtins: int = 0


@dataclass
class RetailerFetch:
    retailer_id: str
    host: str
    observed_at: datetime
    status: Status = "failed"
    reason: str | None = None
    products: list[dict[str, Any]] = field(default_factory=list)
    excluded_products: int = 0
    pages: int = 0
    probes: list[Probe] = field(default_factory=list)
    currencies: set[str] = field(default_factory=set)
    content_flags: dict[str, list[str]] = field(default_factory=dict)
    requests: int = 0
    retries: int = 0
    retry_causes: list[str] = field(default_factory=list)
    request_log: list[tuple[float, str, str]] = field(default_factory=list)
    elapsed_s: float = 0.0
    proof_handle: str | None = None
    proof_jsonld_gtins: int = 0
    probes_stopped: str | None = None

    @property
    def complete(self) -> bool:
        return self.status == "ok"

    def report(self) -> dict[str, Any]:
        """Summary for runs.jsonl (no catalog content)."""
        compared = sum(p.compared for p in self.probes)
        return {
            "retailer_id": self.retailer_id,
            "host": self.host,
            "status": self.status,
            "reason": self.reason,
            "products": len(self.products),
            "variants": sum(len(p["variants"]) for p in self.products),
            "excluded_products": self.excluded_products,
            "pages": self.pages,
            "probes": len(self.probes),
            "probe_variants_with_gtin": sum(1 for p in self.probes for g in p.gtins.values() if g),
            "probe_variants": sum(len(p.gtins) for p in self.probes),
            "witness_compared": compared,
            "witness_price_diffs": sum(p.price_diffs for p in self.probes),
            "currencies": sorted(self.currencies),
            "content_flags": self.content_flags,
            "requests": self.requests,
            "retries": self.retries,
            "retry_causes": self.retry_causes,
            "request_log": [list(e) for e in self.request_log],
            "elapsed_s": self.elapsed_s,
            "probes_stopped": self.probes_stopped,
        }


def _json(resp: httpx.Response) -> Any:
    try:
        return json.loads(resp.content)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def _bookkeeping(session: StoreSession, out: RetailerFetch, started: float) -> None:
    out.requests = session.requests_made
    out.retries = session.retries_made
    out.retry_causes = list(session.retry_causes)
    out.request_log = list(session.request_log)
    out.elapsed_s = round(out.elapsed_s + time.monotonic() - started, 1)


async def fetch_catalog(session: StoreSession, retailer: Retailer) -> RetailerFetch:
    """Phase 1 for one retailer. Never raises for retailer problems."""
    started = time.monotonic()
    out = RetailerFetch(retailer.id, retailer.host, datetime.now(UTC).replace(microsecond=0))
    try:
        await session.load_robots()
        if session.stopped_reason:
            out.reason = session.stopped_reason
        else:
            await _pages(session, retailer, out)
    except StoreStopped as exc:
        out.status, out.reason = "failed", exc.reason
    except RobotsDisallowed as exc:
        out.status, out.reason = "failed", f"robots.txt disallows {exc}"
    if out.status == "failed":
        out.products = []
    _bookkeeping(session, out, started)
    return out


async def _pages(session: StoreSession, retailer: Retailer, out: RetailerFetch) -> None:
    raw: list[dict[str, Any]] = []
    for page in range(1, MAX_PAGES + 1):
        resp = await session.get("/products.json", {"limit": PAGE_LIMIT, "page": page})
        out.pages = page
        data = _json(resp)
        if resp.status_code != 200 or not is_products_payload(data):
            out.reason = f"/products.json page {page}: http {resp.status_code}, not a catalog"
            return
        batch = [slim_product(p) for p in data["products"] if isinstance(p, dict)]
        raw.extend(batch)
        if len(batch) < PAGE_LIMIT:
            break
    else:
        out.reason = f"/products.json has more than {MAX_PAGES} pages"
        return
    reviewed = retailer.screen_reviewed
    flagged = [p for p in raw if is_excluded(p, reviewed)]
    out.content_flags = screen_content(flagged, reviewed_titles=reviewed)
    out.excluded_products = len(flagged)
    if raw and len(flagged) / len(raw) > STORE_DROP_SHARE:
        out.status = "excluded"
        out.reason = f"{len(flagged)} of {len(raw)} products in excluded categories: " + ", ".join(
            sorted(out.content_flags)
        )
        return
    out.products = [p for p in raw if not is_excluded(p, reviewed)]
    out.status = "ok"


async def _probe(session: StoreSession, product: dict[str, Any]) -> Probe:
    probe = Probe(product_id=int(product["id"]), handle=str(product["handle"]))
    resp = await session.get(f"/products/{probe.handle}.js")
    data = _json(resp)
    if resp.status_code != 200 or not isinstance(data, dict):
        probe.status = "missing"
        return probe
    catalog = {int(v["id"]): v for v in product["variants"] if isinstance(v.get("id"), int)}
    for v in data.get("variants") or []:
        vid = v.get("id")
        if not isinstance(vid, int):
            continue
        probe.gtins[vid] = normalize_gtin(v.get("barcode"))
        if vid in catalog:
            probe.compared += 1
            if v.get("price") != price_to_cents(catalog[vid].get("price")):
                probe.price_diffs += 1
    return probe


async def _currency_page(session: StoreSession, handle: str, out: RetailerFetch) -> int:
    """Read the proof product's page; returns how many JSON-LD barcodes it shows."""
    resp = await session.get(f"/products/{handle}", expect="html")
    if resp.status_code != 200:
        return 0
    html = resp.text
    out.currencies |= jsonld_currencies(html)
    theme = shopify_active_currency(html)
    if theme:
        out.currencies.add(theme)
    return len(jsonld_gtins(html))


def _fail(out: RetailerFetch, exc: Exception) -> None:
    if isinstance(exc, RobotsDisallowed):
        out.status, out.reason = "failed", f"robots.txt disallows {exc}"
    else:
        out.status, out.reason = "failed", exc.reason if isinstance(exc, StoreStopped) else str(exc)


async def fetch_currency(
    session: StoreSession, out: RetailerFetch, proof_handle: str | None
) -> None:
    """Phase 2a for one retailer: the USD currency proof, one product page.

    It runs for every retailer before any GTIN probe (INC-007), so a probe phase
    cut short by 429s cannot leave a completely read catalog without its proof."""
    if not out.complete:
        return
    started = time.monotonic()
    try:
        if proof_handle:
            out.proof_handle = proof_handle
            out.proof_jsonld_gtins = await _currency_page(session, proof_handle, out)
    except (StoreStopped, RobotsDisallowed) as exc:
        _fail(out, exc)
    if out.status == "ok" and not out.currencies:
        out.status, out.reason = "failed", "no currency proof on the sampled product page"
    if out.status == "failed":
        out.products = []
    _bookkeeping(session, out, started)


async def fetch_probes(session: StoreSession, out: RetailerFetch, product_ids: list[int]) -> None:
    """Phase 2b for one retailer: GTIN probes and the witness check.

    Probes are extra reads of a catalog already read completely and proven to be in
    US dollars. When they are refused for rate (a 429, retried or not, or
    the run halted on 429s), the probes stop and the catalog stays (INC-007); the
    probes not made are counted in ``probes_stopped``. Any other stop (a block,
    robots.txt) still fails the retailer."""
    if not out.complete:
        return
    started = time.monotonic()
    by_id = {int(p["id"]): p for p in out.products if p.get("id") and p.get("handle")}
    todo = [pid for pid in product_ids if pid in by_id]
    try:
        for pid in todo:
            out.probes.append(await _probe(session, by_id[pid]))
    except StoreStopped as exc:
        if exc.reason.startswith(RATE_STOPS):
            out.probes_stopped = f"{len(todo) - len(out.probes)} probes not made: {exc.reason}"
        else:
            _fail(out, exc)
    except RobotsDisallowed as exc:
        _fail(out, exc)
    for p in out.probes:
        if p.handle == out.proof_handle:
            p.jsonld_gtins = out.proof_jsonld_gtins
    if out.status == "ok":
        compared = sum(p.compared for p in out.probes)
        diffs = sum(p.price_diffs for p in out.probes)
        if compared and diffs > max(1, WITNESS_MAX_DIFF_SHARE * compared):
            out.status = "mismatch"
            out.reason = f"product .js prices differ from the catalog on {diffs} of {compared}"
    if out.status == "failed":
        out.products = []
    _bookkeeping(session, out, started)
