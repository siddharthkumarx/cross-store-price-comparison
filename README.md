<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/hero-still.svg">
    <img src="assets/hero.svg" width="820" alt="Same product, different price: Eye cream costs $17.00 at Beauty store I and up to $22.00 elsewhere (29.4% gap) on 2026-12-24. 51 products compared across 11 US skincare and beauty stores in that run.">
  </picture>
</p>

# Cross-store price comparison: skincare and beauty at 11 US stores

**A free, open, daily price comparison of the same skincare and beauty products at 11 US online stores: matched by barcode, with the lowest price, the price gap and stock for every product, published as CSV every day with the log of every run.**

[![last run](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/siddharthkumarx/cross-store-price-comparison/main/data/badges/last-run.json)](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/workflows/daily.yml)
[![days running](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/siddharthkumarx/cross-store-price-comparison/main/data/badges/days-running.json)](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/status.json)
[![runs](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/siddharthkumarx/cross-store-price-comparison/main/data/badges/runs.json)](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/runs.jsonl)
[![matched products](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/siddharthkumarx/cross-store-price-comparison/main/data/badges/matched-products.json)](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/latest/comparison.csv)
[![CI](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/workflows/ci.yml/badge.svg)](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/workflows/ci.yml)

**[Open the dashboard](https://compare.steadydata.co/)** · **[Download today's comparison (CSV)](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/latest/comparison.csv)** · [Monthly history (Parquet)](https://github.com/siddharthkumarx/cross-store-price-comparison/releases/latest) · [Run feed (JSON)](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/public/feed.json)

## What does a daily cross-store price comparison give you?

One row per product sold by at least two of the stores, with each store's price, stock and link, the lowest price and the gap between the highest and the lowest. Real rows from the run of 2026-12-24 ([run log](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/runs/51611304257)):

| product | lowest price | at | gap | stores in stock | matched by |
|---|---:|---|---:|---:|---|
| Eye cream | $17.00 | Beauty store I | 29.4% | 2 | barcode |
| Toner | $17.00 | Beauty store I | 29.4% | 2 | barcode |
| Face cleanser | $25.00 | Beauty store I | 28.0% | 2 | barcode |
| Serum | $25.00 | Beauty store I | 28.0% | 2 | barcode |
| Retinol serum | $22.00 | Beauty store E | 18.2% | 2 | barcode |


### What changed today

1 new lowest-price store, 1 sold out at a store on the compared products since the previous run.


| product | change | store | before | now |
|---|---|---|---:|---:|
| Product | out of stock | Beauty store F | yes | no |
| Product | new lowest | Beauty store A | Beauty store A, Beauty store F | Beauty store A |

Every change of the day: [`data/changes/2026/2026-12-24.csv`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/changes/2026/2026-12-24.csv).


## Why can you trust these numbers?

Every run checks its own data and publishes the result. Newest published run, 2026-12-24:

| check | result |
|---|---|
| Stores read completely | 5/7 |
| Rows rejected by validation | 0 |
| Prices proven to be US dollars | USD |
| Prices confirmed by a second source | 1/1 |
| Product options whose barcode has been read so far | 23.6% |
| Matching precision (blind, against barcodes) | not measured yet |
| Pairs read by a person | not passed yet: barcode 0 of 200 pairs, part number 0 of 200 pairs, name 0 of 200 pairs ([the bar](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/precision.md#the-pass-bar)) |
| Matching method | [published, with what it cannot see](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/precision.md) |
| Stores that block automated readers | left out, never worked around ([sources](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/sources.md)) |

Two listings are compared when they share a barcode and their names do not contradict it, or when a part-number or name matcher pairs them whose precision against barcodes reached 98% on at least 100 pairs on the previous run. A shared barcode is strong evidence, not the last word: stores do publish wrong ones. In the run of 2026-12-24, 7 barcode pairs were left out because the names state different products, and 9 because only one store states the size; both are listed in [`held.csv`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/latest/held.csv) with the reason, never with a price gap. Until that bar is reached, only barcode matches are compared (51 barcode pairs in the run of 2026-12-24). Everything below the bar is listed in [`possible_matches.csv`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/latest/possible_matches.csv) and never compared.

## How does cross-store price matching work?

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/pipeline-still.svg">
    <img src="assets/pipeline.svg" width="760" alt="How it works: 1 Read 5 store catalogs (3,378 product options). 2 Match by barcode, part number and name. 3 Compare lowest price, gap and stock for 51 products. 4 Publish CSV, dashboard and feed, 2 changes on 2026-12-24.">
  </picture>
</p>

1. **Read.** Once a day, each store's public catalog is read politely: at least 3 seconds between requests to a store, within its robots.txt rules, nothing behind a login.
2. **Match.** The same item at two stores is found by its barcode (GTIN), then by brand and manufacturer part number, then by brand, model words and options. The two names are then read against each other: another product type, strength, size, pack or shade, and the pair is not compared. Barcodes are read once per product and refreshed weekly.
3. **Compare.** For every product sold by two or more stores: each store's price and stock, the lowest in-stock price and the gap between highest and lowest.
4. **Publish.** A CSV, a dashboard, a change log and a run feed, with every price and stock change kept in a monthly history file.

## What broke, and how was it fixed?

- **Commits showed as "Unverified" on GitHub (2026-11-20)** (INC-001). The first commits were signed with an SSH key from the development environment that the owner's GitHub account does not hold. GitHub showed them as "Unverified" (API verification reason `unknown_key`), unlike the owner's other public repositories, whose commits are unsigned and carry no badge. *Fix:* signing switched off for this repository (`commit.gpgsign false`, `tag.gpgsign false`). The history was rewritten once with `git filter-repo`, which drops signatures and keeps authors, committers, dates and messages, and `main` was force-pushed while no live check was running. The two recon results that record the commit they ran on keep both SHAs (`git_sha`, `git_sha_before_rewrite`).
- **Five retailers throttled a second catalog read (2026-11-20)** (INC-002). In `recon-004` Beauty stores B, C and H and two candidates that were later dropped (D-018) answered HTTP 429 on `/products.json` page 3 or 4 until the retries ran out. It was the second full read of each catalog within 30 minutes; `recon-002` had read the same catalogs without a 429. *Fix:* owner decision D-016: a 429 alone is rate limiting, not a challenge. Each of the five was re-tested with one catalog read after a cool-down of at least 90 minutes (`recon-005`): three passed and are kept, two throttled again and are dropped (D-018). The daily run reads each catalog once per day, and the first daily run started more than 90 minutes after the re-test.
- **The first daily slot did not fire (2026-11-21)** (INC-003). GitHub created no `schedule` run for `daily.yml` and none for `watchdog.yml` (10:19 UTC): no run, no queued run, read from the public Actions API at 10:51 UTC. Both workflows were `active`; manual runs and push-triggered CI ran normally all night. *Fix:* the schedule rules of F1 INC-009 are ported. The daily gate (`python -m crossprice.schedule gate`) lets a dispatch that names its slot fill it, so an on-time external trigger can start each run at 07:43 UTC; GitHub's late event then skips. The watchdog's dispatch is marked `by=watchdog`. A slot now counts as late, not missed, when a good run starts later the same UTC day, and the on-time count starts with the first triggered slot. The 2026-11-21 slot was filled by hand at 10:54 UTC (dispatch with `slot` and `by=manual`).
- **A product title with an inch mark crashed the history merge (2026-11-21)** (INC-004). All 11 retailers were read, then the run stopped in the history step with `Value with unterminated quote found` on line 3,260 of the previous snapshot (`data/latest/offers.csv`): a Beauty store B title for a 1.25" curling iron, with an inch mark, written as valid CSV with the quote doubled. The run was recorded as `crashed`; the snapshot, the GTIN cache and the monthly Parquet file were left unchanged, so no data was lost or half-written. *Fix:* the snapshot is read with the dialect stated (`delim ','`, `quote '"'`, `escape '"'`, no auto-detection). A regression test writes 3,999 plain rows and one title with an inch mark and a comma, and reads them back unchanged; it fails on the old query.
- **CI failed on a type error, then on a product id read as a secret (2026-11-21)** (INC-005). First, `mypy` rejected a test that called `.startswith` on a value typed `object`; the tests had been run locally, the type check had not. Once that was fixed, the secret scan reported 6 findings in `data/latest/price-index.json` as committed by the run of 12:41 UTC. *Fix:* the type is narrowed in the test. `.gitleaks.toml` keeps the default rules and exempts from that one rule only values that are exactly this id format (`^M[0-9a-f]{13}$`); everything else in every file is still scanned.
- **Beauty store D throttled a daily read; its absence showed as price changes (2026-11-22)** (INC-006). Beauty store D answered pages 1 to 4 of `/products.json` and then HTTP 429 on page 5, four times over 200 seconds, until the retries ran out. Its previous read was 27 hours earlier, so this is not the second-read pattern of INC-002. The other 10 retailers were read normally. Then the change log recorded 8 `new_lowest` events, and none of them was a price move. In 6, Beauty store D had shared the lowest price and dropped out of the set because it was not read. In the other 2, Beauty store F dropped out because its listing had been matched by name on the previous run, and this run compared barcode matches only. *Fix:* `new_lowest` is now decided only among the retailers priced in both runs, like the rule that products new to or gone from the comparison raise no event. A regression test removes a tied-lowest retailer and expects no event. The 8 events stay in `data/changes/2026/2026-11-22.csv` as that run wrote them. For Beauty store D, D-016 applies: a 429 alone is rate limiting, not a challenge. If it throttles again on the next runs, it gets one re-test after a cool-down and is dropped if it throttles again, as in D-018.
- **One store's 429s stopped the whole daily run (2026-12-08)** (INC-007). Two patterns, both on the same pace as the good runs. (1) Catalogs (28, 29, 30 Nov, 6 and 8 Dec): four large catalogs answered HTTP 429 on `/products.json` page 5, about 100 s into the run, after pages 1 to 4 at one page every 13 to 26 s per store. The other seven stores kept answering 200. Every 429 paused all stores and raised the run-wide interval to 12 s; the four stores' retries held four of the five read slots, so on 30 Nov, 6 and 8 Dec the last eight requests were all theirs and the run halted with 0 stores read. (2) Probes (2 Dec 08:00, 5 Dec): all 11 catalogs were read completely, then five stores in a row answered 429 to their product `.js`; the run halted, and the probe step marked every store failed and dropped its complete catalog. Each 0-store run then wrote an empty `latest/comparison.csv`, and the README and dashboard showed 0 products. *Fix:* (1) `EdgeGuard(store_scoped=True)` in the daily run: a 429 slows only that store, which backs off and gives up after its retries. The whole run pauses only when 3 different stores answer 429 in a row with no success in between, and halts only when 5 do (the runner refused, as on 2 Dec). (2) Every store's currency proof is read before any probe; a probe stopped by a 429 or a halt ends that store's probes and keeps its catalog (`probes_stopped` in the run record). (3) A run with no store read completely is `held` (`none_read:run`, never accepted as a repeat): the latest files keep the last good run. Same pace: 3 s per host, one run-wide interval, one run a day, no proxies. Replayed on the 8 Dec request log, the new rule neither halts nor pauses the run until the last streak of four stores. Tests: `tests/test_polite.py` (8 Dec and 2 Dec logs) and `tests/test_pipeline.py` (test stores refusing a catalog, every probe, or every catalog).
- **Retries of throttled stores halted two runs: 0 of 11 read (2026-12-15)** (INC-008).  *Fix:*
- **Two different creams compared because two stores publish one barcode (found 2026-12-17)** (INC-009). A check of the live pages of all 46 compared products found one pair that is not the same product: a "Milky Cream" and an "Intensive Cream" of one brand, with a price gap between them. In 6 more pairs one store states a size and the other states none, so nobody can tell whether the gap is real. *Fix:*
- **An empty comparison replaced a full one (2026-12-26)** (INC-010). Most stores answered 429 on 24 and 25 December and rest (D-021). On 26 December two stores were asked and one answered. The run counted as `partial` and was published, so the page showed 0 products compared instead of the 51 of 24 December. *Fix:* a run that compares nothing is held when there is a comparison to keep, and it is never accepted as a repeat. The page, the feed and the README show the newest run that compared a product, with its date.

The full log, with the evidence for each: [`docs/incidents.md`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/incidents.md).

## Who uses cross-store price data?

- **Brands** that sell through several retailers and want to see where their products are cheapest, out of stock or on sale.
- **Retailers** that want their prices next to the same products at other stores, every morning.
- **Analysts and investors** who follow pricing and stock in a category over time.

## Want this for your own stores?

The same pipeline works for your products and the stores you choose. You get a **free sample first**: your products at your competitors, compared, as a CSV or Google Sheet. Then daily or weekly delivery as CSV, Excel, Google Sheets or straight into your database.

**[Ask for a free sample](https://steadydata.co/contact/)** · or email [hello@steadydata.co](mailto:hello@steadydata.co)

## How is this different from Prisync, Price2Spy or checking by hand?

| | This project / SteadyData | Prisync | Price2Spy | Checking by hand |
|---|---|---|---|---|
| Setup | done for you | you, in their app | you, in their app | you |
| Same-product matching | barcode first, then the two names must agree; pairs that do not are listed, not compared | you link the products, or use the tool's matching | you link the products, or use the tool's matching | by eye |
| Delivery | CSV, Google Sheets or your database, plus a dashboard | their web app and exports | their web app and exports | a spreadsheet you keep up |
| Cost | per project, free sample first | monthly subscription | monthly subscription | your time |
| Best for | data delivered and checked | a self-serve tool | a self-serve tool | a few products, now and then |

## FAQ

**How often is the comparison updated?** Once a day, at 07:43 UTC. The badges above show the last run and how many runs there have been.

**Which stores are compared?** 11 US online stores, shown here by category and a letter that each store keeps: Beauty store A, Beauty store B, Beauty store C, Beauty store D, Beauty store E, Beauty store F, Beauty store G, Beauty store H, Beauty store I, Beauty store J, Beauty store K. How they were chosen, and why other stores were left out, is in [`docs/sources.md`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/sources.md).

**Why are so few products compared?** The 11 stores sell clean, Korean and luxury beauty, and most of their brands are sold by one of them only. In the recon before launch, the share of a store's products also sold by another of the stores was 15% at best and 1 to 7% for most, below the 30% this project aimed for ([decisions D-002, D-018](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/decisions.md)). The compared set grows as more barcodes are read each day.

**How do you know two stores sell the same product?** By barcode first, and then by reading the two names: when they state different products, or only one states a size, the pair is not compared. That still leaves room for error, so a person has to read at least 200 pairs of each matcher before we call its matches checked. That bar is not passed yet ([method and results](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/precision.md)).

**What does "price gap" mean?** The highest in-stock price minus the lowest, as a percentage of the lowest, for one product on one day. It is a number, not a judgment of any store.

**Is reading store prices allowed?** Only public product pages and public catalog feeds are read, within each store's robots.txt rules, slowly, and with a name that links back here. No logins, no personal data, no images or descriptions are kept. A store can opt out by email.

**Can I get my own products and competitors?** Yes, see [Want this for your own stores?](#want-this-for-your-own-stores). The first delivery is a free sample.

## Data dictionary

`data/latest/comparison.csv`, one row per compared product. Real values are from the run of 2026-12-24.

| field | type | meaning | Real value (2026-12-24) |
|---|---|---|---|
| `product_key` | text | The product's GTIN-14 barcode, or `M` + a stable id for a non-barcode match | 05060552900802 |
| `brand` | text | Brand, as the first store lists it | in the file only |
| `product` | text | Product name and option (shade, size), as the first store lists it | in the file only |
| `gtin` | 14 digits or empty | GTIN-14 barcode when the two stores share one | 05060552900802 |
| `match_tier` | text | `gtin` (barcode), `mpn` (brand + part number) or `fuzzy` (brand + name) | gtin |
| `match_confidence` | 0 to 1 | Score of the weakest link in the match; 1.00 for barcode | 1.00 |
| `retailers` | integer | Stores that sell the product | 2 |
| `retailers_in_stock` | integer | Stores that have it in stock | 1 |
| `lowest_price_usd` | USD | Lowest in-stock price (lowest of all when none is in stock) | 315.00 |
| `lowest_price_retailers` | text | Store id(s) at the lowest price | in the file only |
| `highest_price_usd` | USD | Highest in-stock price | 315.00 |
| `spread_pct` | percent or empty | (highest - lowest) / lowest x 100, in-stock prices, 2+ stores | (empty) |
| `<store>_price_usd` | USD or empty | That store's price (one column per store) | see the per-store columns |
| `<store>_in_stock` | yes / no / empty | That store's stock | see the per-store columns |
| `<store>_url` | URL or empty | The product page at that store | see the per-store columns |


The data files carry store ids (in `lowest_price_retailers`, the per-store columns and `offers.csv`), while this README and the dashboard show stores by category and letter and products by a generic name.

Other files: [`offers.csv`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/latest/offers.csv) (every product option at every store), [`possible_matches.csv`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/latest/possible_matches.csv), [`held.csv`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/latest/held.csv) (same barcode, not compared, and why), [`price-index.json`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/latest/price-index.json) (the "your price vs competitors" view), the [change log](https://github.com/siddharthkumarx/cross-store-price-comparison/tree/main/data/changes), [`runs.jsonl`](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/runs.jsonl) and the [dataset card](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/data/README.md).

<details>
<summary><b>For engineers</b></summary>

- **Stack:** Python 3.12, httpx, Protego (robots.txt), Pydantic, DuckDB (SCD2 history), PyArrow (Parquet), GitHub Actions, GitHub Pages. ruff, mypy strict, pytest.
- **Pipeline:** `src/crossprice/run.py`: collect (catalogs, then GTIN probes within a fixed budget) → validate (Pydantic, batch guard) → match (`match.py`) → name check (`identity.py`) → blind precision (`precision.py`) → compare (`compare.py`) → SCD2 merge (`history.py`) → outputs.
- **Politeness:** one runner per run, at least 3 s between requests per host, one run-wide pace, a 429 slows only that store (429s from several stores in a row pause the whole run), a challenge stops the store ([decisions D-004, D-016](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/decisions.md)).
- **Docs:** [architecture](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/architecture.md), [decisions](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/decisions.md), [plan](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/plan.md), [sources](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/sources.md), [precision](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/precision.md), [incidents](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/incidents.md), [maintainers](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/maintainers.md).
- **Run locally:** `uv sync && uv run pytest`. Live requests run only on GitHub Actions (`checks.yml` for recon, `daily.yml` for the pipeline).
- **Reuse:** the polite HTTP client, witnesses, validation, history and status come from the store monitor [ecommerce-price-monitor](https://github.com/siddharthkumarx/ecommerce-price-monitor).

</details>

## Data use and compliance

Public prices and stock only, read from public pages within robots.txt rules. No personal data, no images, no product descriptions. Prices are shown as found; differences are shown as numbers. Store and product names belong to their owners. A store that wants to be left out can email [hello@steadydata.co](mailto:hello@steadydata.co); it is removed within 24 hours.

## License

Code: [PolyForm Noncommercial 1.0.0](LICENSE). Data: prices and stock are facts; the compiled dataset is shared under [CC BY-NC 4.0](LICENSE-DATA.md) with attribution to SteadyData. Free to read, learn from and use for non-commercial purposes; for commercial use or a managed feed for your own competitors, contact hello@steadydata.co. Earlier terms: [license history](LICENSE-HISTORY.md).

---

Built and maintained by Siddharth Kumar, Founder of SteadyData · [steadydata.co](https://steadydata.co)
