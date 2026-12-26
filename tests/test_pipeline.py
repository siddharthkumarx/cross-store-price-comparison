"""End to end: three fake retailers through collect, match, compare, store and outputs."""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml

import crossprice.polite as polite_mod
import crossprice.run as run_mod
from crossprice.outputs import last_published
from crossprice.polite import PoliteConfig
from crossprice.run import (
    EXIT_HELD,
    EXIT_OK,
    EXIT_PARTIAL,
    NOTHING_COMPARED,
    NOTHING_READ,
    RunConfig,
    run,
)
from tests.fakes import ROBOTS_SHOPIFY

T0 = datetime(2026, 11, 20, 7, 43, tzinfo=UTC)
G1, G2, G3 = "614141000036", "4006381333931", "00000096385074"

# retailer -> list of (product id, title, vendor, sku, price, barcode, available)
CATALOGS: dict[str, list[tuple[int, str, str, str, str, str, bool]]] = {
    "alpha.example": [
        (101, "Encore ESP Grinder", "Baratza", "1ZB-ESP", "169.95", G1, True),
        (102, "V60 Dripper 02 Ceramic", "Hario", "VDC-02W", "26.00", G2, True),
        (103, "Stagg EKG Kettle", "Fellow", "1150", "165.00", "", True),
    ],
    "beta.example": [
        (201, "Baratza Encore ESP", "Baratza", "ESP-BLK", "179.95", G1, True),
        (202, "Hario V60 Ceramic Dripper 02", "Hario USA", "HAR-9", "28.00", G2, False),
        (203, "Stagg EKG Electric Kettle", "Fellow", "1150", "159.00", "", True),
    ],
    "gamma.example": [
        (301, "Encore ESP", "BARATZA", "x", "169.95", G1, True),
        (302, "Opus Grinder", "Fellow", "OPUS-1", "195.00", G3, True),
    ],
}


def shop(host: str, prices: dict[int, str]) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        items = CATALOGS[host]
        if path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS_SHOPIFY)
        if path == "/products.json":
            page = int(request.url.params.get("page", "1"))
            products = [
                {
                    "id": pid,
                    "handle": f"h{pid}",
                    "title": title,
                    "vendor": vendor,
                    "product_type": "Coffee",
                    "tags": [],
                    "body_html": "<p>never stored</p>",
                    "variants": [
                        {
                            "id": pid * 10,
                            "title": "Default Title",
                            "option1": "Default Title",
                            "sku": sku,
                            "price": prices.get(pid, price),
                            "compare_at_price": None,
                            "available": avail,
                        }
                    ],
                }
                for pid, title, vendor, sku, price, _, avail in items
            ]
            return httpx.Response(200, json={"products": products if page == 1 else []})
        if path.endswith(".js"):
            pid = int(path.removeprefix("/products/h").removesuffix(".js"))
            (item,) = [i for i in items if i[0] == pid]
            body = {
                "id": pid,
                "variants": [
                    {"id": pid * 10, "price": round(float(prices.get(pid, item[4])) * 100),
                     "barcode": item[5]}
                ],
            }  # fmt: skip
            return httpx.Response(
                200, content=json.dumps(body).encode(), headers={"content-type": "text/javascript"}
            )
        if path.startswith("/products/"):
            html = (
                '<script type="application/ld+json">{"@type":"Product","offers":'
                '{"@type":"Offer","price":"1.00","priceCurrency":"USD"}}</script>'
            )
            return httpx.Response(200, text=html, headers={"content-type": "text/html"})
        return httpx.Response(404)

    return handler


@pytest.fixture
def workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    cfg = {
        "retailers": [
            {
                "id": h.split(".")[0],
                "name": h.split(".")[0].title(),
                "alias": f"Coffee store {chr(65 + i)}",
                "vertical": "coffee",
                "host": h,
            }
            for i, h in enumerate(CATALOGS)
        ]
    }
    (tmp_path / "retailers.yml").write_text(yaml.safe_dump(cfg))
    (tmp_path / "public.yml").write_text(Path("config/public.yml").read_text())
    return tmp_path


def _client_for(prices: dict[str, dict[int, str]]) -> Any:
    handlers = {h: shop(h, prices.get(h, {})) for h in CATALOGS}

    def route(request: httpx.Request) -> httpx.Response:
        response: httpx.Response = handlers[request.url.host](request)
        return response

    return lambda timeout_s=30.0: httpx.AsyncClient(
        transport=httpx.MockTransport(route), follow_redirects=True
    )


async def _no_sleep(_: float) -> None:
    return None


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


def test_two_runs_end_to_end(workdir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run_mod, "make_client", _client_for({}))
    assert run(_cfg(workdir), now=T0) == EXIT_OK
    data = workdir / "data"
    with (data / "latest" / "comparison.csv").open() as fh:
        rows = list(csv.DictReader(fh))
    by_key = {r["product_key"]: r for r in rows}
    # Encore ESP is at 3 retailers by GTIN; the V60 at 2 (beta out of stock).
    encore = by_key["00614141000036"]
    assert encore["retailers"] == "3"
    assert encore["lowest_price_usd"] == "169.95"
    assert encore["lowest_price_retailers"] == "alpha gamma"
    assert encore["spread_pct"] == "5.9"
    v60 = by_key["04006381333931"]
    assert v60["retailers_in_stock"] == "1"
    assert v60["spread_pct"] == ""
    assert "Opus" not in json.dumps(rows)  # only one retailer sells it
    # First run: no thresholds yet, so the kettle (no GTIN) is only a possible match.
    with (data / "latest" / "possible_matches.csv").open() as fh:
        assert any("Kettle" in r["product_a"] for r in csv.DictReader(fh))
    record = json.loads((data / "runs.jsonl").read_text().splitlines()[-1])
    assert record["status"] == "ok"
    assert record["comparison"]["products_matched"] == 2
    assert "never stored" not in (data / "latest" / "offers.csv").read_text()
    feed = json.loads((data / "public" / "feed.json").read_text())
    assert feed["schema"] == "steadydata.feed/v1"
    assert feed["comparison"]["products_matched"] == 2
    assert {c["id"] for c in feed["checks"]} >= {"currency", "matching_precision"}
    badge = json.loads((data / "badges" / "matched-products.json").read_text())
    assert badge["message"] == "2"
    assert (data / "gtin" / "cache.csv").read_text().count("\n") > 5

    # Second run: beta cuts the Encore below the others.
    monkeypatch.setattr(run_mod, "make_client", _client_for({"beta.example": {201: "159.95"}}))
    assert run(_cfg(workdir), now=T0 + timedelta(days=1)) == EXIT_OK
    day2 = data / "changes" / "2026" / "2026-11-21.csv"
    with day2.open() as fh:
        events = {(e["event"], e["retailer_id"]) for e in csv.DictReader(fh)}
    assert ("price_down", "beta") in events
    assert ("new_lowest", "beta") in events
    status = json.loads((data / "status.json").read_text())
    assert status["runs_good"] == 2


def test_dashboard_builds_from_run_files(workdir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from crossprice.site import build

    monkeypatch.setattr(run_mod, "make_client", _client_for({}))
    run(_cfg(workdir), now=T0)
    monkeypatch.setattr(run_mod, "make_client", _client_for({"beta.example": {201: "159.95"}}))
    run(_cfg(workdir), now=T0 + timedelta(days=1))
    index = build(
        workdir / "data", workdir / "retailers.yml", workdir / "public.yml", workdir / "site"
    )
    html = index.read_text()
    assert "Where is each product cheapest today?" in html
    assert "Built from public data" in html
    # Stores by alias, products by a generic name: no store name, host, link or brand.
    assert "Coffee store A" in html
    for word in ("Alpha", "alpha.example", "/products/", "Baratza", "Encore"):
        assert word not in html
    assert "https://steadydata.co/contact/" in html
    assert '<script src="http' not in html  # no external scripts
    # Name matches not measured: the tile says how products are matched, never an empty dash.
    assert '<div class="label">Matched by</div><div class="value">Barcode</div>' in html
    assert '<div class="value">\u2013</div>' not in html
    assert (workdir / "site" / "assets" / "fonts" / "plus-jakarta-sans-400.woff2").exists()
    assert (workdir / "site" / "data" / "comparison.csv").exists()
    # The SteadyData icon set and theme colour, as on steadydata.co.
    assert '<meta name="theme-color" content="#FFFFFF">' in html
    assert '<link rel="manifest" href="assets/site.webmanifest">' in html
    for name in ("favicon.ico", "icon.svg", "apple-touch-icon.png", "site.webmanifest"):
        assert (workdir / "site" / "assets" / name).exists()
    for word in ("overpriced", "MAP violation", "too expensive"):
        assert word.lower() not in html.lower()
    assert '/LICENSE">PolyForm Noncommercial 1.0.0</a>' in html
    assert '/LICENSE-DATA.md">CC BY-NC 4.0</a>' in html


def test_manual_check_sample_is_drawn_from_the_run(
    workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from crossprice.precision_sample import draw

    monkeypatch.setattr(run_mod, "make_client", _client_for({}))
    run(_cfg(workdir), now=T0)
    run_id, pairs = draw(workdir / "data", n=10)
    assert run_id == "20261120T074300Z"
    assert len(pairs) == 2
    assert {p["retailer_a"] for p in pairs} == {"alpha"}
    assert all(p["title_a"] and p["title_b"] and p["verdict"] == "" for p in pairs)
    assert draw(workdir / "data", n=10)[1] == pairs


# INC-007: a store that answers 429 is refused alone; a probe phase cut short by 429s
# keeps the catalogs; a run that read no store keeps the last good files.


def _refusing(prices: dict[str, dict[int, str]], refuse: Any) -> Any:
    """The fake stores of _client_for, answering 429 wherever refuse(request) is true."""
    handlers = {h: shop(h, prices.get(h, {})) for h in CATALOGS}

    def route(request: httpx.Request) -> httpx.Response:
        if refuse(request):
            return httpx.Response(429, headers={"Retry-After": "5"})
        response: httpx.Response = handlers[request.url.host](request)
        return response

    return lambda timeout_s=30.0: httpx.AsyncClient(
        transport=httpx.MockTransport(route), follow_redirects=True
    )


def _last_record(workdir: Path) -> dict[str, Any]:
    record: dict[str, Any] = json.loads(
        (workdir / "data" / "runs.jsonl").read_text().splitlines()[-1]
    )
    return record


def _by_retailer(record: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["retailer_id"]: r for r in record["retailers"]}


def test_a_store_refusing_its_catalog_fails_alone(
    workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(request: httpx.Request) -> bool:
        return request.url.host == "gamma.example" and request.url.path == "/products.json"

    monkeypatch.setattr(run_mod, "make_client", _refusing({}, refuse))
    assert run(_cfg(workdir), now=T0) == EXIT_PARTIAL
    record = _last_record(workdir)
    stores = _by_retailer(record)
    assert stores["gamma"]["status"] == "failed"
    # A 429 means slow down: gamma is not asked again in this run (INC-008, D-021).
    assert stores["gamma"]["reason"] == polite_mod.THROTTLED_STOP
    assert stores["gamma"]["retries"] == 0
    assert [k for _, k, _ in stores["gamma"]["request_log"]] == ["robots.txt", "products.json"]
    assert stores["alpha"]["status"] == stores["beta"]["status"] == "ok"
    # One store's limit is not the run's: no pause, no slower pace, no halt.
    assert record["edge"]["halted_reason"] is None
    assert record["edge"]["final_interval_s"] == 3.0
    assert record["edge"]["cooldown_s"] == 0.0


@pytest.mark.parametrize("halt", [False, True])
def test_refused_probes_keep_complete_catalogs(
    workdir: Path, monkeypatch: pytest.MonkeyPatch, halt: bool
) -> None:
    if halt:  # three refusing stores are enough to halt here (five in the real run)
        monkeypatch.setattr(polite_mod, "RUNNER_REFUSED_HOSTS", 3)

    def refuse(request: httpx.Request) -> bool:
        return request.url.path.endswith(".js")

    monkeypatch.setattr(run_mod, "make_client", _refusing({}, refuse))
    assert run(_cfg(workdir), now=T0) == EXIT_OK
    record = _last_record(workdir)
    stores = _by_retailer(record)
    assert {s["status"] for s in stores.values()} == {"ok"}
    assert all(s["currencies"] == ["USD"] for s in stores.values())
    assert all(s["probes_stopped"] for s in stores.values())
    if halt:
        assert record["edge"]["halted_reason"].startswith(polite_mod.RUNNER_REFUSED_HALT)
    else:
        assert record["edge"]["halted_reason"] is None
    # Every catalog row is kept; only the barcodes those probes would have read wait.
    with (workdir / "data" / "latest" / "offers.csv").open() as fh:
        assert len(list(csv.DictReader(fh))) == 8


def test_a_run_that_reads_no_store_is_held_and_keeps_the_last_good_files(
    workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run_mod, "make_client", _client_for({}))
    assert run(_cfg(workdir), now=T0) == EXIT_OK
    latest = workdir / "data" / "latest"
    kept = {f.name: f.read_bytes() for f in latest.iterdir()}
    assert len(list(csv.DictReader(io.StringIO(kept["comparison.csv"].decode())))) == 2

    def refuse(request: httpx.Request) -> bool:
        return request.url.path == "/products.json"

    monkeypatch.setattr(run_mod, "make_client", _refusing({}, refuse))
    for day in (1, 2):  # a second such run is held too: never accepted as a repeat
        assert run(_cfg(workdir), now=T0 + timedelta(days=day)) == EXIT_HELD
        record = _last_record(workdir)
        assert record["status"] == "held"
        assert NOTHING_READ in record["guard"]["keys"]
        assert {f.name: f.read_bytes() for f in latest.iterdir()} == kept


def test_a_run_that_compares_nothing_is_held_and_keeps_the_last_good_files(
    workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One store answers, the others refuse: no product at two stores (INC-010)."""
    monkeypatch.setattr(run_mod, "make_client", _client_for({}))
    assert run(_cfg(workdir), now=T0) == EXIT_OK
    latest = workdir / "data" / "latest"
    kept = {f.name: f.read_bytes() for f in latest.iterdir()}

    def refuse(request: httpx.Request) -> bool:
        return request.url.path == "/products.json" and request.url.host != "alpha.example"

    monkeypatch.setattr(run_mod, "make_client", _refusing({}, refuse))
    for day in (1, 2):  # a second such run is held too: never accepted as a repeat
        assert run(_cfg(workdir), now=T0 + timedelta(days=day)) == EXIT_HELD
        record = _last_record(workdir)
        assert record["status"] == "held"
        assert record["retailers_ok"] == 1
        assert NOTHING_COMPARED in record["guard"]["keys"]
        assert {f.name: f.read_bytes() for f in latest.iterdir()} == kept


def test_the_prices_shown_are_of_the_last_run_that_compared_a_product() -> None:
    def rec(run_id: str, status: str, matched: int) -> dict[str, object]:
        return {"run_id": run_id, "status": status, "comparison": {"products_matched": matched}}

    full, empty, held = rec("1", "partial", 51), rec("2", "partial", 0), rec("3", "held", 0)
    assert last_published([full, held, empty]) is full
    assert last_published([empty]) is empty  # nothing compared yet: the newest good run
    assert last_published([held]) is None


def test_barcode_pairs_with_other_names_are_listed_apart_without_a_price(
    workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from crossprice.site import build

    g4, g5 = "036000291452", "5901234123457"
    monkeypatch.setitem(
        CATALOGS,
        "alpha.example",
        [
            *CATALOGS["alpha.example"],
            (104, "Repair Milky Cream 50 ml", "Acme", "", "24.00", g4, True),
            (105, "Soothing Gel", "Acme", "", "41.00", g5, True),
        ],
    )
    monkeypatch.setitem(
        CATALOGS,
        "beta.example",
        [
            *CATALOGS["beta.example"],
            (204, "Repair Intensive Cream", "Acme", "", "31.00", g4, True),
            (205, "Soothing Gel 120 ml", "Acme", "", "47.00", g5, True),
        ],
    )
    monkeypatch.setattr(run_mod, "make_client", _client_for({}))
    assert run(_cfg(workdir), now=T0) == EXIT_OK
    latest = workdir / "data" / "latest"
    assert "Cream" not in (latest / "comparison.csv").read_text()
    assert "Soothing" not in (latest / "comparison.csv").read_text()
    text = (latest / "held.csv").read_text()
    held = {r["product_a"]: r for r in csv.DictReader(io.StringIO(text))}
    assert held["Repair Milky Cream 50 ml"]["status"] == "conflict"
    assert held["Soothing Gel"]["status"] == "size not stated"
    assert held["Soothing Gel"]["store_a"] == "Coffee store A"  # by alias, not by name
    for word in ("price", "alpha", "http", "24.00", "41.00"):
        assert word not in text
    record = json.loads((workdir / "data" / "runs.jsonl").read_text().splitlines()[-1])
    assert record["comparison"]["held"] == {"conflict": 1, "size_not_stated": 1}
    assert record["comparison"]["products_matched"] == 2

    html = build(
        workdir / "data", workdir / "retailers.yml", workdir / "public.yml", workdir / "site"
    ).read_text()
    section = html.split("Same barcode, size not stated")[1].split("</table>")[0]
    assert "Gel" in section
    assert "only one name states 120 ml" in section
    assert "$" not in section


def test_a_held_pair_is_still_probed_as_a_compared_one() -> None:
    """The daily read does not change with the name check (D-022): a stale barcode of a
    held pair is refreshed before older ones, as when the pair was compared."""
    from crossprice.gtincache import GtinCache
    from crossprice.match import Thresholds
    from crossprice.run import probe_plan
    from tests.test_match import row

    g, day = "04006381333931", T0.date()
    cache = GtinCache()
    for store, pid, gtin, age in (("a", 1, g, 8), ("a", 4, G3, 30), ("b", 2, g, 8)):
        cache.update(store, pid, {pid * 10: gtin}, "js", day - timedelta(days=age))
    plans = []
    for other in ("Repair Milky Cream", "Repair Intensive Cream"):
        rows = {
            "a": [row("a", 10, "Repair Milky Cream", gtin14=g), row("a", 40, "Hand Soap")],
            "b": [row("b", 20, other, gtin14=g)],
        }
        plans.append(probe_plan(rows, {}, Thresholds(), cache, day, 1))
    assert plans == [{"a": [1], "b": [2]}] * 2
