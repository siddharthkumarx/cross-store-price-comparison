# Price list check `lists-001`

- purpose: Can shops that must publish their price list for software (Croatia, Official Gazette 132/2026) replace the shops of today, most of whose Terms forbid robots? One price list page and one file per shop: rows, usable barcodes, products they share.
- started: 2026-12-27T11:33:01+00:00, finished: 2026-12-27T11:34:20+00:00
- run: https://github.com/siddharthkumarx/cross-store-price-comparison/actions/runs/52102065673

| shop | file date | rows | with barcode | on sale | brands | problem |
|---|---|---:|---:|---:|---:|---|
| dm | - | - | - | - | - | StoreStopped: blocked: http 403 |
| Bipa | 202612270401 | 39353 | 38738 | 1771 | 825 | - |
| Mueller | 202612270608 | 42723 | 40415 | 2242 | 4629 | - |
| Konzum | 202612270527 | 8860 | 7945 | 933 | 1059 | - |
| Kaufland | 202612080730 | 0 | 0 | 0 | 0 | - |

**4983 barcodes stand in two shops or more.** By number of shops: {'2': 4749, '3': 234}. Same price: 806. Median gap: 0.0606. Gap over 100 %: 61.

| pair | shared barcodes |
|---|---:|
| Bipa + Konzum | 932 |
| Bipa + Mueller | 4028 |
| Konzum + Mueller | 491 |
