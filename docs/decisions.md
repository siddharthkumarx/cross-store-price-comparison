# Decisions

Numbered, newest last. Each: the decision, why, and what follows from it. A
decision is changed by a new entry that supersedes it, not by editing history.
"F1" is the store monitor
[ecommerce-price-monitor](https://github.com/siddharthkumarx/ecommerce-price-monitor),
whose decisions and incidents are referenced as F1 D-nnn and F1 INC-nnn.

D-001 to D-027 belong to the first version, which compared US beauty stores (branch
`v1-us-beauty`). Of these, D-003, D-004, D-008, D-012, D-019, D-020 and D-021 still hold;
D-028 onwards describe the comparison of today.

## D-001 - Stack: F1's, reused where it is proven (2026-11-20)

Python 3.12 with uv (`uv.lock` committed, CI uses `uv sync --locked`); httpx,
Protego (robots.txt with wildcards), Pydantic, DuckDB, PyArrow, PyYAML, Jinja2;
ruff, mypy (strict), pytest, pip-audit, gitleaks; Actions pinned by commit SHA.
Same versions as F1 on 2026-11-20. Code taken from F1 keeps its behaviour and its
tests: the polite client (`polite.py`), the witness parsers, the content screen,
validation, SCD2 history, status and badges, the schedule gate and the watchdog.
What is new is written and tested here: GTINs, matching, precision, comparison.

## D-002 - The vertical is chosen by recon numbers (2026-11-20, owner rule)

One vertical is compared. It is the one whose recon evidence meets all of:

1. **At least 8 retailers pass recon**: US shop (`/meta.json` country `US`), USD
   proven on a product page, Shopify catalog readable, robots.txt allows the paths
   used, no challenge or block and no 429 retry in any recon run, multi-brand (at
   least 5 vendors and no vendor above 50 % of products), no more than 5 % excluded
   products.
2. **Overlap of at least 30 % across at least 3 of them.** Measured per retailer
   as the share of its products that at least one other passing retailer also
   sells (GTIN match where known, otherwise brand + MPN/SKU or a high-scoring
   brand-scoped title match, confirmed by GTIN probes on a sample). The rule holds
   when 3 or more retailers each have at least 30 %. The number of products sold
   by 3 or more retailers is reported next to it.
3. **GTINs for most variants**: more than 50 % of sampled variants across the
   passing retailers carry a valid, unrestricted GTIN (product `.js` barcode or
   JSON-LD `gtin*`).

Ties or several passing verticals: the one with more retailers at 30 % overlap,
then the higher GTIN share. Candidates tested: outdoor gear, cycling, coffee
equipment, kitchenware, audio/hi-fi, pet supplies, board games, skincare. Every
retailer kept or dropped is listed with its evidence in `docs/sources.md`.

## D-003 - Live checks only on GitHub Actions, started by hand (2026-11-20)

The development sandbox cannot reach retailers, and production runs on
GitHub-hosted runners, so recon runs there too: same network, same IP reputation.
`.github/workflows/checks.yml` runs on `workflow_dispatch` only (never on a push
or a tag: F1 INC-008 re-ran a check by moving a tag). It reads
`checks/request.yml` and commits `checks/results/<id>/`; an existing id is refused,
so evidence is never overwritten.

Recon has two stages so that most candidates cost at most 6 requests:

- **stage 1** (`check: recon`): robots.txt, `/products.json` page 1, `/meta.json`,
  2 product `.js`, 1 product page;
- **stage 2** (`check: catalog`), for the verticals still in the running: the whole
  catalog up to a page cap, a stable random sample of product `.js` for unbiased
  GTIN coverage, named handles for overlap confirmation, 1 product page. The
  catalog identifiers (no descriptions, no images) are committed gzip-compressed so
  overlap is computed offline and reproducibly.

## D-004 - Politeness (2026-11-20, owner rules)

- One run is one job on one runner, recon included. Never split across runners:
  that would spread requests over more IP addresses and work around per-IP limits.
- At least 3 s between two requests to the same host (`MIN_HOST_GAP_S`, enforced
  by `PoliteConfig`; defaults 4 s + 0-3 s jitter), longer when robots.txt sets a
  `Crawl-delay`.
- One run-wide pace across all retailers (3 s + 0-1.5 s, F1's proven daily
  setting): Shopify throttles per client IP across shops (F1 INC-001, INC-005).
- A fixed request budget per retailer per run (D-005).
- F1's back-off: retries only on 429, 5xx and network errors; a 429 pauses the
  whole run for its Retry-After and slows the pace (F1 INC-004); Retry-After over
  120 s stops the retailer; 8 consecutive 429s halt the run; a challenge or block
  page stops the retailer at once and is never retried; 4 blocked hosts within
  120 s halt the run (6 for recon, whose candidates include non-Shopify sites that
  refuse automated clients outright).
- Identification: `cross-store-price-comparison/0.1
  (+https://github.com/siddharthkumarx/cross-store-price-comparison)`; robots.txt
  group `cross-store-price-comparison`, falling back to `*`.
- No logins, no proxies, no browser automation, no CAPTCHA or anti-bot bypass. A
  retailer that challenges is dropped, not retried another way.
- `country=US` on every request except robots.txt.

## D-005 - Daily budget: 45 minutes, fixed requests per retailer (2026-11-20, owner rules)

The daily run must finish in under 45 minutes. At F1's measured pace (about 4.5 s
per request including latency, F1 D-005 and daily runs since 2026-11-07) that is
about 500 requests at most; the budget is set well below so a throttled day still
fits. Per retailer: 1 robots.txt + up to `MAX_PAGES` catalog pages + up to
`GTIN_BUDGET` product `.js` + 1 product page. The concrete numbers are set from
the stage-2 catalog sizes of the chosen retailers and recorded here when the
retailer list is final. No new request starts after 38 minutes; the job times out
at 45.

## D-006 - Retailer drop rules (2026-11-20, owner rules)

A candidate is dropped when, in any recon run, it showed a challenge or block,
needed a 429 retry, or its robots.txt disallows a path we use; and in its latest
recon when it is not a readable Shopify catalog, not a US shop, not proven USD,
single-brand, a marketplace, or above the excluded-products share (D-007).
Marketplaces (the large general ones) and Google are never
candidates (a test checks the candidate file).

## D-007 - Excluded categories: product-level screen, retailer-level drop (2026-11-20, owner rules)

Alcohol, tobacco/vape, weapons, adult, cannabis/CBD and medicines are excluded.
F1's whole-word screen over title, product type and tags (never descriptions),
plus a medicines list, runs on every catalog. A multi-brand retailer can carry a
stray matching item, so matching products are dropped before anything is stored,
and a retailer whose matching share is above 5 % (`STORE_DROP_SHARE`) is dropped
as a seller of excluded goods. Harmless phrases ("wine glass", "medicine ball")
are allow-listed; reviewed false positives are listed by exact title in
`config/screen-review.yml`, as in F1 D-016.

## D-008 - GTIN normalisation (2026-11-20)

Every barcode becomes a GTIN-14: digits only, 8, 12, 13 or 14 long, left-padded
with zeros, valid GS1 check digit. Rejected: restricted-circulation and
variable-measure numbers (GTIN-13 prefixes 020-029, 040-049, 200-299; indicator
9), coupon ranges (980-999) and all-zero bodies, because those numbers are
assigned by a store, not by the brand, and two retailers can use the same one for
different items. Sources: product `.js` variant `barcode` first, JSON-LD `gtin*`
second. A product whose two sources disagree keeps the `.js` value and the
disagreement is counted. Since 2026-12-22 (D-022) a number typed to fill the field is
rejected too: one digit repeated, or digits in counting order (012345678905).

## D-009 - Matching tiers (2026-11-20, owner rules)

1. **GTIN exact** on GTIN-14.
2. **Brand-scoped MPN/SKU**: brands normalised (case, punctuation, legal suffixes,
   an alias table for known spellings); SKUs normalised (upper case, no spaces,
   dashes, dots or slashes). A SKU counts as a manufacturer part number only if
   it is at least 4 characters with at least one digit, is not the variant id or
   a GTIN, and is not shared by different products within one retailer. Equal brand
   and equal normalised SKU at two retailers is a candidate pair.
3. **Fuzzy**: equal brand; model tokens (title minus brand words, stop words and
   colour words) compared with a weighted overlap in which number-bearing tokens
   (model numbers, sizes) must agree; variant options compared; price ratio
   outside 0.5-2.0 lowers the score. Output: a score from 0 to 1.

Only high-confidence pairs are compared (thresholds from D-011); the rest are
written to `possible_matches.csv` and never compared. A product has at most one
offer per retailer.

## D-010 - GTIN cache and weekly refresh (2026-11-20, owner rule)

Barcodes are not in `/products.json`, so each costs one product `.js` request.
They are fetched once per product and cached in `data/gtin/cache.csv`
(retailer, product, variant, GTIN-14, source, fetched date). Each run spends at
most `GTIN_BUDGET` probes per retailer: first on products another matcher pairs
with a product elsewhere and that have no cache entry, then on entries older than
7 days. Daily prices always come from `/products.json`, never from the cache.

## D-011 - Matching precision is measured blind and in public (2026-11-20, owner rule)

- **Ground truth**: offer pairs at two retailers whose GTINs are equal (true
  match) or both known and different (true non-match).
- **Blind run**: tiers 2 and 3 run on the same offers with every GTIN hidden.
- **Precision** = predicted pairs that are true matches / predicted pairs where
  both GTINs are known. **Recall** = true matches the blind matchers found / all
  true matches. Both are published with their counts, the date and the run in
  `data/precision/`.
- **Thresholds**: the tier-2 and tier-3 thresholds are the lowest scores at which
  blind precision is at least 98 % on at least 100 evaluated pairs; until that is
  reached, only GTIN pairs are compared.
- **Manual check**: 100 compared pairs that are not GTIN-verified (or all, if
  fewer), drawn by a stable random sample, are checked by reading both retailers'
  product names, options, SKUs and prices against written criteria;
  each verdict and its reason is committed (`docs/precision.md`).
- The same procedure re-runs every day, so the number on the dashboard is always
  the latest measurement. It must be honest and reproducible because it later backs
  the "your price vs competitors" claim on steadydata.co.

## D-012 - Facts only (2026-11-20, owner rule)

Prices are compared as numbers: lowest price, spread percent, price index. No
words that judge a retailer or a price ("MAP violation", "overpriced", "too
expensive", "cheapest store"). Colours carry direction only (lower, higher), and
every coloured value has a text label.

## D-013 - "Your price vs competitors" is a labelled demo (2026-11-20)

Any compared retailer can be picked as "your store". Its price index per brand is
the median, over products it shares with at least one other retailer, of its price
divided by the median price of the others, times 100; products more than 5 % above
or below are listed. It is labelled as a demo on public data on every surface.

## D-014 - What is kept (2026-11-20, owner rules)

Kept: retailer, product and variant ids, handle, brand (vendor), product type,
product and variant titles, options, SKU, GTIN, prices, compare-at prices,
availability. Never kept: descriptions, images, reviews, personal data. Raw
response bodies are parsed in memory and dropped.

## D-015 - A retailer's whole catalog must fit the daily page budget (2026-11-20)

A comparison needs every product of every compared retailer every day, and
`/products.json` is the only request that returns them (250 per page). The daily
budget allows `MAX_PAGES` = 16 pages per retailer, so a retailer is selected only
if its published catalog (`/meta.json` `published_products_count`) is at most
4,000 products. Larger catalogs (an audio store with 25,001, a coffee store with 8,704,
a beauty store with 6,241 in `recon-001`) would either blow the 45-minute run or be
compared on a partial catalog, which makes "lowest price" untrue. They are listed
in `docs/sources.md` as "catalog too large for the daily budget".

Effect on `recon-001` (103 candidates, 52 passed stage 1): retailers that pass and
fit, per vertical: skincare 11, audio/hi-fi 7, coffee equipment 6, kitchenware 6,
board games 4, cycling 2, pet supplies 1, outdoor gear 0. Only skincare can meet
D-002's 8 retailers; audio/hi-fi gets stage 2 as well, for comparison.

## D-016 - Vertical: skincare, 13 retailers; a 429 is not a drop reason on its own (2026-11-20, owner decision)

Recon evidence (`recon-001` to `recon-004`, offline analysis in `checks/analysis/`):

- **Skincare** has 13 retailers that pass every stage-1 and stage-2 rule and fit the
  daily page budget; 79 to 90 % of sampled variants carry a valid GTIN.
- In `recon-004` five of them (Beauty store B, Beauty store C, Beauty store H and
  the candidates Beauty candidate 8 and Beauty candidate 14 in `docs/sources.md`)
  answered HTTP 429 on `/products.json` page 3 or 4 until
  the retries ran out. It was the second full read of each catalog within 30
  minutes; `recon-002` had read the same catalogs without a single 429. Under D-006
  as written (any 429 retry in any recon run drops a retailer, a rule taken from
  F1) they would be dropped, leaving 8 retailers whose overlap is at most 15 %.
- **Overlap** (D-002 rule 2) is not met: with all 13, only Beauty candidate 8
  (29 % at the strict 0.8 name cut-off, 40 % at 0.5) and Beauty candidate 14 (20 % /
  30 %) reach about 30 %; the third is Beauty store A (16 % / 22 %). The retailers span
  clean, Korean and luxury beauty, which share few brands (34 of 859 brands are sold
  by 3 or more of them).
- **Audio/hi-fi** has more overlap among headphone shops (31-46 % for three of them
  at a 0.6 cut-off) but only 7 retailers within the budget and GTINs on 27 % of
  sampled variants, so its matching precision could not be measured against GTINs.

Owner decision: skincare with the 13 retailers. A 429 is rate limiting, which F1's
back-off handles; the owner rule for this project drops a retailer that
**challenges** (CAPTCHA, anti-bot page, block). Supersedes the 429 line of D-006:
a retailer that needed 429 retries in recon is kept only if a later re-test, one
catalog read after a cool-down of at least 90 minutes, passes without a 429;
otherwise it is dropped. The overlap shortfall is stated wherever the vertical is
described, and the daily runs measure the real overlap with GTINs as the cache
fills.

## D-017 - Daily request budget for the 13 skincare retailers (2026-11-20)

From the stage-2 catalogs (`recon-002`, `recon-004`): the 13 catalogs take 59
`/products.json` pages in all (1 to 9 per retailer, `MAX_PAGES` stays 16). With
`GTIN_BUDGET` = 20 product `.js` probes per retailer, one robots.txt and one
product page each, a run makes at most 59 + 260 + 13 + 13 = **345 requests**. At
F1's measured 4.5 s per request including latency and pacing that is about 26
minutes, inside the 38-minute request window of the 45-minute job, with room for
F1-style 429 cool-downs. Over 7 days the probes reach 140 products per retailer,
enough to keep every compared product's GTIN fresh weekly and keep filling the
cache with the shared-brand products.

## D-018 - Re-test outcome: 11 skincare retailers (2026-11-21)

`recon-005`, one catalog read each after a 90-minute cool-down (D-016): Beauty
stores B, C and H passed without a 429 and are kept. Beauty candidate 14 (429 at
page 6) and Beauty candidate 8 (429 at page 4) throttled again and are dropped. The compared list is 11 retailers.

Numbers for the 11, from the committed catalogs and probes of `recon-002` to
`recon-005` (offline, `python -m crossprice.overlap`):

- GTINs: 93 % of probed variants carry a valid GTIN; 92 GTIN-verified pairs already
  exist among the probed products.
- Overlap (D-002 rule 2) is **not met**: the highest shares of a retailer's products
  also sold by another of the 11 are Beauty store F 15 % (24 % at a 0.5 name cut-off)
  and Beauty store A 12 % (16 %); the rest are at 1 to 7 %
  (`checks/analysis/overlap-final.md`). The two retailers with the most overlap in
  `recon-002` are the two that throttled.
- Name matches checked against GTINs: 52 of 54 the same item at score 0.9 or more,
  88 of 95 over all scores from 0.5. Too few cases for a threshold yet (D-011 needs
  100 at 98 %); the daily runs gather them.

Consequence: the comparison starts small (barcode pairs only, until the blind test
clears a name threshold) and grows as the GTIN cache fills. The README and the
dataset card state the overlap shortfall.

## D-019 - On-time trigger: cron-job.org with `slot: auto` (2026-11-22, owner decision)

- **Trigger:** cron-job.org calls `POST
  https://api.github.com/repos/siddharthkumarx/cross-store-price-comparison/actions/workflows/daily.yml/dispatches`
  with headers `Authorization: Bearer <token>` and `Accept:
  application/vnd.github+json` and the fixed body
  `{"ref":"main","inputs":{"slot":"auto"}}`, in UTC at `43 7 * * *`. No VPS and
  no other server. The token is fine-grained, this repository only, Actions read
  and write, 90 days.
- **Why `auto`:** a simple cron service cannot put the slot time in the body, and
  the explicit form (`2026-11-22T07:43Z`) needs it. `auto` means the active slot
  (`active_crons()`) within 10 minutes of now, before or after; none means skip
  with a one-line reason and no run. A resolved slot then takes exactly the
  explicit-slot path of the gate: EARLY wait, at most one pipeline run per slot,
  `dispatch.by` "" = the on-time trigger. The run records the resolved slot, not
  `auto`. `check` and empty keep their meaning.

## D-020 - License terms live in the templates, and a test guards them (2026-11-27, owner decision)

- **Terms:** from 27 Nov 2026 the code is under the PolyForm Noncommercial License
  1.0.0 (`LICENSE`) and the data under CC BY-NC 4.0 with attribution to SteadyData
  (`LICENSE-DATA.md`). Earlier copies keep their earlier terms, recorded only in
  `LICENSE-HISTORY.md`.
- **Why:** commit b76a667 changed the rendered `README.md` and `data/README.md`, but
  both are rewritten by every daily run from `templates/README.md.j2` and
  `templates/DATASET_CARD.md.j2`, which still had the earlier terms. The run of
  2026-11-27 (c9cf337) rendered them back.
- **What follows:** license wording is changed in the templates and then rendered
  with `python -m crossprice.readme`, never in the rendered files alone. The
  dataset card's front matter says `cc-by-nc-4.0`, and the dashboard footer
  (`src/crossprice/site.py`) states both licenses. `CITATION.cff` and
  `pyproject.toml` say `PolyForm-Noncommercial-1.0.0`. A test
  (`tests/test_repo_hygiene.py`) fails if the earlier terms appear in any tracked
  text file other than `LICENSE-HISTORY.md`, and the README, dataset card and
  dashboard tests check that the current terms are rendered.

## D-021 - The daily run does not retry a 429; a store that refuses two runs in a row rests 7 days (2026-12-16, owner rule)

- **Rule (owner):** a 429 means slow down, never retry harder. A store that keeps
  refusing is rested the F1 way (F1 D-080): 7 days, shown as resting, with the share of
  stores read counted on the stores that are not resting.
- **No retry:** in the daily run, a store's first 429 stops that store for the run
  (`throttled: http 429, not retried this run`). It frees its read slot for a store not
  yet asked. The 429 still counts for INC-007's pause (3 stores in a row) and halt (5
  stores in a row). In the probe phase it ends that store's probes and keeps its
  catalog, as INC-007 does. Recon and checks keep F1's back-off (D-004).
- **Rest:** a store that answered 429 in 2 runs in a row rests 7 days from the second.
  Only runs that asked it something count. Runs inside its rest are not counted, and
  the count starts again after a rest. A resting store gets no request at all. The run
  record lists it under `retailers_resting` with the end of its rest, and the dashboard
  shows it as "resting until …". `retailers_total` and `retailers_ok` count the stores
  asked, so a run reads "7 of 7, 4 resting", not "7 of 11". The rest is computed only
  from `data/runs.jsonl` (`crossprice.rest`), so every run and test gets the same answer
  from the same records. The 7 days, the resting label and the share on non-resting
  stores follow F1 D-080. The trigger of two runs in a row is set here from the records
  of INC-008.
- **Why:** INC-008. Across every daily run so far, no store that answered 429 was read
  completely in that run (60 store-runs, 219 answers of 429). Retries only added
  requests to stores that had asked us to slow down. They held the read slots and
  produced the five-store streak that halted the 15 Dec runs with 0 of 11 read.
- **Unchanged:** the per-store pace (4 s + 0-3 s, never below 3 s), the run-wide interval,
  one run a day, the pause and halt thresholds, no proxies. Resting is not dropping:
  keeping or dropping a store that keeps refusing stays the owner's call under D-016
  and D-018. Supersedes, for the daily run only, D-004's retries on 429 and INC-007's
  "backs off and gives up after its retries".

## D-022 - A shared barcode is strong evidence, not the truth; a pass bar before any claim (2026-12-22, owner rule)

- **Rule (owner):** wrong matching is what buyers complain about most in price apps. We
  promise nothing about our matches until a person has read enough of them.
- **Name check:** a pair is compared only when the two names agree, also under one
  barcode. Names that state different products hold the pair as `conflict`; a size or a
  count that only one store states holds it as `size not stated`. Both are listed with
  the reason in `data/latest/held.csv` and never get a price gap. A group of three or
  more stores is compared only when every pair in it agrees. When in doubt it holds: a
  word it does not know, in one name only, is a conflict. Rules and cost:
  [precision.md](precision.md#the-name-check).
- **Pass bar:** for each matcher on its own at least 200 pairs read by a person, at least
  98 % the same product with "unsure" as wrong, and a lower 95 % limit of at least 95 %.
  Computed by `crossprice.passbar` from the filled sheet, never typed in. Until all three
  pass, `tests/test_match_claims.py` fails the build on any public text that calls the
  matches proven, verified or checked.
- **Why the check sheet mixes in close calls:** pairs a matcher is sure of say little about
  where it breaks. Half of the sheet is the refused pairs that came closest.
- **Unchanged:** what is read from the stores, the pace, the rest rule (D-021), robots, the
  data checks, and D-011, which decides each day whether the part-number and name
  matchers are used. Held pairs keep their place in the weekly barcode refresh, so the
  daily read is the same as before.
- **Supersedes:** "treated as ground truth" for barcodes in D-011's method, and the
  100-pair manual check as the basis of any claim.

## D-023 - Equal names are no proof when the prices are far apart (2026-12-23)

- **Rule:** a pair whose names agree is still held as `size not stated` when even the closest
  of its prices, with or without a sale, are too far apart. Without a size in either name:
  more than 10 % for the name matcher, 25 % for a part number, 50 % for a barcode. With the
  same size in both names the name matcher allows 20 %.
- **Why:** the truth set ([precision.md](precision.md#the-truth-set)) counts pairs that are
  different for sure. Most of the wrong ones by name were one text at two prices in one
  store: a small and a large jar, a case for two phones. No rule on words can tell those
  apart. The real pairs of the check sheet lie closer together: of 709 without a size, 650
  are within 10 %.
- **What it costs:** about 50 of the 733 pairs the name matcher proposed on the first sheet,
  real sales among them. A sale is measured against the price before it where the store
  states one.
- **Where only the page address or the part number tells:** the condition is read there too.
  For the name matcher another size or another model code in both addresses, "women" or a colour
  in one, or a plug, a generation or "wireless" that only the part numbers state, is a conflict;
  other words in one address only count when the prices differ.
- **Open to the owner:** the limits are set on the careful side. A wider one brings pairs
  back; the truth set says how many wrong ones come with them.
- **Unchanged:** what is read from the stores, the pace, the rest rule, the pass bar (D-022)
  and the daily switch of the matchers (D-011).

## D-024 - Names that agree are looked for, not only scored (2026-12-23)

- **Rule, for the part number and the name matcher:** every two listings of two stores and one
  brand whose names agree when they are read are candidates, with a score of 0.9 or more before
  the price counts. They come before any pair whose names do not agree, whatever its score.
  Between two that agree the closer price decides. A product that a store lists twice, with the
  same words at the same price, is one candidate and no tie.
- **A name that one store sells at two prices is held** by the name matcher, also when the
  other store asks exactly one of the two: a price is no proof.
- **Why:** the score counts words as they stand. "50 ml" shares none with "1.7 fl oz", nor
  "KR 800S" with "KR 800 S", so the right partner was never looked at, or a refill with the
  same words came first. In the [truth set](precision.md#the-truth-set) this was most of what
  the name matcher missed on a full shelf.
- **What it costs:** pairs of a name that a store has at two prices, for example on sale and
  at full price with no price before the sale stated.
- **Unchanged:** the product pages read each day for a barcode are still planned from the score
  alone (`candidate_pairs`), so no store sees a difference. The daily switch of the matchers
  (D-011) and the pass bar (D-022) stay as they are.

## D-025 - What one name says more, and part numbers without a digit (2026-12-23)

- **Rule, a word in one name only:** it still refuses the pair, unless three things answer it.
  The word only describes, the two prices are equal (within 2 %), and no store sells the two
  names as two products.
  - Between names alone only words for the kind of device describe: "flagship", "integrated",
    "heat exchanger".
  - Under one part number that comes from the maker, so do a year, the pins of a plug and any
    word that names no product type, no shade, no accessory and no other member of a line.
  - Under one barcode nothing changes: there the price of a wrong pair is the highest, because
    these pairs reach the published files.
- **A size or a count that only one name states** holds the pair as before, at any price.
- **Rule, part numbers:** four letters or more without a digit count as a part number too, when
  each store has it on one product only, the names agree, and it says at least three characters
  that one of the two names does not. A number that only repeats the name is every store's own
  word for the product, not the maker's.
- **Spellings:** "ear pads" and "ear cushions", "pre-amp" and "preamp", "dual" and "double
  boiler" are one word each. Two boilers of another kind are a conflict.
- **Why:** two readers who saw neither the matcher nor its reason called 139 of the first
  sheet's close calls the same product. These rules answer the ones that names can answer.
- **How it was tried:** no count of wrong pairs in the
  [truth set](precision.md#the-truth-set) may rise. Three details that raised one were taken
  back: "dual boiler" and "high-end" as describing words, and a printed part number next to
  another model number.
- **Unchanged:** what is read from the stores, the pace, the rest rule, the pass bar (D-022)
  and the daily switch of the matchers (D-011).

## D-026 - What only the part numbers say, and "premium" (2026-12-23)

- **Rule, for the name matcher:** two listings of one name are a conflict when
  - one part number names a colour or a finish, in full or in short ("-SILVER", "-BLK",
    "-MintGlow"), and no name, no option, no page address and not the other part number says it;
  - both part numbers are of one maker's form and differ: built alike, beginning alike, with
    another digit in one group ("300-AX-4016-00" and "300-AX-4017-00");
  - one part number has two letters that mean a colour to its store. "-SL" says nothing by
    itself, but on every other product of the brand that has it the store writes "Silver".
- **Rule, for the barcode and the part number matcher:** "premium" in one name only is no
  longer a word that describes. It praises one product and names the better of two others.
  Under a part number of the maker, one price and the shelves may still answer it (D-025).
- **Why:** two readers who saw neither the matcher nor its reason read the pairs that came in
  after the first sheet. They called none of them wrong, but most of those they could not
  decide had one of the first two causes. Behind the second was a real mistake: the maker gives
  a new revision a new number, and the stores print the old name. "Premium" was behind 348 of
  the 368 pairs with one fact changed that still passed in the
  [truth set](precision.md#the-truth-set).
- **What it costs in the files we hold:** 36 of 1,090 pairs of the name matcher, many of them
  probably right (a product sold in one colour only), and 6 of 254 pairs of the part number
  matcher.
- **Not a reason:** two letters at the end of a number that the shelf does not explain. Every
  store has its own, and about 40 pairs that are right would go with them.
- **A store's own shelf is asked by name only**, not by part number: its two products always
  have two numbers.
- **Unchanged:** what is read from the stores, the pace, the rest rule, the pass bar (D-022)
  and the daily switch of the matchers (D-011).

## D-027 - What a fresh reviewer got past the rules (2026-12-23)

A reviewer who had seen nothing of the work tried for an hour, with real names, to get two
different products called the same. They brought 140 pairs of 28 causes, each made of two listings
of one store. The causes, not the pairs, are rules now:

- **How a thing is built, a colour, a model code** ("wireless", "reference", "steel") in one name
  only, under one barcode or part number: only at one price (within 2 %). A headset for $60 and
  the same name with "Wireless" for $90 are two products. So is a word that one of the two names
  spells with one other letter.
- **The kind of device** (D-025) describes only in front of the device's own word or behind a mark:
  "Axon | Hybrid IEM". "Axon 5 Gaming" is another model than "Axon 5".
- **A choice at the end of a title is an option:** "Axon Pad - King" and "Axon Pad [California
  King]". Options are compared one by one, not as a bag of words.
- **A note on one option only** ("Translucent (Luminous)") names another shade when the product's
  other options have none. A store that describes its shades describes them all.
- **Two part numbers can say two products whatever the barcode says:** each names another colour,
  one adds a word that only its own name adds too, or the maker numbers both.
- **Two page addresses that each say something else** ("base-round", "base-diamond"), two model
  codes, or other letters at the end are a conflict for all three matchers. A size, a set or
  another model that only one address says counts when the prices differ, now under one barcode or
  part number too. At one price it does not: a page that was made for the model or the harvest
  before keeps its address. A colour there counts between names alone at one price as well, as it
  does in a part number (D-026), because two colours of a thing mostly have one price.
- **What a thing comes with is not the thing:** "Headphones with Amplifier" and "Headphone
  Amplifier". A "+" between two words that the other name writes side by side adds something.
- **Brands:** a word of the trade ("audio", "coffee") does not make two makers one, and a brand
  hides no word of the name: "Maple Checkers" by "Maple Harbor" is still a set of maple.
- **Listed twice** (D-024) is a product only when the part numbers and the page addresses of its two
  pages do not tell them apart either. Otherwise the store sells two things under one name
  ("phone-case", "phone-case-lens-kit"), and between names alone the pair is held, whatever the
  other store writes.
- **Tried and taken back:** to hold a pair of names for a size, a set or a model in one address at
  one price too. In the truth set that caught 3 more wrong pairs and refused 1,968 more right ones.
- **The truth set had the same blind spot.** It took two options of one product with the same
  words in another order ("S / XL / S", "S / S / XL") for a store's own double, and so it did
  with two pages of one name whose addresses each say another word ("card-wallet-black",
  "card-wallet-natural"). They are different for sure and count as wrong now, in the numbers of
  22 December too: 1,699 more by name, 1,653 more by barcode or part number.
- **What it costs in the files we hold:** 5 of 248 pairs of the part number matcher, 4 of 1,054 of
  the name matcher, none of the barcode matcher.
- **What still gets through** stands in [precision.md](precision.md#the-name-check), under "What it
  cannot see".
- **Unchanged:** what is read from the stores, the pace, the rest rule, the pass bar (D-022)
  and the daily switch of the matchers (D-011).

## D-028 - New source: price files that chains publish for software (2026-12-28)

The first version read the catalogs of US beauty stores. Fewer and fewer of them could be
read, and stores with the same products are rare among them: 51 products were left on
24 December. Twelve more US stores with several brands were looked at on 27 December and
none could be used.

Now four store chains in Croatia, from the price files that the law there has them publish
for software to read ([sources](sources.md)). In the first run 5,500 products stand at two
chains or more in our three groups, a hundred times as many.

What follows:

- Prices are in euro and the shops are in Europe, while a buyer's own report has his
  competitors in his country. The page and the README say so in their second sentence.
- The files hold no stock, so nothing is said about stock any more.
- One branch per chain, the same one every day, never a file dated in the future.
- Beauty, personal care and household only. No alcohol, tobacco or medicines.
- Matching starts from the barcode, which every file has. The part-number and name
  matchers of the first version are gone; the names are read to find contradictions
  ([matching](matching.md)).
- The run log starts again with the new source: 36 days of another comparison are not
  days of this one. The old log and data are in the branch `v1-us-beauty`.

**Undo:** the branch `v1-us-beauty` holds the first version with its data.

## D-029 - What holds a chain, and what holds the day (2026-12-28)

A chain is left out of the day when its page or file cannot be read, when the newest file
of our branch is older than 3 days, when it has under half of its last number of rows with
a barcode, or when its middle price moved by more than a quarter in one day or is under
half or over twice that of the others (a unit or a column changed, not the prices).

The day is held when fewer than three chains are left, or under half of the last number of
products. Then only the run record is written; the page keeps the last good prices and
says of which day they are (INC-008, INC-010).

One missing chain does not hold the day: three chains still compare most products, and the
page names the missing one. The alert issue opens for a held or crashed run, and when the
same chain is missing in two runs in a row.

## D-030 - Products by kind in plain English, never by brand (2026-12-28)

The owner's rule of 9 December (no store's or brand's own name on a public page) meets
short Croatian names here. So the page shows what the rules read from them: kind, size,
pieces, shade ("Lip gloss, 14 ml, shade 102"). A kind that no rule knows is left out and
counted. The names as published stay in `comparison.csv`, so that anyone can check a match.

## D-031 - The offer under the page is the website's, and the text reads without the layout (2026-12-30)

- The page and the README promised "a short email every morning". That is no plan of
  steadydata.co: the change report comes every day or once a week, with a Google Sheet that is
  updated after every delivery. A test holds both texts to these words.
- A label and its number stood side by side by their style alone, so a search engine read
  "Drugstore A €5.90Hypermarket D €1.99sale". The page is built with a space between them now
  (`site.apart`); it looks the same.

## D-032 - A still page tells its day, long lists are told by kind, and every number is counted twice (2026-12-31)

- **No "today".** The page, the README and the pictures are files. They stay the same until
  the next run, also when that run is late, held or missing. So each number names its day, and
  the words for it come from one place, `facts.py`, for the page and the README alike. A chain
  that is missing, a late run, an older price file and a price move that cannot be known are
  each said in one sentence.
- **Long lists are told by kind.** The page was 21 phone screens long and said "Hair dye"
  14 times in one list. Now one line holds the price moves of one kind at one chain in one
  direction, and the comparison has one line for each kind: the one with the widest gap. The
  rest folds behind a checkbox and its label, by style alone. A folded row stays in the text, so
  a search engine and a reader without a script get it. A browser that does not know the
  selector shows everything.
- **What the text holds, and what it does not.** Every price move and every new cheapest chain
  is in the text. Of the compared products the text holds one for each kind; all of them are in
  `comparison.csv` and in the search. The two lists of "your store" show the six widest lines
  and say so.
- **On a phone a table becomes cards** with the name of each column beside its value. No column
  is hidden.
- **Price moves and new cheapest chains are two numbers.** One price move can make a new
  cheapest chain, so one sum counted it twice.
- **Silence is no "nothing moved".** A chain that puts an older file back changed no price,
  neither on that day nor on the day when its newest file returns. Its moves are not counted,
  and one sentence says why. "No chain changed a price" is said only when every chain's moves can
  be known. Beside ten rises or more at one chain stands how many sale marks its file lost, if
  that explains them: when a sale ends, the price goes up again.
- **Counts are made from cents,** never from a gap that was rounded for the eye.
- **A set of two products is left out,** such as a razor with a gel. Its name does not say how
  much of the price belongs to which part. More of the same ("250 + 50 ml") is no set.
- **A price for members, with a coupon, in an app, online only, without the tax or in the old
  currency is never the price,** and a sale price above the shelf price leaves the row out:
  nobody can say which of the two is right.
- **The size column of a file sets a product aside, but not for make-up.** There one chain writes
  the weight with the packaging into its names, so 14 of the 19 pairs that the column threw out were
  the same product by their names. For make-up the size leaves the title instead.
- **The published numbers are counted again** by `scripts/recount.py`, which imports none of the
  page's code. It writes every sentence with a number again from the raw files and reports a
  number that is left over. The tests run it for 16 kinds of day, and change each number of the
  page, the README, the dataset card and the pictures, one at a time: each change must be
  noticed. Eleven numbers can only be held against the run log. No workflow runs it on the real
  files yet; it is run by hand. The first result, with 300 products checked by lot, is in
  `checks/results/compare-audit-0101/`.
- No check, hold, limit or pace was changed.
