<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/hero-still.svg">
    <img src="assets/hero.svg" width="820" alt="Same product, different price: Shampoo, 950 ml costs €1.99 at one chain and €5.50 at another (176.4% apart) on 2027-01-01. 5,548 products compared across four store chains in that run.">
  </picture>
</p>

# Cross-store price comparison: one product, four store chains, once a day

**The same beauty, personal care and household products at four store chains in Croatia, each sold by at least two of them, matched by barcode and compared once a day: who is cheapest and how far the prices are apart. 5,548 products in the run of 2027-01-01; on 2,253 of them the dearest chain asked at least 10% more than the cheapest.**

Not every price file was of that day: Drugstore A's of 31 Dec 2026 and Hypermarket D's of 31 Dec 2026.

[![last run](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/siddharthkumarx/cross-store-price-comparison/main/data/badges/last-run.json)](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/workflows/daily.yml)
[![days running](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/siddharthkumarx/cross-store-price-comparison/main/data/badges/days-running.json)](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/status.json)
[![matched products](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/siddharthkumarx/cross-store-price-comparison/main/data/badges/matched-products.json)](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/latest/comparison.csv)
[![CI](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/workflows/ci.yml/badge.svg)](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/workflows/ci.yml)

**[Open the live page](https://compare.steadydata.co/)** · **[Download the comparison of 2027-01-01 (CSV)](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/latest/comparison.csv)** · [Change log](https://github.com/siddharthkumarx/cross-store-price-comparison/tree/main/data/changes) · [Run feed (JSON)](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/public/feed.json)

Your own report would use your products and your competitors, in your country. This repository shows the method in public with four chains in Croatia, because the law there makes traders publish their retail prices as a file and lets software collect them ([Official Gazette of Croatia 132/2026](https://narodne-novine.nn.hr/clanci/sluzbeni/2026_11_132_1584.html)).

## What does a daily cross-store price comparison give you?

One row per product that two chains or more sell: every chain's price in euro, whether it is a sale price, the cheapest chain and the gap between the highest and the lowest price. Real rows from the run of 2027-01-01 ([run log](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/runs/53110884505)):

| product | Drugstore A | Drugstore B | Supermarket C | Hypermarket D | gap |
|---|---:|---:|---:|---:|---:|
| Shampoo, 950 ml | €5.50 | €4.70 | €5.29 | **€1.99** (sale) | 176.4% |
| Toothpaste, 75 ml | €3.85 | €3.25 | €4.29 | **€1.59** (sale) | 169.8% |
| Dishwasher tablets, 67 pieces | €25.90 | **€12.50** (sale) | €23.99 | €26.99 | 115.9% |
| Household cleaner, 750 ml | €3.20 | €2.95 | €2.89 | **€1.59** (sale) | 101.3% |
| Sanitary pads, 20 pieces | €3.45 | €2.99 | €3.25 | **€1.89** (sale) | 82.5% |
| Hair dye, shade 7 | €8.10 | €6.95 | €7.99 | **€4.49** (sale) | 80.4% |

Bold is the lowest price; "sale" is the mark in the chain's own file.

### What moved between 2026-12-31 and 2027-01-01

14 prices went down, 618 prices went up, 4 products have a new cheapest chain.

Drugstore B marked 2,485 products as a sale in its file of 31 Dec 2026 and 1,501 in that of 1 Jan 2027: when a sale ends, the price goes up again.

Supermarket C marked 2,237 products as a sale in its file of 31 Dec 2026 and 1,075 in that of 1 Jan 2027: when a sale ends, the price goes up again.

Drugstore A and Hypermarket D had published no new price files since then, so no move can show.

| product | chain | products | price |
|---|---|---:|---|
| Hair dye | Drugstore B | 38 | up 11.2% to 23.6% |
| Lipstick | Drugstore B | 31 | up 11.0% to 42.9% |
| Shampoo | Drugstore B | 31 | up 11.8% to 52.2% |
| Nail polish | Drugstore B | 26 | up 11.1% to 25.0% |
| Lip liner | Drugstore B | 25 | up 10.7% to 42.9% |
| Laundry detergent | Supermarket C | 21 | up 65.1% to 80.1% |

76 more lines like these are on [the page](https://compare.steadydata.co/). Every move of 2027-01-01, one per row: [`data/changes/2027/2027-01-01.csv`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/changes/2027/2027-01-01.csv).

## How do you know it is the same product?

A wrong match is worse than a missing one: it sends you after a competitor who sells something else. So a shared barcode is only the first step.

1. **Same barcode.** 13,390 barcodes stood at two chains or more on 2027-01-01, of every kind of goods.
2. **Our three groups.** Beauty, personal care and household are kept; food, alcohol, tobacco, medicines, toys and sets are left out, and so is a name whose kind of product no rule knows.
3. **The names are read against each other.** Each chain writes its own name for a product. If two of them state another kind, size, pack, shade or strength, the product is set aside: 306 on 2027-01-01 (188: the names state another kind of product; 55: the names state another shade; 45: the names, or a file's own size column, state another size; 7: the names state another strength; 6: the names state another number of pieces; 5: the prices are more than three times apart). They are listed in [`held.csv`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/latest/held.csv), never compared.

The rules and what they cannot see: [`docs/matching.md`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/matching.md).

## Why can you trust these numbers?

Every run checks its own data and publishes the result. The run of 2027-01-01:

| check | result |
|---|---|
| Chains read completely | 4/4 |
| Oldest price file used, hours | 29.1 |
| Rows with a usable barcode | 156,596 |
| Barcodes that one file lists twice | 27 |
| Products set aside because the chains' names or prices disagree | 306 |
| Prices in euro | EUR |

A chain whose file is older than three days, has lost half of its rows or moved all its prices at once is left out of the day. With fewer than three chains left, or under half of the products of the run before, nothing is published: the page keeps the last good prices and says of which day they are ([decision D-029](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/decisions.md)).

## How does it work?

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/pipeline-still.svg">
    <img src="assets/pipeline.svg" width="760" alt="How it works: 1 Read 4 price files with 156,596 barcodes. 2 Match by barcode, then read the names against each other. 3 Compare 5,548 products: lowest price and gap. 4 Publish CSV, page and change log once a day.">
  </picture>
</p>

1. **Read.** Once a day, one price list page and one file per chain, within robots.txt. That is about a dozen requests a day in all.
2. **Match.** By barcode, then by reading the chains' own names against each other.
3. **Compare.** The lowest and the highest price of each product, the gap, and each chain's price index against the others.
4. **Publish.** A CSV, a page, a change log and a run feed.

## What broke, and how was it fixed?

- **Only 51 products were left to compare (2026-12-24 to 2026-12-28)** (INC-011). Most of the US beauty stores stopped answering our reader in December, and the page showed 51 products of 24 December for four days. *Fix:* another source. Four chains whose price files are published for software to read, thousands of shared products, and a run that is held when too little can be read (D-028, D-029).
- **Some counts were not what their label said (2026-12-28 to 2026-12-31)** (INC-012). On 31 December the page said "Price moves today 817". Those were 566 price moves and 251 products with a new cheapest chain. On the three days before, the number of products whose lowest price is a sale price was one too low. The run log counted 20 to 31 products too many as "the same price at every chain". Of 300 products checked by lot, one was a wrong match (30 ml and 50 ml) and 20 had a wrong or missing word or number in the title. A second reading found goods of other groups among the 5,566 products: an inflatable mattress as "Lip liner", salty sticks as "Cotton pads or buds", a shower for the teeth as "Eyeliner". A late run on 29 December was not named as late. No wrong price was found. *Fix:* the counts are made from cents. Price moves and new cheapest chains are two numbers. The rules read sizes, sun factors, packs and hair dye tones better, they read the size column of a chain's file, and they leave out the goods named above. The page and the README name the day of every number, and a late run.

Every incident since the start: [`docs/incidents.md`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/incidents.md).

## Want this for your own store?

The same method works for your products and the competitors you name. You get a **free sample first**: your products at their prices, checked by a person. After that a change report comes every day or once a week, with your own Google Sheet, updated after every delivery.

**[Ask for a free sample](https://steadydata.co/contact/)** · or email [hello@steadydata.co](mailto:hello@steadydata.co)

## FAQ

**How often is the comparison updated?** Once a day. The run is planned for 07:43 UTC; GitHub often starts it later. The badge above shows the last run.

**Which chains are compared?** Drugstore A, Drugstore B, Supermarket C, Hypermarket D: two drugstore chains, a supermarket chain and a hypermarket chain with shops all over Croatia, shown by kind and a letter that each keeps. For each one we follow the price file of one large branch in Zagreb, the same one every day. How they were chosen: [`docs/sources.md`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/sources.md).

**Is it allowed to read these prices?** Yes. Traders in Croatia have to publish their retail prices as a file on their website and let software tools collect them (Articles 3 and 5 of [Official Gazette of Croatia 132/2026](https://narodne-novine.nn.hr/clanci/sluzbeni/2026_11_132_1584.html), in force since 17 November 2026).

**What does "gap" mean?** The highest price minus the lowest, as a percentage of the lowest, for one product on one day. It is a number, not a judgment of any chain.

**Do the prices include sales, loyalty prices and coupons?** Sales yes, marked as such. Loyalty prices and coupons are not used. Stock is not in the files, so nothing here says whether a product is on the shelf.

**Can I get my own products and competitors?** Yes, see [Want this for your own store?](#want-this-for-your-own-store). The first delivery is a free sample.

## Data dictionary

`data/latest/comparison.csv`, one row per compared product:

| field | type | meaning |
|---|---|---|
| `gtin` | 14 digits | The barcode (GTIN-14) that the chains share |
| `group` | text | Beauty, Personal care or Household |
| `kind` | text | The kind of product, read from the chains' own names |
| `product` | text | Kind, size, pieces and shade in plain English |
| `chains` | integer | Chains that list the barcode |
| `lowest_eur` | EUR | Lowest price |
| `lowest_at` | text | Chain id(s) at the lowest price |
| `highest_eur` | EUR | Highest price |
| `gap_pct` | percent | (highest - lowest) / lowest x 100 |
| `<chain>_eur` | EUR or empty | That chain's price (one column per chain) |
| `<chain>_on_sale` | yes / no / empty | Whether the chain's file marks it as a sale |
| `<chain>_name` | text or empty | The product name in that chain's file, as published |

Other files: [`held.csv`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/latest/held.csv) (set aside, and why), the [change log](https://github.com/siddharthkumarx/cross-store-price-comparison/tree/main/data/changes), [`runs.jsonl`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/runs.jsonl) (one line per run) and the [dataset card](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/README.md).

<details>
<summary><b>For engineers</b></summary>

- **Stack:** Python 3.12, httpx, Protego (robots.txt), Jinja2, GitHub Actions, GitHub Pages. ruff, mypy strict, pytest.
- **Pipeline:** `run.py`: read (`reading.py`, `pricelists.py`) → guard (`guard.py`) → match and compare (`compare.py`, `products.py`) → outputs → page (`site.py`).
- **Docs:** [architecture](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/architecture.md), [matching](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/matching.md), [sources](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/sources.md), [decisions](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/decisions.md), [incidents](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/incidents.md), [maintainers](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/maintainers.md).
- **Run locally:** `uv sync && uv run pytest`. Live requests run only on GitHub Actions.
- **The first version** (Nov and Dec 2026) compared US beauty stores by barcode, part number and name; it is kept in the branch [`v1-us-beauty`](https://github.com/siddharthkumarx/cross-store-price-comparison/tree/v1-us-beauty).
- **Related:** the store monitor [ecommerce-price-monitor](https://github.com/siddharthkumarx/ecommerce-price-monitor), live at [monitor.steadydata.co](https://monitor.steadydata.co/).

</details>

## License

Code: [PolyForm Noncommercial 1.0.0](LICENSE). Data: prices are facts that the chains publish; the compiled dataset is shared under [CC BY-NC 4.0](LICENSE-DATA.md) with attribution to SteadyData. For commercial use or a report on your own competitors, contact hello@steadydata.co. Earlier terms: [license history](LICENSE-HISTORY.md). Chain and product names belong to their owners. Questions about an entry: hello@steadydata.co.

---

Built and maintained by Siddharth Kumar, Founder of SteadyData · [steadydata.co](https://steadydata.co)
