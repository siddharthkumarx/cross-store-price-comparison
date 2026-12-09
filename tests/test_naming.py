"""Public names: store aliases (config/retailers.yml) and generic product names."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from crossprice.naming import FALLBACK, generic_name, product_type, size
from crossprice.retailers import assign_aliases, check_aliases, letter, load_retailers
from crossprice.sources import Entry, load_current, retailers_yml

ROOT = Path(__file__).resolve().parents[1]


def test_config_aliases_are_category_and_letter_in_config_order() -> None:
    retailers = load_retailers(ROOT / "config" / "retailers.yml")
    assert [r.alias for r in retailers] == [
        f"Beauty store {letter(i)}" for i in range(len(retailers))
    ]


def test_letters_run_past_z() -> None:
    assert [letter(i) for i in (0, 1, 25, 26, 27, 51, 52)] == [
        "A",
        "B",
        "Z",
        "AA",
        "AB",
        "AZ",
        "BA",
    ]


def test_a_store_keeps_its_alias_and_a_removed_letter_is_never_reused() -> None:
    first, retired = assign_aliases([("a", "skincare"), ("b", "skincare"), ("c", "skincare")], {})
    assert first == {"a": "Beauty store A", "b": "Beauty store B", "c": "Beauty store C"}
    assert retired == []
    # b is removed, d and a0 are new: a0 sorts before a but takes the next free letter.
    second, retired = assign_aliases(
        [("a0", "skincare"), ("a", "skincare"), ("c", "skincare"), ("d", "skincare")], first
    )
    assert second == {
        "a0": "Beauty store D",
        "a": "Beauty store A",
        "c": "Beauty store C",
        "d": "Beauty store E",
    }
    assert retired == ["Beauty store B"]
    # b comes back: it is a new store now and never gets its old letter again.
    third, retired = assign_aliases(
        [*((k, "skincare") for k in second), ("b", "skincare")], second, retired
    )
    assert third["b"] == "Beauty store F"
    assert retired == ["Beauty store B"]


def test_each_category_counts_its_own_letters() -> None:
    out, _ = assign_aliases([("x", "skincare"), ("y", "coffee-equipment"), ("z", "skincare")], {})
    assert out == {"x": "Beauty store A", "y": "Coffee equipment store A", "z": "Beauty store B"}


@pytest.mark.parametrize(
    ("raw", "problem"),
    [
        ({"retailers": [{"id": "a"}]}, "not 'Category store X'"),
        ({"retailers": [{"id": "a", "alias": "Ayla Beauty"}]}, "not 'Category store X'"),
        (
            {
                "retailers": [
                    {"id": "a", "alias": "Beauty store A"},
                    {"id": "b", "alias": "Beauty store A"},
                ]
            },
            "taken or retired",
        ),
        (
            {
                "retailers": [{"id": "a", "alias": "Beauty store B"}],
                "retired_aliases": ["Beauty store B"],
            },
            "taken or retired",
        ),
    ],
)
def test_config_without_a_proper_alias_is_refused(raw: dict[str, object], problem: str) -> None:
    with pytest.raises(ValueError, match=problem):
        check_aliases(raw)


def test_generated_config_keeps_aliases_from_the_current_file(tmp_path: Path) -> None:
    def entry(sid: str) -> Entry:
        e = Entry(sid, sid.title(), "skincare", f"{sid}.example", host=f"{sid}.example")
        e.latest = {"passed": True}
        return e

    current = tmp_path / "retailers.yml"
    current.write_text(retailers_yml({k: entry(k) for k in ("b", "c")}, "skincare", {}))
    later = yaml.safe_load(
        retailers_yml({k: entry(k) for k in ("a", "c")}, "skincare", {}, load_current(current))
    )
    assert [(r["id"], r["alias"]) for r in later["retailers"]] == [
        ("a", "Beauty store C"),
        ("c", "Beauty store B"),
    ]
    assert later["retired_aliases"] == ["Beauty store A"]


@pytest.mark.parametrize(
    ("brand", "product", "expected"),
    [
        # The owner's case: brand and line name dropped, type and size kept.
        (
            "Macrene Actives",
            "Macrene Actives Chria High Performance Tinted Lip Filler - 15ml",
            "Tinted lip filler, 15 ml",
        ),
        # All capitals, size in ounces only.
        ("T3", "T3 SINGLEPASS STYLEMAX FLAT IRON SERUM - 1.7 OZ", "Serum, 1.7 oz"),
        # Metric beats ounces, the size in the title when the option is a shade.
        ("Kosas", "Kosas Revealer Concealer (0.2 oz / 6 ml) - Tone 03 W", "Concealer, 6 ml"),
        # A shade made of plain words is kept, lower case; a named shade is not.
        ("Brand", "Lipstick Crayon - Pink Nude", "Lipstick crayon, pink nude"),
        ("Brand", "Lip Cheat - Pillow Talk Deep", FALLBACK),
        # The brand in the middle of the title, accents, a multi-pack.
        (
            "Augustinus Bader",
            "The Eye Patches by Augustinus Bader (6 Count)",
            "Eye patches, 6 count",
        ),
        ("Brand", "Crème Riche Hydratante 2 x 15ml", "Cream, 2 x 15 ml"),
        # SPF names a sunscreen, or rides along with another type.
        ("Brand", "Daily Moisturizer SPF 30 - 1.7 fl oz", "Moisturizer SPF 30, 1.7 oz"),
        ("Brand", "Unseen SPF 40", "Sunscreen SPF 40"),
        # Nothing recognisable: the fallback, with the size when there is one.
        ("Brand", "Eladaria - 75 ml", f"{FALLBACK}, 75 ml"),
        ("Brand", "", FALLBACK),
        ("Brand", "Brand", FALLBACK),
        # "Default Title" and the like are not options.
        ("Brand", "Night Cream - Default Title", "Night cream"),
        # A brand named like a type keeps only the bare noun.
        ("Makeup Eraser", "Makeup Eraser Original Pink", "Eraser"),
        # A set, with pieces.
        ("Brand", "Mini Travel Set - 2 piece set", "Travel set, 2 pieces"),
    ],
)
def test_generic_name(brand: str, product: str, expected: str) -> None:
    assert generic_name(product, brand) == expected


def test_an_option_naming_a_brand_or_store_is_left_out() -> None:
    assert generic_name("Lip Oil - Black", "Brand", avoid=["Black"]) == "Lip oil"
    assert generic_name("Lip Oil - Rose", "Brand", avoid=["Glow Recipe"]) == "Lip oil, rose"


def test_type_comes_from_the_vocabulary_only() -> None:
    # No word of the title outside the vocabulary reaches the type.
    assert product_type("Fantastic Face Wash Exfoliating Gel Cleanser", "Brand") == (
        "Exfoliating gel cleanser"
    )
    assert product_type("Wavy Baby", "") == FALLBACK


def test_size_units() -> None:
    assert size("4 oz / 120 ml") == "120 ml"
    assert size("8.5 FL. OZ.") == "8.5 oz"
    assert size("Pack of 3 - 3 pk") == "pack of 3"
    assert size("1,5 l") == "1.5 l"
    assert size("no size here") == ""
