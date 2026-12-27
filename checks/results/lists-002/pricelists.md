# Price list check `lists-002`

- purpose: Can shops that must publish their price list for software (Croatia, Official Gazette 132/2026) replace the shops of today, most of whose Terms forbid robots? One price list page and one file per shop: rows, usable barcodes, products they share. Second round: lists-001 without dm, which refused GitHub's address (http 403), and with the daily list of Kaufland, whose page showed one old file only.
- started: 2026-12-27T11:38:44+00:00, finished: 2026-12-27T11:39:50+00:00
- run: https://github.com/siddharthkumarx/cross-store-price-comparison/actions/runs/52102825209

| shop | file date | rows | with barcode | on sale | brands | problem |
|---|---|---:|---:|---:|---:|---|
| Bipa | 202612270401 | 39353 | 38738 | 1771 | 825 | - |
| Mueller | 202612270608 | 42723 | 40415 | 2242 | 4629 | - |
| Konzum | 202612270527 | 8860 | 7945 | 933 | 1059 | - |
| Kaufland | 202612280730 | 18779 | 18402 | 1685 | 2741 | - |

**9100 barcodes stand in two shops or more.** By number of shops: {'2': 7630, '3': 1271, '4': 199}. Same price: 1126. Median gap: 0.0766. Gap over 100 %: 262.

| pair | shared barcodes |
|---|---:|
| Bipa + Kaufland | 3119 |
| Bipa + Konzum | 932 |
| Bipa + Mueller | 4028 |
| Kaufland + Konzum | 2526 |
| Kaufland + Mueller | 1541 |
| Konzum + Mueller | 491 |
