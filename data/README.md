---
license: cc-by-nc-4.0
pretty_name: Cross-store price comparison, beauty, personal care and household
language:
  - en
  - hr
tags:
  - prices
  - e-commerce
  - retail
  - price-comparison
  - gtin
size_categories:
  - 1K<n<10K
---

# Dataset card: cross-store price comparison

The same beauty, personal care and household products at four store chains in Croatia, each sold by at least two of them, matched by barcode (GTIN), with each chain's price in euro, compared once a day. Rendered from the run of 2027-01-02.

The run of 2 Jan 2027 came late: it was planned for 2 Jan 2027, 07:43 UTC and started 2 Jan 2027, 09:52 UTC.

## Files

| file | rows | what |
|---|---:|---|
| `latest/comparison.csv` | 5,548 | one row per product that two chains or more sell |
| `latest/held.csv` | 306 products | one barcode, but the chains' names or prices disagree: not compared, with the reason |
| `changes/YYYY/YYYY-MM-DD.csv` | 937 on 2027-01-02 | price moves and new cheapest chains |
| `runs.jsonl` | 6 | one line per run, with every data check |

The files carry chain ids and the product names as the chains publish them; the README and the page show chains by kind and letter and products by kind, size and shade.

## Collection

- One price file per chain a day, of one large branch in Zagreb, from the page where the chain publishes it under Croatian law ([Official Gazette of Croatia 132/2026](https://narodne-novine.nn.hr/clanci/sluzbeni/2026_11_132_1584.html)).
- Prices in euro as in the file; a price that the file marks as a sale is marked here too.
- Left out: food, alcohol, tobacco, medicines, products for adults, toys and sets.

| chain | price file of | barcodes read |
|---|---|---:|
| Drugstore A | 2027-01-02 | 38,671 |
| Drugstore B | 2027-01-02 | 75,792 |
| Supermarket C | 2027-01-02 | 19,543 |
| Hypermarket D | 2027-01-02 | 22,613 |

## Limits

- Shelf prices of one branch per chain: other branches can differ. No loyalty prices, no coupons and no stock are used.
- A match is made by barcode and by reading the names against each other. Two chains that write a wrong barcode and a vague name can still slip through; the kind of product is read from short Croatian names by fixed rules ([matching](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/docs/matching.md)).

## Use

Code PolyForm Noncommercial 1.0.0, data CC BY-NC 4.0 with attribution to SteadyData (see [LICENSE-DATA.md](https://github.com/siddharthkumarx/cross-store-price-comparison/blob/main/LICENSE-DATA.md)). Chain and product names belong to their owners. Questions about an entry: [hello@steadydata.co](mailto:hello@steadydata.co).
