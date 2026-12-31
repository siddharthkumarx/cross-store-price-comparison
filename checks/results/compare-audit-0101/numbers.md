# Every published number, counted again (31 December 2026)

Made by `scripts/recount.py`, which imports none of the page's code. It reads the committed
data files again from the start and compares them with the page, the README, the dataset card,
the pictures, `status.json`, `feed.json` and the badges. To repeat it:

```bash
uv run python -m crossprice.site --out site
python scripts/recount.py --all
```

## Each run since 28 December 2026

The page, the README, the dataset card and the pictures were built again from the committed
data of each run, first with the code of that run, then with the code of this branch.

- With the code of its own run, every committed README, card, picture, `status.json` and
  `feed.json` came out the same, byte for byte, on all four days. The page online on
  31 December was the same file too.
- Counted again, these numbers differ. All of them are in the run log. The page repeats one of
  them, the number of products whose lowest price is a sale price.

| run | numbers, lists and texts checked | differ | which: published, counted |
|---|---:|---:|---|
| 28 Dec 2026 | 161 | 3 | same price at every chain: 719, 699 · lowest price is a sale: 1,485, 1,486 (run log and page) |
| 29 Dec 2026 | 168 | 3 | same price at every chain: 703, 683 · lowest price is a sale: 1,473, 1,474 (run log and page) |
| 30 Dec 2026 | 169 | 3 | same price at every chain: 690, 670 · lowest price is a sale: 1,467, 1,468 (run log and page) |
| 31 Dec 2026 | 168 | 1 | same price at every chain: 727, 696 (run log only) |

Both came from a gap that was rounded to one decimal before it was counted: 0.04 % became
"the same price". The code counts from cents now (INC-012). The run log is not edited by hand,
so its old lines keep the old numbers.

One more number was right but had the wrong name. The page of 31 December said "Price moves
817". Those were 566 price moves and 251 products with a new cheapest chain. They are two
numbers now.

## Is every number in it?

The first version of the script was not complete: a fresh reader found 76 numbers on the page that
it did not look at, such as the days in the headings and the numbers on the buttons. Now it reads
the whole text. Every sentence with a number is written again from the raw files, and a number that
is left over is reported ("numbers that nothing counts: none"). `tests/test_recount.py` changes
each number of the page, the README, the dataset card and the pictures, one at a time, and the
script must notice every change. Two things are outside it: the width of the bars in the chart, and
the text inside `social-preview.png`, which is a picture without numbers of a day.

## What could not be counted

Eleven numbers come from the chains' own price files, which are not kept: the barcodes read,
the barcodes that two chains share, and the products of other groups. They were compared with
the run log only, and the table says so.

## Every number of the run of 31 December 2026

| where | number | published | counted | source | agrees |
|---|---|---|---|---|---|
| page | description: products | 5,566 | 5,566 | comparison.csv | yes |
| page | description: chains | four store chains | four store chains | runs.jsonl | yes |
| page | description: day | 31 Dec 2026 | 31 Dec 2026 | runs.jsonl | yes |
| page | heading: chains | four store chains | four store chains | runs.jsonl | yes |
| page | prices read on | 31 Dec 2026, 09:20 UTC | 31 Dec 2026, 09:20 UTC | runs.jsonl | yes |
| page | lead: products | 5,566 | 5,566 | comparison.csv | yes |
| page | lead: at least 10% apart | 2,532 | 2,532 | comparison.csv | yes |
| page | last run | ok 2026-12-31 09:20 UTC | ok 2026-12-31 09:20 UTC | runs.jsonl | yes |
| page | chains read | 4 of 4 | 4 of 4 | runs.jsonl | yes |
| page | days published | 4 of 4 days since 28 Dec 2026 | 4 of 4 days since 28 Dec 2026 | runs.jsonl | yes |
| page | tile: Products compared | 5,566 | 5,566 | comparison.csv | yes |
| page | tile: 10% or more apart | 2,532 | 2,532 | comparison.csv | yes |
| page | tile: Middle price gap | 7.8% | 7.8% | comparison.csv | yes |
| page | tile: Cheapest through a sale | 1,065 | 1,065 | comparison.csv | yes |
| page | tile: Price moves | 566 | 566 | changes/ | yes |
| page | tile: New cheapest chain | 251 | 251 | changes/ | yes |
| page | one line per kind: product, group, size, lowest, gap, every price and sale mark | 95 rows, 0 differ | 95 rows, 0 differ | comparison.csv | yes |
| page, Drugstore A as your store | price index | 101.8 | 101.8 | comparison.csv | yes |
| page, Drugstore A as your store | products shared | 5,258 | 5,258 | comparison.csv | yes |
| page, Drugstore A as your store | the dearest | 2,900 | 2,900 | comparison.csv | yes |
| page, Drugstore A as your store | more than 5% cheaper | 576 | 576 | comparison.csv | yes |
| page, Drugstore A as your store | more than 5% dearer | 2,197 | 2,197 | comparison.csv | yes |
| page, Drugstore A as your store | more than 5% cheaper, in the list | 576 | 576 | comparison.csv | yes |
| page, Drugstore A as your store | price index and products of each kind | 14 rows, 0 differ | 14 rows, 0 differ | comparison.csv | yes |
| page, Drugstore A as your store | middle of the chart | 1 | 1 | how often | yes |
| page, Drugstore A as your store | list of prices above the others | 6 rows, 0 differ | 6 rows, 0 differ | comparison.csv | yes |
| page, Drugstore A as your store | list of prices below the others | 6 rows, 0 differ | 6 rows, 0 differ | comparison.csv | yes |
| page, Drugstore A as your store | numbers that nothing counts | none | none | its text | yes |
| page, Drugstore B as your store | price index | 99.4 | 99.4 | comparison.csv | yes |
| page, Drugstore B as your store | products shared | 3,375 | 3,375 | comparison.csv | yes |
| page, Drugstore B as your store | the dearest | 724 | 724 | comparison.csv | yes |
| page, Drugstore B as your store | more than 5% cheaper | 718 | 718 | comparison.csv | yes |
| page, Drugstore B as your store | more than 5% dearer | 360 | 360 | comparison.csv | yes |
| page, Drugstore B as your store | more than 5% cheaper, in the list | 718 | 718 | comparison.csv | yes |
| page, Drugstore B as your store | price index and products of each kind | 14 rows, 0 differ | 14 rows, 0 differ | comparison.csv | yes |
| page, Drugstore B as your store | middle of the chart | 1 | 1 | how often | yes |
| page, Drugstore B as your store | list of prices above the others | 6 rows, 0 differ | 6 rows, 0 differ | comparison.csv | yes |
| page, Drugstore B as your store | list of prices below the others | 6 rows, 0 differ | 6 rows, 0 differ | comparison.csv | yes |
| page, Drugstore B as your store | numbers that nothing counts | none | none | its text | yes |
| page, Hypermarket D as your store | price index | 96.9 | 96.9 | comparison.csv | yes |
| page, Hypermarket D as your store | products shared | 2,646 | 2,646 | comparison.csv | yes |
| page, Hypermarket D as your store | the dearest | 610 | 610 | comparison.csv | yes |
| page, Hypermarket D as your store | more than 5% cheaper | 762 | 762 | comparison.csv | yes |
| page, Hypermarket D as your store | more than 5% dearer | 507 | 507 | comparison.csv | yes |
| page, Hypermarket D as your store | more than 5% cheaper, in the list | 762 | 762 | comparison.csv | yes |
| page, Hypermarket D as your store | price index and products of each kind | 14 rows, 0 differ | 14 rows, 0 differ | comparison.csv | yes |
| page, Hypermarket D as your store | middle of the chart | 1 | 1 | how often | yes |
| page, Hypermarket D as your store | list of prices above the others | 6 rows, 0 differ | 6 rows, 0 differ | comparison.csv | yes |
| page, Hypermarket D as your store | list of prices below the others | 6 rows, 0 differ | 6 rows, 0 differ | comparison.csv | yes |
| page, Hypermarket D as your store | numbers that nothing counts | none | none | its text | yes |
| page, Supermarket C as your store | price index | 100.3 | 100.3 | comparison.csv | yes |
| page, Supermarket C as your store | products shared | 1,403 | 1,403 | comparison.csv | yes |
| page, Supermarket C as your store | the dearest | 464 | 464 | comparison.csv | yes |
| page, Supermarket C as your store | more than 5% cheaper | 166 | 166 | comparison.csv | yes |
| page, Supermarket C as your store | more than 5% dearer | 457 | 457 | comparison.csv | yes |
| page, Supermarket C as your store | more than 5% cheaper, in the list | 166 | 166 | comparison.csv | yes |
| page, Supermarket C as your store | price index and products of each kind | 14 rows, 0 differ | 14 rows, 0 differ | comparison.csv | yes |
| page, Supermarket C as your store | middle of the chart | 1 | 1 | how often | yes |
| page, Supermarket C as your store | list of prices above the others | 6 rows, 0 differ | 6 rows, 0 differ | comparison.csv | yes |
| page, Supermarket C as your store | list of prices below the others | 6 rows, 0 differ | 6 rows, 0 differ | comparison.csv | yes |
| page, Supermarket C as your store | numbers that nothing counts | none | none | its text | yes |
| page | prices up | 563 | 563 | changes/ | yes |
| page | prices down | 3 | 3 | changes/ | yes |
| page | every price move: product, chain, before, now, percent | 566 rows, 0 differ | 566 rows, 0 differ | changes/ | yes |
| page | lines of price moves whose count or range differs | 0 | 0 | changes/ | yes |
| page | every new cheapest chain: product, before, now | 251 rows, 0 differ | 251 rows, 0 differ | changes/ | yes |
| page | same barcode at two chains | 13,415 | 13,415 | run log only | yes |
| page | in our three groups | 5,889 | 5,889 | comparison.csv + held.csv | yes |
| page | in our three groups, by the run log | 5,889 | 5,889 | comparison.csv + held.csv | yes |
| page | names read | 5,566 | 5,566 | comparison.csv | yes |
| page | set aside | 323 | 323 | held.csv | yes |
| page | set aside, by reason | 6 rows, 0 differ | 6 rows, 0 differ | held.csv | yes |
| page | chains: file, barcodes read, products compared | 4 rows, 0 differ | 4 rows, 0 differ | comparison.csv, file names; barcodes: run log only | yes |
| structured data | day and time | 2026-12-31 2026-12-31T09:20:05Z | 2026-12-31 2026-12-31T09:20:05Z | runs.jsonl | yes |
| structured data | products | 5,566 | 5,566 | comparison.csv | yes |
| sitemap.xml | last change | 2026-12-31 | 2026-12-31 | runs.jsonl | yes |
| page | name="description" | 5,566 beauty, personal care and household products at four store chains in Croatia, each sold by at least two of them. Shelf prices read on 31 Dec 2026. | 5,566 beauty, personal care and household products at four store chains in Croatia, each sold by at least two of them. Shelf prices read on 31 Dec 2026. | comparison.csv | yes |
| page | property="og:description" | 5,566 beauty, personal care and household products at four store chains in Croatia, each sold by at least two of them. Shelf prices read on 31 Dec 2026. | 5,566 beauty, personal care and household products at four store chains in Croatia, each sold by at least two of them. Shelf prices read on 31 Dec 2026. | comparison.csv | yes |
| structured data | licence | https://creativecommons.org/licenses/by-nc/4.0/ | https://creativecommons.org/licenses/by-nc/4.0/ | LICENSE-DATA.md | yes |
| structured data | numbers that nothing counts | none | none | its text | yes |
| page | numbers that nothing counts | none | none | its text | yes |
| products.json | every product with every price | 5,566 rows, 0 differ | 5,566 rows, 0 differ | comparison.csv | yes |
| README | picture text: products | 5,566 | 5,566 | comparison.csv | yes |
| README | lead: products and day | 5,566 products in the run of 2026-12-31 | 5,566 products in the run of 2026-12-31 | comparison.csv | yes |
| README | lead: at least 10% apart | 2,532 | 2,532 | comparison.csv | yes |
| README | real rows | 6 rows, 0 differ | 6 rows, 0 differ | comparison.csv | yes |
| README | price down | 3 | 3 | changes/ | yes |
| README | price up | 563 | 563 | changes/ | yes |
| README | new lowest | 251 | 251 | changes/ | yes |
| README | price moves by kind | 6 rows, 0 differ | 6 rows, 0 differ | changes/ | yes |
| README | more lines on the page | 43 | 43 | changes/ | yes |
| README | same barcode at two chains | 13,415 | 13,415 | run log only | yes |
| README | set aside | 323 | 323 | held.csv | yes |
| README | set aside, by reason | 6 rows, 0 differ | 6 rows, 0 differ | held.csv | yes |
| README | check: Chains read completely | 4/4 | 4/4 | runs.jsonl | yes |
| README | check: Oldest price file used, hours | 6.3 | 6.3 | file names and start of the run | yes |
| README | check: Rows with a usable barcode | 156,964 | 156,964 | run log only | yes |
| README | check: Barcodes that one file lists twice | 27 | 27 | run log only | yes |
| README | check: Products set aside because the chains' names or prices disagree | 323 | 323 | held.csv | yes |
| README | check: Prices in euro | EUR | EUR | run log only | yes |
| README | picture text: files and barcodes | 4 price files with 156,964 | 4 price files with 156,964 | run log only | yes |
| README | picture text: products compared | 5,566 | 5,566 | comparison.csv | yes |
| README | numbers that nothing counts | none | none | its text | yes |
| dataset card | numbers that nothing counts | none | none | its text | yes |
| dataset card | rows of comparison.csv | 5,566 | 5,566 | comparison.csv | yes |
| dataset card | rows of held.csv | 323 | 323 | held.csv | yes |
| dataset card | rows of the day's changes | 817 | 817 | changes/ | yes |
| dataset card | runs | 4 | 4 | runs.jsonl | yes |
| dataset card | chains: file day and barcodes read | 4 rows, 0 differ | 4 rows, 0 differ | run log only | yes |
| hero.svg | numbers that nothing counts | none | none | its text | yes |
| hero.svg | chains | 4 | 4 | runs.jsonl | yes |
| hero.svg | products | 5,566 | 5,566 | comparison.csv | yes |
| hero.svg | at least 10% apart, day | 2,532 | 2,532 | comparison.csv | yes |
| hero.svg | day | 2026-12-31 | 2026-12-31 | runs.jsonl | yes |
| hero.svg | the product and its prices | True | True | comparison.csv | yes |
| hero-still.svg | numbers that nothing counts | none | none | its text | yes |
| hero-still.svg | chains | 4 | 4 | runs.jsonl | yes |
| hero-still.svg | products | 5,566 | 5,566 | comparison.csv | yes |
| hero-still.svg | at least 10% apart, day | 2,532 | 2,532 | comparison.csv | yes |
| hero-still.svg | day | 2026-12-31 | 2026-12-31 | runs.jsonl | yes |
| hero-still.svg | the product and its prices | True | True | comparison.csv | yes |
| pipeline.svg | files and barcodes | 4 price files, 156,964 | 4 price files, 156,964 | run log only | yes |
| pipeline.svg | set aside | 323 | 323 | held.csv | yes |
| pipeline.svg | products | 5,566 | 5,566 | comparison.csv | yes |
| pipeline.svg | numbers that nothing counts | none | none | its text | yes |
| pipeline-still.svg | files and barcodes | 4 price files, 156,964 | 4 price files, 156,964 | run log only | yes |
| pipeline-still.svg | set aside | 323 | 323 | held.csv | yes |
| pipeline-still.svg | products | 5,566 | 5,566 | comparison.csv | yes |
| pipeline-still.svg | numbers that nothing counts | none | none | its text | yes |
| status.json | first_run | 2026-12-28T07:48:21Z | 2026-12-28T07:48:21Z | runs.jsonl | yes |
| status.json | days_running | 4 | 4 | runs.jsonl | yes |
| status.json | runs_total | 4 | 4 | runs.jsonl | yes |
| status.json | runs_good | 4 | 4 | runs.jsonl | yes |
| status.json | runs_held | 0 | 0 | runs.jsonl | yes |
| status.json | missed_runs | 0 | 0 | runs.jsonl | yes |
| status.json | products_matched | 5566 | 5566 | comparison.csv | yes |
| status.json | held_total | 323 | 323 | held.csv | yes |
| status.json | schedule: on_time | 3 | 3 | runs.jsonl | yes |
| status.json | schedule: late | 1 | 1 | runs.jsonl | yes |
| status.json | schedule: held | 0 | 0 | runs.jsonl | yes |
| status.json | schedule: missed | 0 | 0 | runs.jsonl | yes |
| status.json | last run | 2026-12-31T09:20:05Z ok | 2026-12-31T09:20:05Z ok | runs.jsonl | yes |
| feed.json | totals: runs | 4 | 4 | runs.jsonl | yes |
| feed.json | totals: runs_good | 4 | 4 | runs.jsonl | yes |
| feed.json | totals: days_running | 4 | 4 | runs.jsonl | yes |
| feed.json | totals: missed_runs | 0 | 0 | runs.jsonl | yes |
| feed.json | totals: runs_delivered | 4 | 4 | runs.jsonl | yes |
| feed.json | totals: retailers | 4 | 4 | runs.jsonl | yes |
| feed.json | totals: offers | 156964 | 156964 | run log only | yes |
| feed.json | comparison: products_matched | 5566 | 5566 | comparison.csv | yes |
| feed.json | comparison: retailers | 4 | 4 | comparison.csv | yes |
| feed.json | comparison: avg_spread_pct | 19.6 | 19.6 | comparison.csv | yes |
| feed.json | comparison: median_spread_pct | 7.8 | 7.8 | comparison.csv | yes |
| feed.json | comparison: held_total | 323 | 323 | held.csv | yes |
| feed.json | daily | 4 rows, 0 differ | 4 rows, 0 differ | runs.jsonl | yes |
| badges | days-running | 4 | 4 | runs.jsonl | yes |
| badges | runs | 4 | 4 | runs.jsonl | yes |
| badges | missed-runs | 0 | 0 | runs.jsonl | yes |
| badges | matched-products | 5,566 | 5,566 | comparison.csv | yes |
| badges | last-run | 2026-12-31 09:20 UTC ok | 2026-12-31 09:20 UTC ok | runs.jsonl | yes |
| runs.jsonl | same_price | 727 | 696 | comparison.csv | NO |
| runs.jsonl | lowest_is_a_sale | 1065 | 1065 | comparison.csv | yes |
| runs.jsonl | gap_worth_a_look | 2532 | 2532 | comparison.csv | yes |
| runs.jsonl | by_group | {'Beauty': 2335, 'Household': 726, 'Personal care': 2505} | {'Beauty': 2335, 'Household': 726, 'Personal care': 2505} | comparison.csv | yes |
| runs.jsonl | by_chains | {'2': 4238, '3': 1106, '4': 222} | {'2': 4238, '3': 1106, '4': 222} | comparison.csv | yes |
| runs.jsonl | by_chain | {'drugstore-a': 5258, 'drugstore-b': 3375, 'hypermarket-d': 2646, 'supermarket-c': 1403} | {'drugstore-a': 5258, 'drugstore-b': 3375, 'hypermarket-d': 2646, 'supermarket-c': 1403} | comparison.csv | yes |
| runs.jsonl | changes_total of the day | 817 | 817 | changes/ | yes |
| comparison.csv | rows whose lowest, highest, gap or cheapest chain differs | 0 | 0 | its own prices | yes |
