"""The pass bar and the check sheet (D-022)."""

from __future__ import annotations

import csv
import gzip
from pathlib import Path

import pytest

from crossprice import checksheet
from crossprice.passbar import (
    DATE,
    MATCHERS,
    REASON,
    VERDICT,
    judge,
    lower_limit,
    main,
    rank_column,
    read_sheet,
    report,
    summary,
)

BARCODE = rank_column("barcode")


def sheet(verdicts: list[str], said: str = "same", start: int = 1) -> list[dict[str, str]]:
    return [
        {
            "pair": f"{said}{i}",
            "matcher_said": said,
            VERDICT: v,
            REASON: "",
            DATE: "2026-12-23" if v else "",
            BARCODE: str(i),
        }
        for i, v in enumerate(verdicts, start=start)
    ]


def test_lower_limit_is_the_exact_interval() -> None:
    # Published Clopper-Pearson values: 0 wrong of n gives 0.025 ** (1 / n).
    assert lower_limit(200, 200) == pytest.approx(0.025 ** (1 / 200), abs=1e-9)
    assert lower_limit(95, 100) == pytest.approx(0.8872, abs=1e-4)
    assert lower_limit(9, 10) == pytest.approx(0.5550, abs=1e-4)
    assert lower_limit(0, 10) == 0.0


@pytest.mark.parametrize(
    ("checked", "wrong", "passed"),
    [
        (199, 0, False),  # too few pairs, however good
        (200, 3, True),
        (200, 4, False),  # 98.0% right, but the lower limit is 94.96%
        (300, 6, True),
        (300, 7, False),  # 97.7% right
    ],
)
def test_the_bar(checked: int, wrong: int, passed: bool) -> None:
    rows = sheet(["same"] * (checked - wrong) + ["not the same"] * wrong)
    assert judge(rows, "barcode")["passed"] is passed


def test_unsure_counts_as_wrong() -> None:
    result = judge(sheet(["same"] * 196 + ["unsure"] * 4), "barcode")
    assert (result["checked"], result["right"], result["unsure"]) == (200, 196, 4)
    assert not result["passed"]


def test_pairs_after_a_gap_do_not_count() -> None:
    rows = sheet(["same"] * 150 + [""] + ["same"] * 100)
    assert judge(rows, "barcode")["checked"] == 150


def test_each_matcher_is_judged_alone_and_close_calls_apart() -> None:
    rows = sheet(["same"] * 250) + sheet(["same", "not the same", ""], said="not compared")
    result = report(rows)
    assert result["matchers"]["barcode"]["passed"]
    assert result["matchers"]["barcode"]["refused_checked"] == 2
    assert result["matchers"]["barcode"]["refused_but_same"] == 1
    assert not result["matchers"]["name"]["passed"]
    assert not result["passed"]
    assert summary(result).startswith("not passed yet: ")
    assert "name 0 of 200 pairs" in summary(result)


def write(path: Path, rows: list[dict[str, str]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return path


def test_a_sheet_with_another_word_or_no_date_is_refused(tmp_path: Path) -> None:
    ok = write(tmp_path / "ok.csv", sheet(["Same ", "NOT the same", ""]))
    assert [r[VERDICT] for r in read_sheet(ok)] == ["same", "not the same", ""]
    with pytest.raises(ValueError, match="line 2"):
        read_sheet(write(tmp_path / "bad.csv", sheet(["yes"])))
    undated = [{**sheet(["same"])[0], DATE: ""}]
    with pytest.raises(ValueError, match="isoformat"):
        read_sheet(write(tmp_path / "undated.csv", undated))
    twice = sheet(["same"]) * 2
    with pytest.raises(ValueError, match="twice"):
        read_sheet(write(tmp_path / "twice.csv", twice))


# Two audio catalogs of the recon file format; names as real shops write them.
CATALOG = [
    # product, title, option, sku at store a, sku at store b, price
    (1, "Sennheiser HD 600 Headphones", "", "508824", "508824", "29995"),
    (2, "Focal Clear Mg Headphones", "", "FCMG", "FCLEARMG1", "159900"),
    (3, "Sennheiser HD 650 Headphones", "", "508825", "", "34995"),
    (4, "Meze 109 Pro Headphones", "", "M109P", "", "79900"),
    (5, "HIFIMAN Ananda Headphones", "", "", "", "39900"),
]


@pytest.fixture
def sources(tmp_path: Path) -> Path:
    header = (
        "product_id,variant_id,handle,vendor,product_type,title,variant_title,"
        "option1,option2,option3,sku,price_cents,compare_at_cents,available"
    )
    for store in "ab":
        lines = [header]
        for pid, title, option, sku_a, sku_b, price in CATALOG:
            name = title if store == "a" else title.replace("Ananda", "Ananda Nano")
            brand = title.split()[0]
            sku = sku_a if store == "a" else sku_b
            lines.append(
                f"{pid},{pid}0,h{pid},{brand},Audio,{name},{option},{option},,,{sku},{price},,True"
            )
        (tmp_path / f"{store}.csv.gz").write_bytes(gzip.compress("\n".join(lines).encode()))
    (tmp_path / "sources.yml").write_text(
        "groups:\n- category: audio\n  sources:\n"
        "  - {kind: catalog, id: a, host: a.test, path: a.csv.gz}\n"
        "  - {kind: catalog, id: b, host: b.test, path: b.csv.gz}\n"
    )
    return tmp_path / "sources.yml"


def test_the_sheet_holds_proposals_and_close_calls(sources: Path, tmp_path: Path) -> None:
    out = tmp_path / "private" / "sheet.csv"
    assert checksheet.main(["--sources", str(sources), "--out", str(out)]) == 0
    with out.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    said = {r["name_a"]: r["matcher_said"] for r in rows}
    assert said["Focal Clear Mg Headphones"] == "same"
    assert said["HIFIMAN Ananda Headphones"] == "not compared"  # against Ananda Nano
    hd600 = next(r for r in rows if r["name_a"] == "Sennheiser HD 600 Headphones")
    assert hd600["matcher"] == "part number"  # as in the daily run, never also a name match
    assert hd600["link_b"] == "https://b.test/products/h1?variant=10"
    assert all(r[c] == "" for r in rows for c in (VERDICT, REASON, DATE))
    # The order of each matcher has no gap when the sheet is read from the top.
    for m in MATCHERS:
        for word in ("same", "not compared"):
            order = [int(r[rank_column(m)]) for r in rows if r[rank_column(m)]
                     and r["matcher_said"] == word]  # fmt: skip
            assert sorted(order) == list(range(1, len(order) + 1))
    first = out.read_bytes()
    checksheet.main(["--sources", str(sources), "--out", str(out)])
    assert out.read_bytes() == first  # a fixed seed

    # A filled sheet is never drawn over.
    rows[0] |= {VERDICT: "same", DATE: "2026-12-23"}
    write(out, rows)
    with pytest.raises(SystemExit, match="already has verdicts"):
        checksheet.main(["--sources", str(sources), "--out", str(out)])
    result = tmp_path / "checked.json"
    assert main([str(out), "--out", str(result)]) == 1
    assert "a.test" not in result.read_text()
    assert "Sennheiser" not in result.read_text()
