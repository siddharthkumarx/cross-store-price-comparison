# Architecture

One scheduled GitHub Actions job reads four price files a day, finds the products that
two chains or more sell, and compares their prices. Everything it publishes is a small
file in git and a static page.

```
config/chains.yml
        │
        ▼
 reading.py ──► guard.py ──► compare.py ───────────► outputs.py ──► site.py
 robots.txt      file age     1 same barcode          comparison.csv  page
 list page       lost rows    2 scope (products.py)   held.csv        products.json
 one file a      price jump   3 names against each    changes/
 chain           too little     other (products.py)   runs.jsonl      readme.py, visuals.py
                 left: held   4 lowest, gap, index    status, feed    README and SVGs
```

## Modules (`src/crossprice/`)

| module | role |
|---|---|
| `chains.py` | Loads `config/chains.yml`: id, alias, kind, price list page, and a pattern for the one branch we follow. |
| `pricelists.py` | The dated files on a price list page, the newest one of our branch, and the rows of a file: encodings, delimiters, column names, prices, barcodes. |
| `reading.py` | One page and one download per chain, politely. |
| `polite.py` | robots.txt, pacing (at least 3 s per host, one run-wide pace), back-off, block detection, time budget. Every request goes through it. From the store monitor F1. |
| `gtin.py` | Barcode to GTIN-14: check digit, restricted prefixes, filler numbers. |
| `products.py` | What a chain's product name says: kind, amount, pieces, shade, strength; whether names contradict each other; what is out of scope ([matching](matching.md)). |
| `compare.py` | The comparison of a day, its summary, the changes since the last one, and the price index of a chain. Reads and writes `comparison.csv`. |
| `guard.py` | What must hold before a day is published (D-029). |
| `outputs.py` | Run log, status, badges, change files, public feed. |
| `schedule.py` | The daily slot as data, the gate and the watchdog's question. From F1. |
| `run.py` | The daily entry point and its exit codes. |
| `facts.py` | What the page and the README may say about the run they show: its day, missing chains, a late or held run, older files, which moves cannot be known (D-032). |
| `site.py`, `site_assets/` | The page: `page.html.j2`, `style.css`, `app.js` (the search only; the page works without it), fonts, icons, `sitemap.xml`, `robots.txt`. |
| `readme.py`, `visuals.py` | README, dataset card and SVGs, rendered from the latest run. |
| `alert.py` | Whether a run needs an issue, and its text. |
| `checks.py` | Tries a new chain on GitHub before it is added (`checks/request.yml`). |

## One day

1. **Gate.** The daily workflow asks `schedule.py gate` whether the slot is already
   filled; GitHub's scheduler can start hours late.
2. **Read.** For each chain: robots.txt, the price list page, the newest file of our
   branch that is not dated in the future (one chain publishes tomorrow's prices a day
   ahead), robots.txt of the file's host, the file.
3. **Guard, per chain.** Older than 3 days, under half of its last number of rows, or a
   middle price that jumped: the chain is left out of the day.
4. **Compare.** Same barcode at two chains or more, in scope, names that do not
   contradict each other, prices not more than three times apart.
5. **Guard, whole run.** Fewer than three chains, or under half of the last number of
   products: held. Nothing is written but the run record, and the page dates its prices.
6. **Publish.** Data, page, README and visuals in one commit, the page on GitHub Pages.

Exit codes: 0 published with every chain, 2 published without one, 3 held, 1 crashed.

## Data

| file | content |
|---|---|
| `data/latest/comparison.csv` | one row per compared product, a price, a sale mark and a name per chain |
| `data/latest/held.csv` | set aside: one row per chain and product, with the reason |
| `data/changes/YYYY/YYYY-MM-DD.csv` | price moves and new cheapest chains |
| `data/runs.jsonl` | one line per run: chains, files, counts, checks, holds |
| `data/status.json`, `data/badges/` | computed from the run log only |
| `data/public/feed.json` | the `steadydata.feed/v1` envelope |

Prices are integer euro cents in the code and two decimals in the files.

## Workflows

| workflow | when | what |
|---|---|---|
| `daily.yml` | 07:43 UTC | the run above, then the page |
| `watchdog.yml` | 10:19 and 15:19 UTC | starts a run that did not start, and opens an issue |
| `ci.yml` | every push | commit messages, ruff, mypy, pytest, gitleaks, pip-audit |
| `checks.yml` | by hand | a live check of a new chain |
