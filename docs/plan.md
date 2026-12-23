# Plan

Numbered build items. Status: `done`, `in progress`, `next`, `later`.

## Phase A - architecture and recon

1. `done` Architecture, decisions and this plan (`docs/architecture.md`,
   `docs/decisions.md`).
2. `done` Reuse F1's polite client, witness parsers and content screen; add the
   GTIN rules, a 3 s per-host floor and a medicines category (with tests).
3. `done` Two-stage recon and the `checks` workflow (`workflow_dispatch`, one
   runner, results committed to `checks/results/<id>/`).
4. `done` Stage 1 recon over 103 candidates in 8 verticals (`recon-001`): 52 passed; only skincare had 8 or more that fit the daily page budget (D-015).
5. `done` Stage 2 catalogs for skincare and, for comparison, audio/hi-fi
   (`recon-002`); 12 more clean-beauty candidates (`recon-003`, 3 passed); GTIN
   probes on overlap candidates by score band (`recon-004`); re-test of the five
   throttled retailers (`recon-005`, three kept).
6. `done` Vertical: skincare, 11 retailers (owner decision D-016, outcome D-018;
   overlap below the D-002 bar); `docs/sources.md` and `config/retailers.yml`
   generated from the evidence.

## Phase B - build

7. `done` Collect: catalog pages, GTIN probes within the budget, currency proof,
   content screen; request budget fixed in D-005 from the stage-2 numbers.
8. `done` Validate: `OfferRow`, normalisation, batch guard (from F1).
9. `done` GTIN cache with weekly refresh.
10. `done` Matching: GTIN, brand-scoped MPN/SKU, fuzzy with scores; product groups;
    `possible_matches.csv`.
11. `done` Precision: blind evaluation, thresholds, `data/precision/`; the
    100-pair manual check in `docs/precision.md` (2026-11-21: 97 of 100).
12. `done` Compare: `comparison.csv` (lowest price, spread), changes (price moves,
    new lowest retailer, stock-outs).
13. `done` Store: DuckDB SCD2 offer history, snapshot, monthly Parquet release.
14. `done` Outputs: `status.json`, badges, `runs.jsonl`, `data/public/feed.json`.
15. `done` Workflows: `daily.yml` (quiet minute, `slot` input, gate, 45-minute
    job, alert issue), `watchdog.yml`, CI.
16. `done` "Your price vs competitors" demo.
17. `done` Dashboard on GitHub Pages in the SteadyData light system (self-hosted
    font subsets, WCAG AA, 390 px, reduced motion).
18. `done` `docs/incidents.md` kept from the first live run on (INC-001 to INC-004).

## Phase C - README and polish (after 2-3 real runs)

19. `done` README template rendered every run; hero and pipeline SVGs (still and
    animated, Playwright test); social preview 1280 x 640; LinkedIn video
    1080 x 1080.
20. `done` SEO/GEO: quotable first sentence, H2s as real searches, comparison
    table (Prisync, Price2Spy, checking by hand), dated numbers linked to runs,
    `docs/repo-settings.md`, `CITATION.cff`, dataset card.
21. `done` On-time trigger with a fixed body: `slot: auto` (D-019); cron-job.org
    settings in `docs/maintainers.md`, "On-time trigger".

## Phase D - matches we can prove

22. `done` Name check on every pair, `held.csv`, the check sheet and the pass bar
    (D-022, 2026-12-22).
23. `done` The rules tried on pairs whose answer is known without a person: the
    [truth set](precision.md#the-truth-set), what it found, and what a fresh reviewer got past
    the rules (D-023 to D-027, 2026-12-23).
24. `open` A person reads the check sheet of 23 Dec 2026, 200 pairs a matcher;
    `data/precision/checked.json` is written from it. Each of the three matchers has enough
    pairs on it (barcode 206, part number 243, name 1,050). Until all three have passed, no
    claim about the matches.
25. `open` The second category: [second-category.md](second-category.md). Starts with the
    owner's choice and terms check.
