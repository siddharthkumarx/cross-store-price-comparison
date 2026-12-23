---
license: cc-by-nc-4.0
pretty_name: Cross-store price comparison, skincare and beauty
language:
  - en
tags:
  - prices
  - e-commerce
  - price-comparison
  - gtin
  - skincare
size_categories:
  - 1K<n<10K
---

# Dataset card: cross-store price comparison, skincare and beauty

The same skincare and beauty products at 11 US online stores, matched by barcode (GTIN), part number or name, with each store's price and stock, compared once a day. Rendered from the run of 2026-12-23.

## Files

| file | rows | what |
|---|---:|---|
| `latest/comparison.csv` | 51 | one row per product sold by 2+ stores |
| `latest/offers.csv` | 17,327 | every product option at every store (open SCD2 versions) |
| `latest/possible_matches.csv` | 124 | candidate pairs below the confidence bar, never compared |
| `latest/held.csv` | 16 | pairs with one barcode that are not compared: the names state different products, or only one states a size |
| `changes/YYYY/YYYY-MM-DD.csv` | 2 on 2026-12-23 | price moves, new lowest store, stock changes |
| `precision/` | one per run | blind matching precision against GTINs |
| `runs.jsonl` | 35 | one line per run, with every data check |
| release `data-YYYY-MM` | | `offer_history_YYYY-MM.parquet`: every version of every offer in the month |

The files carry store ids and hosts (column names, `lowest_price_retailers`, `retailer_id`, product links), while the README and the dashboard show stores by category and letter and products by a generic name.

## Collection

- Public `/products.json` catalogs and product `.js` files of Shopify storefronts, read once a day from one GitHub Actions runner, within robots.txt, at least 3 s between requests per store, with a user agent that links to the repository.
- Prices in integer US cents (USD proven on a product page every run), availability as in stock / out of stock.
- Products in excluded categories (alcohol, tobacco/vape, weapons, adult, CBD, medicines) are never stored.

## Quality, run of 2026-12-23

- Stores read completely: 6/6
- Rows rejected by validation: 0
- Prices proven to be US dollars: USD
- Prices confirmed by a second source: 153/153
- Product options whose barcode has been read so far: 23.1%
- Matching precision (blind, against barcodes): not measured yet


## Limits

- The stores span clean, Korean and luxury beauty; most of their brands are sold by one store only, so most products are not compared (recon overlap: [decisions D-016](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/decisions.md)).
- Matches are made by barcode, part number or name and are not all read by a person: not passed yet: barcode 0 of 200 pairs, part number 0 of 200 pairs, name 0 of 200 pairs ([the bar](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/precision.md#the-pass-bar)). Two listings that share a barcode and a name but never state a size can still be two sizes.
- Prices are list prices on the store page; discount codes, member prices and shipping are not included.

## Use and opt-out

Code PolyForm Noncommercial 1.0.0, data CC BY-NC 4.0 with attribution to SteadyData (see [LICENSE-DATA.md](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/LICENSE-DATA.md)). Store and product names belong to their owners. Opt-out: [hello@steadydata.co](mailto:hello@steadydata.co), removal within 24 hours.
