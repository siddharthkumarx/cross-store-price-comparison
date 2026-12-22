"""INC-008: the held runs of 15 Dec 2026 (0 of 11) and the 4-store 429 pattern of 11-12 Dec.

Shapes from data/runs.jsonl: on 15 Dec, ayla-beauty, soko-glam and credo-beauty answered
429 on catalog page 2 and safe-chic and cos-bar on page 4; the other stores answered
200. On 11 and 12 Dec, cos-bar, credo-beauty, dermsilk and safe-chic answered 429 on a
catalog page in every run. ``tests/fixtures/runs-2026-12-11-to-15.jsonl`` is the
committed request log of the six runs from 11 to 15 Dec, cut to the fields used here.
"""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml

import crossprice.collect as collect_mod
import crossprice.run as run_mod
from crossprice.gtin import check_digit_ok
from crossprice.outputs import parse_iso, read_runs
from crossprice.polite import THROTTLED_STOP, PoliteConfig
from crossprice.rest import REST_DAYS, rest_windows, resting
from crossprice.run import EXIT_HELD, EXIT_OK, EXIT_PARTIAL, RunConfig, run
from tests.fakes import ROBOTS_SHOPIFY

FIXTURE = Path(__file__).parent / "fixtures" / "runs-2026-12-11-to-15.jsonl"
T0 = datetime(2026, 12, 13, 23, 10, tzinfo=UTC)
STORES = [
    "ayla-beauty", "cos-bar", "credo-beauty", "dermsilk", "ohlolly", "onda-beauty",
    "petit-vour", "safe-chic", "soko-glam", "the-choosy-chick", "thirteen-lune",
]  # fmt: skip
# Catalog pages per store on 13 Dec (2 products a page here), the last good run.
PAGES = {
    "ayla-beauty": 3, "cos-bar": 6, "credo-beauty": 8, "dermsilk": 5, "ohlolly": 2,
    "onda-beauty": 2, "petit-vour": 1, "safe-chic": 6, "soko-glam": 2,
    "the-choosy-chick": 2, "thirteen-lune": 4,
}  # fmt: skip
# The catalog page each store first answered 429 to.
DEC_15 = {"ayla-beauty": 2, "soko-glam": 2, "credo-beauty": 2, "safe-chic": 4, "cos-bar": 4}
DEC_11 = {"cos-bar": 5, "credo-beauty": 5, "dermsilk": 5, "safe-chic": 5}
# Every store sells the same products, each with a barcode of its own, so the comparison has
# something to compare.
GTINS = [
    code
    for n in range(2 * max(PAGES.values()))
    for code in (f"61414100{n:03d}{check}" for check in range(10))
    if check_digit_ok(code)
]


def _host(rid: str) -> str:
    return f"{rid}.example"


def _store(rid: str, refuse_page: int | None, seen: list[tuple[str, str, int]]) -> Any:
    pages, base = PAGES[rid], STORES.index(rid) * 1000

    def products(page: int) -> list[dict[str, Any]]:
        first = (page - 1) * 2
        n = max(0, min(2, pages * 2 - 1 - first)) if page <= pages else 0
        out = []
        for i in range(first, first + n):
            pid = base + i + 1
            out.append(
                {
                    "id": pid,
                    "handle": f"h{pid}",
                    "title": f"Cosrx Snail Essence {i}",
                    "vendor": "Cosrx",
                    "product_type": "Serum",
                    "tags": [],
                    "variants": [
                        {
                            "id": pid * 10,
                            "title": "Default Title",
                            "option1": "Default Title",
                            "sku": f"SKU-{i}",
                            "price": f"{20 + i}.00",
                            "compare_at_price": None,
                            "available": True,
                        }
                    ],
                }
            )
        return out

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/products.json":
            page = int(request.url.params.get("page", "1"))
            seen.append((rid, path, page))
            if refuse_page is not None and page >= refuse_page:
                return httpx.Response(429, headers={"Retry-After": "60"})
            return httpx.Response(200, json={"products": products(page)})
        seen.append((rid, path, 0))
        if path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS_SHOPIFY)
        if path.endswith(".js"):
            pid = int(path.removeprefix("/products/h").removesuffix(".js"))
            i = pid - base - 1
            body = {
                "id": pid,
                "variants": [{"id": pid * 10, "price": (20 + i) * 100, "barcode": GTINS[i]}],
            }
            return httpx.Response(200, content=json.dumps(body).encode())
        if path.startswith("/products/"):
            html = (
                '<script type="application/ld+json">{"@type":"Product","offers":'
                '{"@type":"Offer","price":"1.00","priceCurrency":"USD"}}</script>'
            )
            return httpx.Response(200, text=html, headers={"content-type": "text/html"})
        return httpx.Response(404)

    return handler


def _fleet(refuse: dict[str, int], seen: list[tuple[str, str, int]]) -> Any:
    handlers = {_host(rid): _store(rid, refuse.get(rid), seen) for rid in STORES}

    def route(request: httpx.Request) -> httpx.Response:
        response: httpx.Response = handlers[request.url.host](request)
        return response

    return lambda timeout_s=30.0: httpx.AsyncClient(
        transport=httpx.MockTransport(route), follow_redirects=True
    )


async def _no_sleep(_: float) -> None:
    return None


@pytest.fixture
def workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(collect_mod, "PAGE_LIMIT", 2)
    cfg = {
        "retailers": [
            {
                "id": rid,
                "name": rid.title(),
                "alias": f"Beauty store {chr(65 + i)}",
                "vertical": "skincare",
                "host": _host(rid),
            }
            for i, rid in enumerate(STORES)
        ]
    }
    (tmp_path / "retailers.yml").write_text(yaml.safe_dump(cfg))
    (tmp_path / "public.yml").write_text(Path("config/public.yml").read_text())
    return tmp_path


def _cfg(workdir: Path) -> RunConfig:
    return RunConfig(
        retailers=workdir / "retailers.yml",
        data=workdir / "data",
        aliases=workdir / "none.yml",
        public=workdir / "public.yml",
        history_out=workdir / "work" / "m.parquet",
        polite=PoliteConfig(delay_s=3.0, jitter_s=0.0),
        sleep=_no_sleep,
    )


def _run(
    workdir: Path, monkeypatch: pytest.MonkeyPatch, refuse: dict[str, int], at: datetime
) -> tuple[int, dict[str, Any], list[tuple[str, str, int]]]:
    seen: list[tuple[str, str, int]] = []
    monkeypatch.setattr(run_mod, "make_client", _fleet(refuse, seen))
    code = run(_cfg(workdir), now=at)
    return code, read_runs(workdir / "data")[-1], seen


def _stores(record: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["retailer_id"]: r for r in record["retailers"]}


def test_the_15_dec_shape_publishes_the_stores_that_answered(
    workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _run(workdir, monkeypatch, {}, T0)[0] == EXIT_OK  # 13 Dec: 11 of 11
    latest = workdir / "data" / "latest" / "comparison.csv"
    before = latest.read_bytes()

    code, record, seen = _run(workdir, monkeypatch, DEC_15, T0 + timedelta(hours=29))
    stores = _stores(record)
    # Not held: the six stores that answered are read and published.
    assert code == EXIT_PARTIAL
    assert record["status"] == "partial"
    assert record["edge"]["halted_reason"] is None
    read = {rid for rid, s in stores.items() if s["status"] == "ok"}
    assert read == set(STORES) - set(DEC_15)
    assert record["retailers_ok"] == 6
    assert record["retailers_total"] == 11
    assert all(s["currencies"] == ["USD"] for rid, s in stores.items() if rid in read)
    # A 429 is answered by stopping: each throttled store got exactly one 429, no retry.
    for rid, page in DEC_15.items():
        assert stores[rid]["reason"] == THROTTLED_STOP
        assert stores[rid]["retries"] == 0
        assert [p for r, path, p in seen if r == rid and path == "/products.json"] == list(
            range(1, page + 1)
        )
        assert not any(r == rid and path.startswith("/products/") for r, path, _ in seen)
    assert record["retries"] == 0
    # The latest files now hold this run's comparison, from the stores read in it only.
    assert latest.read_bytes() != before
    with latest.open() as fh:
        rows = list(csv.DictReader(fh))
    assert rows
    for row in rows:
        assert {rid for rid in STORES if row[f"{rid}_price_usd"]} <= read


def test_the_4_store_429_pattern_rests_those_stores_for_7_days(
    workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    day = timedelta(days=1)
    assert _run(workdir, monkeypatch, DEC_11, T0)[0] == EXIT_PARTIAL
    code, record, _ = _run(workdir, monkeypatch, DEC_11, T0 + day)
    assert code == EXIT_PARTIAL
    assert record["retailers_resting"] == []
    # Two runs in a row with a 429: the four rest 7 days from the second.
    until = T0 + day + timedelta(days=REST_DAYS)

    # The next run asks them nothing, even if they would answer now.
    code, record, seen = _run(workdir, monkeypatch, {}, T0 + 2 * day)
    assert code == EXIT_OK
    assert not {r for r, _, _ in seen} & set(DEC_11)
    assert [(r["retailer_id"], parse_iso(r["until"])) for r in record["retailers_resting"]] == [
        (rid, until) for rid in sorted(DEC_11)
    ]
    # The share is counted on the stores that are not resting: 7 of 7, so "ok".
    assert record["retailers_ok"] == record["retailers_total"] == 7
    assert record["status"] == "ok"
    assert set(_stores(record)) == set(STORES) - set(DEC_11)
    status = json.loads((workdir / "data" / "status.json").read_text())
    assert [r["retailer_id"] for r in status["last_run"]["retailers_resting"]] == sorted(DEC_11)

    # Shown as resting on the dashboard, and the share as 7 of 7.
    from crossprice.site import build

    html = build(
        workdir / "data", workdir / "retailers.yml", workdir / "public.yml", workdir / "site"
    ).read_text()
    assert "7 of 7 retailers read · 4 resting" in html
    assert html.count(f"resting until {until.day} {until:%b}") == 4

    # After the rest they are asked again; the count starts from zero.
    code, record, seen = _run(workdir, monkeypatch, {}, until + timedelta(minutes=1))
    assert code == EXIT_OK
    assert record["retailers_resting"] == []
    assert {r for r, _, _ in seen} >= set(DEC_11)
    assert record["retailers_ok"] == record["retailers_total"] == 11


def test_a_held_run_dates_the_prices_it_shows(
    workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from crossprice.site import build

    assert _run(workdir, monkeypatch, {}, T0)[0] == EXIT_OK
    every_catalog = dict.fromkeys(STORES, 1)
    code, record, _ = _run(workdir, monkeypatch, every_catalog, T0 + timedelta(hours=29))
    assert code == EXIT_HELD
    assert record["retailers_ok"] == 0
    html = build(
        workdir / "data", workdir / "retailers.yml", workdir / "public.yml", workdir / "site"
    ).read_text()
    # The table still shows the 13 Dec prices, so it says so and never calls them today's.
    assert "Where was each product cheapest on 13 Dec 2026?" in html
    assert "Where is each product cheapest today?" not in html
    assert "Prices from 2026-12-13 23:10 UTC" in html
    assert "These are the prices of the last good run, 2026-12-13 23:10 UTC, not today" in html
    assert "Changes today" not in html
    assert "What changed today" not in html
    assert "Changes on 13 Dec 2026" in html


# The committed request logs of 11 to 15 Dec.


def _fixture_runs() -> list[dict[str, Any]]:
    return [json.loads(line) for line in FIXTURE.read_text().splitlines() if line]


def test_fixture_is_the_0_of_11_record() -> None:
    runs = {r["run_id"]: r for r in _fixture_runs()}
    for rid in ("20261215T040441Z", "20261215T120524Z"):
        assert runs[rid]["status"] == "held"
        assert runs[rid]["retailers_ok"] == 0
    held = runs["20261215T120524Z"]["retailers"]
    halted = [s["retailer_id"] for s in held if s["reason"].startswith("run halted")]
    assert len(halted) == 11
    # Four stores were never asked anything: the halt came before their first request.
    assert sorted(s["retailer_id"] for s in held if not s["request_log"]) == [
        "dermsilk", "ohlolly", "onda-beauty", "thirteen-lune",
    ]  # fmt: skip


def test_rest_windows_from_the_committed_runs() -> None:
    runs = _fixture_runs()
    utc = parse_iso
    # cos-bar, credo-beauty, dermsilk and safe-chic: 429 on 11 Dec and at 00:51 on 12 Dec.
    # ayla-beauty: 429 in both runs of 15 Dec. soko-glam: only in the second.
    assert rest_windows(runs) == {
        "cos-bar": utc("2026-12-19T00:51:05Z"),
        "credo-beauty": utc("2026-12-19T00:51:05Z"),
        "dermsilk": utc("2026-12-19T00:51:05Z"),
        "safe-chic": utc("2026-12-19T00:51:05Z"),
        "ayla-beauty": utc("2026-12-22T12:05:24Z"),
    }
    assert set(resting(runs, utc("2026-12-16T07:43:00Z"))) == {
        "ayla-beauty", "cos-bar", "credo-beauty", "dermsilk", "safe-chic",
    }  # fmt: skip
    assert set(resting(runs, utc("2026-12-20T07:43:00Z"))) == {"ayla-beauty"}
    assert resting(runs, utc("2026-12-23T07:43:00Z")) == {}


def test_a_store_not_asked_keeps_its_count() -> None:
    def rec(at: str, log: list[list[Any]]) -> dict[str, Any]:
        return {"started_at": at, "retailers": [{"retailer_id": "x", "request_log": log}]}

    hit = [[0.1, "robots.txt", "200"], [3.0, "products.json", "429"]]
    clean = [[0.1, "robots.txt", "200"], [3.0, "products.json", "200"]]
    one = rec("2026-12-01T00:00:00Z", hit)
    assert rest_windows([one, rec("2026-12-02T00:00:00Z", []), rec("2026-12-03T00:00:00Z", hit)])
    assert not rest_windows(
        [one, rec("2026-12-02T00:00:00Z", clean), rec("2026-12-03T00:00:00Z", hit)]
    )
    assert not rest_windows([one, {"started_at": "2026-12-02T00:00:00Z", "status": "crashed"}])
