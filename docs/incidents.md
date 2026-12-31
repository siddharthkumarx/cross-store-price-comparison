# Incidents

What broke, the evidence, the cause, the fix, and how a repeat is detected.
Newest last. INC-001 to INC-010 belong to the first version (US beauty stores, branch
`v1-us-beauty`). Incidents of the store monitor F1, whose fixes this project reuses,
are in [its incident log](https://github.com/siddharthkumarx/ecommerce-price-monitor/blob/main/docs/incidents.md).

## INC-001 - Commits showed as "Unverified" on GitHub (2026-11-20)

- **What happened:** the first commits were signed with an SSH key from the
  development environment that the owner's GitHub account does not hold. GitHub
  showed them as "Unverified" (API verification reason `unknown_key`), unlike the
  owner's other public repositories, whose commits are unsigned and carry no badge.
- **Fix:** signing switched off for this repository (`commit.gpgsign false`,
  `tag.gpgsign false`). The history was rewritten once with `git filter-repo`, which
  drops signatures and keeps authors, committers, dates and messages, and `main` was
  force-pushed while no live check was running. The two recon results that record
  the commit they ran on keep both SHAs (`git_sha`, `git_sha_before_rewrite`).
- **Verified:** the GitHub API reported verification reason `unsigned` for all 16
  commits on `main` after the push.
- **Detection:** the reason is visible per commit in the API
  (`commit.verification.reason`); a signed commit would show again as `unknown_key`.

## INC-002 - Five retailers throttled a second catalog read (2026-11-20)

- **What happened:** in `recon-004` Beauty stores B, C and H and two candidates
  that were later dropped (D-018) answered HTTP 429 on `/products.json` page 3 or 4
  until the retries ran out. It was the second full read of each catalog within
  30 minutes; `recon-002` had read the same catalogs without a 429.
- **Cause:** these stores limit deep catalog pages per client over a window of
  roughly half an hour. Pacing (3 s or more per host) was kept throughout; the limit
  is on repeated reads, not on speed.
- **Fix:** owner decision D-016: a 429 alone is rate limiting, not a challenge. Each
  of the five was re-tested with one catalog read after a cool-down of at least
  90 minutes (`recon-005`): three passed and are kept, two throttled again and are
  dropped (D-018). The daily run reads each catalog once per day, and the first
  daily run started more than 90 minutes after the re-test.
- **Detection:** retries and their causes are counted per retailer in
  `data/runs.jsonl`; eight 429s in a row stop the run, and a retailer that cannot
  be read is listed under `retailers_not_updated` and lowers `retailers_ok` in
  `status.json`.

## INC-003 - The first daily slot did not fire (2026-11-21)

- **Slot:** 07:43 UTC on 2026-11-21, the first scheduled slot of `daily.yml`.
- **What happened:** GitHub created no `schedule` run for `daily.yml` and none for
  `watchdog.yml` (10:19 UTC): no run, no queued run, read from the public Actions
  API at 10:51 UTC. Both workflows were `active`; manual runs and push-triggered CI
  ran normally all night.
- **Cause:** GitHub's scheduler delays or drops `schedule` events and gives no
  start-time guarantee. The store monitor F1 measured 7 to 10 hours of delay on
  every slot of the same account (F1 INC-009).
- **Fix:** the schedule rules of F1 INC-009 are ported. The daily gate
  (`python -m crossprice.schedule gate`) lets a dispatch that names its slot fill
  it, so an on-time external trigger can start each run at 07:43 UTC; GitHub's
  late event then skips. The watchdog's dispatch is marked `by=watchdog`. A slot
  now counts as late, not missed, when a good run starts later the same UTC day,
  and the on-time count starts with the first triggered slot. The 2026-11-21 slot
  was filled by hand at 10:54 UTC (dispatch with `slot` and `by=manual`).
- **Detection:** `status.json` `schedule` (on time, late, held, missed per slot)
  and the "on time" and "missed runs" badges.

## INC-004 - A product title with an inch mark crashed the history merge (2026-11-21)

- **Run:** `daily` for the 07:43 slot of 2026-11-21, dispatched by hand,
  [Actions run 44896513350](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/runs/44896513350);
  alert issue #1.
- **What happened:** all 11 retailers were read, then the run stopped in the
  history step with `Value with unterminated quote found` on line 3,260 of the
  previous snapshot (`data/latest/offers.csv`): a Beauty store B title for a
  1.25" curling iron, with an inch mark, written as valid CSV with the quote
  doubled. The run was recorded as `crashed`; the snapshot, the GTIN cache and the
  monthly Parquet file were left unchanged, so no data was lost or half-written.
- **Cause:** DuckDB's `read_csv` sniffs the CSV dialect even when the column
  types are given. The first 3,259 rows hold no quote at all, and the sniffer
  settled on a dialect that does not read `""` as an escaped quote. The first run
  had no previous snapshot to read, so it did not meet the problem.
- **Fix:** the snapshot is read with the dialect stated (`delim ','`, `quote '"'`,
  `escape '"'`, no auto-detection). A regression test writes 3,999 plain rows and
  one title with an inch mark and a comma, and reads them back unchanged; it fails
  on the old query.
- **Detection:** a crash is a run record with `status: crashed` and its error, the
  "last run" badge, and the `run-alert` issue.

## INC-005 - CI failed on a type error, then on a product id read as a secret (2026-11-21)

- **Runs:** `ci` from [run 26](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/runs/44896509377)
  to [run 33](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/runs/44907516879);
  the README's CI badge showed "failing" for about two hours. The daily runs were
  not affected: they do not depend on CI.
- **What happened:** first, `mypy` rejected a test that called `.startswith` on a
  value typed `object`; the tests had been run locally, the type check had not.
  Once that was fixed, the secret scan reported 6 findings in
  `data/latest/price-index.json` as committed by the run of 12:41 UTC.
- **Cause:** gitleaks' `generic-api-key` rule looks for a name containing `key`
  or `token` followed by a random-looking value. A product compared without a
  barcode has the id `M` + 13 hex digits of a SHA-256, stored as
  `"product_key": "M…"`; its entropy is just over the rule's limit. The first run
  compared barcode products only, so the scan met the first such id on this run.
  A first guess (a shade name next to a store SKU) was wrong; the scan's output
  did not show the findings, so `--verbose` (still redacted) was added to the CI
  step and the findings were read from it.
- **Fix:** the type is narrowed in the test. `.gitleaks.toml` keeps the default
  rules and exempts from that one rule only values that are exactly this id
  format (`^M[0-9a-f]{13}$`); everything else in every file is still scanned.
- **Detection:** the `ci` workflow on every push, its findings in the log, and its
  badge in the README.

## INC-006 - Beauty store D throttled a daily read; its absence showed as price changes (2026-11-22)

- **Run:** `daily` for the 07:43 slot of 2026-11-22, started by GitHub's
  `schedule` event at 15:41 UTC,
  [Actions run 45039677577](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/runs/45039677577);
  status `partial`, 10 of 11 retailers read.
- **What happened:** Beauty store D answered pages 1 to 4 of `/products.json` and then
  HTTP 429 on page 5, four times over 200 seconds, until the retries ran out.
  Its previous read was 27 hours earlier, so this is not the second-read pattern of
  INC-002. The other 10 retailers were read normally. Then the change log recorded
  8 `new_lowest` events, and none of them was a price move. In 6, Beauty store D had
  shared the lowest price and dropped out of the set because it was not read. In
  the other 2, Beauty store F dropped out because its listing had been matched by
  name on the previous run, and this run compared barcode matches only.
- **Cause:** the throttle is Beauty store D's own rate limit; the run's pace (a page
  about every 20 seconds) was unchanged. The false changes came from `changes()`
  comparing the whole set of lowest-price retailers, including retailers present
  in only one of the two runs.
- **Fix:** `new_lowest` is now decided only among the retailers priced in both
  runs, like the rule that products new to or gone from the comparison raise no
  event. A regression test removes a tied-lowest retailer and expects no event.
  The 8 events stay in `data/changes/2026/2026-11-22.csv` as that run wrote them.
  For Beauty store D, D-016 applies: a 429 alone is rate limiting, not a challenge. If
  it throttles again on the next runs, it gets one re-test after a cool-down and
  is dropped if it throttles again, as in D-018.
- **Detection:** `status: partial` with `retailers_not_updated` in the run record,
  `retailers_ok` in `status.json`, and the "last run" badge.

## INC-007 - One store's 429s stopped the whole daily run (2026-12-08)

- **Runs:** 7 of the 11 runs from 28 Nov to 8 Dec were `partial`. 28 and 29 Nov read
  7 of 11 stores. 30 Nov, 2 Dec 08:00, 5, 6 and 8 Dec read 0 of 11, each ending
  "run halted: edge throttling persisted (8 429s in a row)"
  ([Actions run 48146209971](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/runs/48146209971)
  is 8 Dec); run-alert issue #1. Evidence: `request_log` of every store in
  `data/runs.jsonl`.
- **What happened:** two patterns, both on the same pace as the good runs. (1)
  Catalogs (28, 29, 30 Nov, 6 and 8 Dec): four large catalogs answered HTTP 429 on
  `/products.json` page 5, about 100 s into the run, after pages 1 to 4 at one
  page every 13 to 26 s per store. The other seven stores kept answering 200.
  Every 429 paused all stores and raised the run-wide interval to 12 s; the four
  stores' retries held four of the five read slots, so on 30 Nov, 6 and 8 Dec the
  last eight requests were all theirs and the run halted with 0 stores read. (2)
  Probes (2 Dec 08:00, 5 Dec): all 11 catalogs were read completely, then five
  stores in a row answered 429 to their product `.js`; the run halted, and the
  probe step marked every store failed and dropped its complete catalog. Each
  0-store run then wrote an empty `latest/comparison.csv`, and the README and
  dashboard showed 0 products.
- **Cause:** our code. (1) A 429 was treated as the whole run's signal (F1 INC-004),
  though here it was one store's own limit (as in INC-006). (2) A halt during the
  probes failed stores whose catalogs were already complete, and the currency proof
  came after the probes. (3) A run that read no store still overwrote the latest
  files.
- **Fix:** (1) `EdgeGuard(store_scoped=True)` in the daily run: a 429 slows only
  that store, which backs off and gives up after its retries. The whole run
  pauses only when 3 different stores answer 429 in a row with no success in
  between, and halts only when 5 do (the runner refused, as on 2 Dec). (2) Every
  store's currency proof is read before any probe; a probe stopped by a 429 or a
  halt ends that store's probes and keeps its catalog (`probes_stopped` in the run
  record). (3) A run with no store read completely is `held` (`none_read:run`,
  never accepted as a repeat): the latest files keep the last good run. Same pace:
  3 s per host, one run-wide interval, one run a day, no proxies. Replayed on
  the 8 Dec request log, the new rule neither halts nor pauses the run until the
  last streak of four stores. Tests: `tests/test_polite.py` (8 Dec and 2 Dec logs)
  and `tests/test_pipeline.py` (test stores refusing a catalog, every probe, or
  every catalog).
- **Detection:** `status` and `retailers_not_updated` in the run record, the
  "last run" badge, and the run-alert issue; a store refused alone shows
  "retries exhausted: http 429". If the same four stores keep refusing page 5,
  D-016 and D-018 (re-test after a cool-down, then keep or drop) are the owner's
  call.

## INC-008 - Retries of throttled stores halted two runs: 0 of 11 read (2026-12-15)

- **Runs:** `daily` at 04:04 UTC on 15 Dec (the 14 Dec slot, GitHub's `schedule` event,
  [Actions run 49460066593](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/runs/49460066593))
  and at 12:05 UTC (the 15 Dec slot, dispatched by the watchdog,
  [Actions run 49535837376](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/runs/49535837376)).
  Both `held`, 0 of 11, hold `none_read:run`, each ending "run halted: the runner was
  refused (5 stores in a row answered 429)". The latest files kept the 13 Dec run, as
  INC-007 intended. Evidence: `request_log` of every store in `data/runs.jsonl` and
  the job logs of both runs. The job logs show no crash and no dependency or runner
  error (`uv sync --locked`, pipeline exit code 3).
- **What happened (12:05 run):** Beauty stores A, I and C answered HTTP 429 to catalog
  page 2, about 19 s after page 1. Beauty stores H and B answered 429 to page 4. Beauty
  stores J and G were read completely (job log: 463 and 47 products). Each refused
  store then waited 60 to 110 s and asked again. Those five retrying stores held all
  five read slots, so from 81 s to 162 s only their retries were sent: H, B, A, I, C,
  all 429. That is five stores in a row, so the INC-007 rule halted the run as "runner
  refused". The halt then failed the two complete catalogs, which could no longer get
  their currency proof. It also failed Beauty stores D, E, F and K, which had not been
  asked anything. Four more requests went out after the halt, from stores already
  waiting out their back-off. The 04:04 run went the same way: it halted at 310 s,
  failed four complete catalogs (Beauty stores I, E, J and G: 493, 473, 463 and 47
  products) and sent four requests after the halt.
- **Not a refused runner:** in both runs other stores answered 200 between the 429s
  (Beauty store J at 45 s in the 12:05 run). At 04:04, Beauty stores A and C answered
  200 again at 217 and 228 s. The two runs ran on different runners (regions
  `southcentralus` and `westus`). The pace was the 13 Dec run's, which read 11 of 11:
  one request to a store about every 19 to 22 s.
- **The pattern behind it:** Beauty stores B, C, D and H answered 429
  in 11 or 12 of the 27 runs since 21 Nov, and in every run of 11 and 12 Dec. Across
  `data/runs.jsonl`, 60 store-runs got a 429 (219 answers of 429). Not one of those
  stores was read completely in that run: a retry after a 429 never saved a read.
- **Cause:** our code. (1) The daily run still retried a 429 up to three times (F1's
  back-off, kept by INC-007). The retries asked harder exactly where a store had said
  "slow down". They held the read slots, so the other stores were not asked, and the
  retries lined up into the five-store streak that the INC-007 halt takes for a refused
  runner. (2) A halt that came while a store waited out its back-off did not stop that
  store's next request. The trigger was more stores limiting early catalog pages: five
  on 15 Dec, three of them on page 2.
- **Fix (D-021):** in the daily run a 429 is not retried. The store stops for the run
  with "throttled: http 429, not retried this run" and frees its read slot; its 429
  still counts for the pause and halt rules. A store that answered 429 in two runs in
  a row rests 7 days: it gets no request, the run record lists it under
  `retailers_resting`, and the dashboard shows "resting until …". The share read is
  counted on the stores that are not resting. Every request now checks for a halt or
  the time budget after its wait, not only before it. When the last run did not
  publish, the dashboard now dates the prices it shows ("Prices from …", "Where was
  each product cheapest on 13 Dec 2026?") and no longer calls them today's. Unchanged:
  the per-store and run-wide pace, one run a day, the pause and halt thresholds, no
  proxies. From the committed records, the next run rests Beauty store A until 22 Dec
  12:05 UTC, and Beauty stores B, C, D and H until 19 Dec 00:51 UTC.
  It asks the other six; any one of them read completely publishes the run.
- **Tests:** `tests/test_throttle.py` runs 11 fake stores in the 15 Dec shape. The run is
  `partial`, not held, the six other stores are read and published, and each refusing
  store gets exactly one 429. Two runs of the 11-12 Dec shape rest the four stores for
  7 days: no request, 7 of 7 counted, "resting until" on the dashboard, asked again
  after the rest. A held run after a good one dates the prices on the dashboard. The
  rest windows are pinned to the committed request logs of 11 to 15 Dec
  (`tests/fixtures/runs-2026-12-11-to-15.jsonl`). `tests/test_polite.py` replays the
  12:05 answers: with retries they halt, without them they do not. It also checks that
  no request is sent after a halt that came during a store's wait.
- **Detection:** the `throttled: http 429` reason and `retries` in the run record,
  `retailers_resting` in the run record and `status.json`, the "resting" count on the
  dashboard and in the run-alert issue.

## INC-009 - Two different creams compared because two stores publish one barcode (found 2026-12-17)

- **What happened:** a check of the live pages of all 46 compared products found one pair
  that is not the same product: a "Milky Cream" and an "Intensive Cream" of one brand,
  with a price gap between them. In 6 more pairs one store states a size and the other
  states none, so nobody can tell whether the gap is real.
- **Cause:** the barcode was treated as the truth. Two stores publish the same one for the
  two creams, and nothing read the names of a barcode pair.
- **Fix (D-022):** the names of every pair are now read against each other. Different
  products are held as a conflict and never compared; a size stated by one store only is
  shown apart, without a price gap. The replay of the last 7 published runs is in
  `docs/precision.md`.
- **Tests:** the 7 cases, 40 more made to break the check and 10 pairs that must stay
  compared, in `tests/fixtures/name-check.csv`. A second reader got past the first version
  of the check in more than a dozen ways (open-box words, "Earbuds" for "Headphones", VII read as II,
  one shade word more, a spare part). Each is closed and is a test in
  `tests/test_identity.py` or `tests/test_match.py`.
- **Detection:** `data/latest/held.csv` lists every held pair with its reason, and the run
  record counts them. What the check cannot see is left to a person: see the pass bar in
  `docs/precision.md`.

## INC-010 - An empty comparison replaced a full one (2026-12-26)

- **What happened:** most stores answered 429 on 24 and 25 December and rest (D-021). On
  26 December two stores were asked and one answered. The run counted as `partial` and was
  published, so the page showed 0 products compared instead of the 51 of 24 December.
- **Cause:** a run was held only when no store at all was read (INC-007). One store is not
  enough: a comparison needs the same product at two.
- **Fix:** a run that compares nothing is held when there is a comparison to keep, and it is
  never accepted as a repeat. The page, the feed and the README show the newest run that
  compared a product, with its date.
- **Data:** the comparison files of the run of 24 December are back in `data/latest`. The run
  log is unchanged: the run of 26 December stays in it as `partial` with 0 products.
- **Tests:** `test_a_run_that_compares_nothing_is_held_and_keeps_the_last_good_files` and
  `test_the_prices_shown_are_of_the_last_run_that_compared_a_product`.
- **Detection:** the hold reason `none_compared:run` in the run record, on the dashboard and
  in the run-alert issue.

## INC-011 - Only 51 products were left to compare (2026-12-24 to 2026-12-28)

- **What happened:** most of the US beauty stores stopped answering our reader in December,
  and the page showed 51 products of 24 December for four days.
- **Cause:** a small group of stores that sell few of the same products, read from catalogs
  that were never meant for software. When a few of them paused us, nothing was left.
- **Fix:** another source. Four chains whose price files are published for software to read,
  thousands of shared products, and a run that is held when too little can be read (D-028,
  D-029).
- **Detection:** the number of products against the run before, the age of each file, and an
  issue when a chain is missing twice in a row.

## INC-012 - Some counts were not what their label said (2026-12-28 to 2026-12-31)

- **What happened:** on 31 December the page said "Price moves today 817". Those were 566 price
  moves and 251 products with a new cheapest chain. On the three days before, the number of
  products whose lowest price is a sale price was one too low. The run log counted 20 to 31
  products too many as "the same price at every chain". Of 300 products checked by lot, one was
  a wrong match (30 ml and 50 ml) and 20 had a wrong or missing word or number in the title. A
  second reading found goods of other groups among the 5,566 products: an inflatable mattress as
  "Lip liner", salty sticks as "Cotton pads or buds", a shower for the teeth as "Eyeliner". A late
  run on 29 December was not named as late. No wrong price was found.
- **Cause:** a gap was rounded to one decimal before it was counted, so 0.04 % became "the same
  price". Two kinds of rows were added up under one label. A number glued to a word was not
  read ("SERUM30"), and a sun factor or "3 in 1" was read as a size or a shade. One word can
  mean two things: "štapići" are cotton buds and a snack. The tests used the same code as the
  page, so they agreed with it.
- **Fix:** the counts are made from cents. Price moves and new cheapest chains are two numbers.
  The rules read sizes, sun factors, packs and hair dye tones better, they read the size column of
  a chain's file, and they leave out the goods named above. The page and the README name the day of every number, and a late run.
- **Data:** nothing in `data/` was edited. The run log keeps the old counts of these four days.
  The committed comparison of 31 December was made by the old rules. The wrong pair, the goods of
  other groups and most of the wrong titles leave the page with the first daily run after the
  change, not before.
- **Tests:** `test_counts_are_made_from_cents_not_from_rounded_gaps`,
  `test_moves_are_told_by_kind_and_chain`, `tests/test_attacks.py` and `tests/test_recount.py`.
- **Detection:** `scripts/recount.py` counts the published numbers again without the page's code
  (D-032). It runs in the tests on built days, and by hand on the real files.
