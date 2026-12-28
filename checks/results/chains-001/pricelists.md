# Price list check `chains-001`

- purpose: The four chains of config/chains.yml: is there one price file a day for our branch of each, how many of its rows carry a usable barcode, and how many products do the chains share?
- started: 2026-12-28T07:41:55+00:00, finished: 2026-12-28T07:43:02+00:00
- run: https://github.com/siddharthkumarx/cross-store-price-comparison/actions/runs/52249995827

| chain | file date | rows | with barcode | on sale | problem |
|---|---|---:|---:|---:|---|
| Drugstore A | 2026-12-28T04:01+01:00 | 39352 | 38737 | 1771 | - |
| Drugstore B | 2026-12-28T06:01+01:00 | 77714 | 74950 | 2453 | - |
| Supermarket C | 2026-12-28T05:26+01:00 | 21241 | 19535 | 2207 | - |
| Hypermarket D | 2026-12-28T07:30+01:00 | 0 | 0 | 0 | StoreStopped: http 404 |

**6810 barcodes stand in two chains or more.** Same price: 1089. Median gap: 0.058.

| pair | shared barcodes |
|---|---:|
| Drugstore A + Drugstore B | 4234 |
| Drugstore A + Supermarket C | 2135 |
| Drugstore B + Supermarket C | 1431 |
