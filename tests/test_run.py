"""The daily run, end to end without the network: publish, leave a chain out, hold."""

from __future__ import annotations

import copy
import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from crossprice import guard
from crossprice.alert import needs_alert, render
from crossprice.outputs import read_runs
from crossprice.run import EXIT_CRASHED, EXIT_HELD, EXIT_OK, EXIT_PARTIAL, RunConfig, run
from tests.lists import CHAINS, GOODS, PUBLIC, T0, A, B, C, D, Goods, gtin, read, reader

DAY = timedelta(days=1)


def cfg(tmp_path: Path) -> RunConfig:
    return RunConfig(chains=CHAINS, public=PUBLIC, data=tmp_path / "data")


def last(tmp_path: Path) -> dict[str, Any]:
    return read_runs(tmp_path / "data")[-1]


def many(n: int, price: str = "3,00") -> Goods:
    return {
        100 + i: dict.fromkeys((A, B, C, D), (f"MARKA ŠAMPON {i} 250ML", price)) for i in range(n)
    }


def test_a_good_day_is_published(tmp_path: Path) -> None:
    assert run(cfg(tmp_path), T0, reader(GOODS)) == EXIT_OK
    data = tmp_path / "data"
    record = last(tmp_path)
    assert (record["status"], record["retailers_ok"], record["retailers_total"]) == ("ok", 4, 4)
    assert record["comparison"]["products_matched"] == 3
    assert record["changes_total"] == 0  # nothing to compare the first day with
    assert (data / "latest" / "comparison.csv").exists()
    held = (data / "latest" / "held.csv").read_text(encoding="utf-8")
    assert "shade" in held
    feed = json.loads((data / "public" / "feed.json").read_text())
    assert feed["comparison"]["products_matched"] == 3
    assert feed["totals"]["retailers"] == 4
    badge = json.loads((data / "badges" / "matched-products.json").read_text())
    assert badge["message"] == "3"


def test_the_second_day_lists_what_moved(tmp_path: Path) -> None:
    run(cfg(tmp_path), T0, reader(GOODS))
    goods = copy.deepcopy(GOODS)
    goods[1][D] = (goods[1][D][0], "2,49*")
    assert run(cfg(tmp_path), T0 + DAY, reader(goods)) == EXIT_OK
    path = tmp_path / "data" / "changes" / "2026" / "2026-12-29.csv"
    assert f'0{gtin(1)},"Shampoo, 950 ml",price_up,{D},1.99,2.49,25.1' in path.read_text()


def test_one_missing_chain_does_not_stop_the_day(tmp_path: Path) -> None:
    run(cfg(tmp_path), T0, reader(GOODS))
    code = run(cfg(tmp_path), T0 + DAY, reader(GOODS, {C: "StoreStopped: http 403"}))
    record = last(tmp_path)
    assert (code, record["status"], record["retailers_ok"]) == (EXIT_PARTIAL, "partial", 3)
    assert record["retailers_not_updated"][0]["reason"] == "StoreStopped: http 403"
    assert record["changes_total"] == 0  # its absence is no price move


def test_two_missing_chains_hold_the_day_and_keep_the_last_prices(tmp_path: Path) -> None:
    run(cfg(tmp_path), T0, reader(GOODS))
    path = tmp_path / "data" / "latest" / "comparison.csv"
    before = path.read_bytes()
    code = run(cfg(tmp_path), T0 + DAY, reader(GOODS, {B: "x", C: "y"}))
    assert code == EXIT_HELD
    assert last(tmp_path)["guard"]["holds"] == [{"key": "chains", "message": "2 of 4 chains read"}]
    assert path.read_bytes() == before
    status = json.loads((tmp_path / "data" / "status.json").read_text())
    assert (status["products_matched"], status["runs_held"]) == (3, 1)


def test_under_half_of_the_products_is_held(tmp_path: Path) -> None:
    run(cfg(tmp_path), T0, reader({**GOODS, **many(20)}))
    # Each chain still lists most of its rows, but under barcodes that nobody shares.
    lonely: Goods = {
        1000 * k + i: {c: (f"MARKA ŠAMPON {i} 250ML", "3,00")}
        for k, c in enumerate((A, B, C, D), 1)
        for i in range(20)
    }
    assert run(cfg(tmp_path), T0 + DAY, reader({**GOODS, **lonely})) == EXIT_HELD
    assert last(tmp_path)["guard"]["holds"][0]["key"] == "products"


def test_an_old_file_leaves_its_chain_out() -> None:
    fresh = read(A, GOODS, T0, timedelta(days=2, hours=23))
    old = read(A, GOODS, T0, timedelta(days=3, hours=1))
    assert guard.chain_problem(fresh, T0, None, {}) == ""
    assert guard.chain_problem(old, T0, None, {}) == "its newest file is 3 days old"


def test_a_file_that_lost_half_of_its_rows_leaves_its_chain_out() -> None:
    got = read(A, GOODS)
    assert guard.chain_problem(got, T0, got.stats.with_barcode * 2, {}) == ""
    assert "rows with a barcode" in guard.chain_problem(got, T0, 1000, {})


def test_prices_that_all_jump_are_a_changed_column_not_a_sale() -> None:
    today = read(A, many(120, "300,00"))
    before = {r.gtin14: 300 for r in today.rows if r.gtin14}
    assert "moved by a factor of 100.00" in guard.chain_problem(today, T0, None, before)
    same = read(A, many(120))
    assert guard.chain_problem(same, T0, None, before) == ""


def test_prices_in_another_unit_do_not_fit_the_other_chains() -> None:
    reads = {c: read(c, many(120)) for c in (A, B, C)}
    assert guard.against_others(reads) == {}
    reads[D] = read(D, many(120, "300,00"))
    assert list(guard.against_others(reads)) == [D]


def test_a_crash_is_recorded(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def broken(*_: object) -> list[Any]:
        raise RuntimeError("no network")

    assert run(cfg(tmp_path), T0, broken) == EXIT_CRASHED
    assert last(tmp_path)["error"] == "RuntimeError: no network"
    assert "no network" in capsys.readouterr().err


def test_when_an_issue_is_opened() -> None:
    missing = {"retailers_not_updated": [{"retailer_id": C, "status": "failed", "reason": "x"}]}
    other = {"retailers_not_updated": [{"retailer_id": B, "status": "failed", "reason": "x"}]}
    assert needs_alert(EXIT_HELD, {})
    assert needs_alert(EXIT_CRASHED, {})
    assert needs_alert(None, None)
    assert not needs_alert(EXIT_OK, {})
    assert not needs_alert(EXIT_PARTIAL, missing)  # the first time
    assert not needs_alert(EXIT_PARTIAL, missing, other)
    assert needs_alert(EXIT_PARTIAL, missing, missing)  # twice in a row


def test_the_text_of_an_issue(tmp_path: Path) -> None:
    run(cfg(tmp_path), T0, reader(GOODS, {B: "x", C: "http 403"}))
    text = render(EXIT_HELD, last(tmp_path), "https://github.example/run/1")
    assert "- chains read: 2 of 4" in text
    assert "- hold `chains`: 2 of 4 chains read" in text
    assert "- not updated `supermarket-c` (failed): http 403" in text
