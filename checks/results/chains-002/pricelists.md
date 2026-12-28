# Price list check `chains-002`

- purpose: The four chains of config/chains.yml: is there one price file a day for our branch of each, how many of its rows carry a usable barcode, and how many products do the chains share?
- started: 2026-12-28T07:44:06+00:00, finished: 2026-12-28T07:45:19+00:00
- run: https://github.com/siddharthkumarx/cross-store-price-comparison/actions/runs/52250299252

| chain | file date | rows | with barcode | on sale | problem |
|---|---|---:|---:|---:|---|
| Drugstore A | 2026-12-28T04:01+01:00 | 39352 | 38737 | 1771 | - |
| Drugstore B | 2026-12-28T06:01+01:00 | 77714 | 74950 | 2453 | - |
| Supermarket C | 2026-12-28T05:26+01:00 | 21241 | 19535 | 2207 | - |
| Hypermarket D | 2026-12-28T07:30+01:00 | 23154 | 22738 | 1947 | - |

**13372 barcodes stand in two chains or more.** Same price: 3337. Median gap: 0.0607.

| pair | shared barcodes |
|---|---:|
| Drugstore A + Drugstore B | 4234 |
| Drugstore A + Hypermarket D | 3490 |
| Drugstore A + Supermarket C | 2135 |
| Drugstore B + Hypermarket D | 2111 |
| Drugstore B + Supermarket C | 1431 |
| Hypermarket D + Supermarket C | 6106 |
