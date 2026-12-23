# Matching precision

How this project measures whether two stores' listings it compares are really the
same item, and how anyone can reproduce the number. Decisions: D-011 and D-022 to D-027 in
[decisions.md](decisions.md).

**Where it stands (23 Dec 2026):** no matcher has passed [the bar](#the-pass-bar) yet.
Until all three have, no page, README or badge here says that our matches are proven or
checked. A test in CI (`tests/test_match_claims.py`) holds us to that.

## Why it matters

A price comparison is only as good as its matching. Comparing a 1 kg bag with a
250 g bag, or a black grinder with a white one, produces a "price gap" that does not
exist. So every compared pair carries the matcher that found it, and the matchers
that can be wrong are measured every day.

## The three matchers

| tier | how a pair is found | can it be wrong? |
|---|---|---|
| 1 barcode | the same GTIN barcode (normalised to GTIN-14, check digit verified, store-internal ranges rejected) at both stores | yes: stores do publish wrong barcodes. Strong evidence, not the truth, so the names are read too (next section) |
| 2 part number | same brand and the same manufacturer part number (the store SKU, when it looks like one and is unique within the store; without a digit only when it says more than a name does, D-025) | yes, measured |
| 3 name | same brand; model words, model numbers, sizes and options compared, with a price sanity check; a score from 0 to 1 | yes, measured |

Code: [`src/crossprice/match.py`](../src/crossprice/match.py).

**How a listing finds its partner in another store** (tiers 2 and 3, D-024): names that agree
when they are read come first ("50 ml" and "1.7 fl oz" agree, though they share no word), then
the higher score, then the closer price. The pair counts only when each is the other's best and
no second one fits as well.

## The name check

A check of the live pages on 17 Dec 2026 read all 46 products compared that day, all
matched by barcode. 39 were the same product, 6 could not be decided and 1 was wrong:
two stores publish one barcode for a "Milky Cream" and an "Intensive Cream". In the 6
unsure ones, one store states a size and the other states none. All 92 prices and all 92
stock flags were right. So the barcode finds the pair, and the two names then have to
agree ([`src/crossprice/identity.py`](../src/crossprice/identity.py)):

| verdict | when | what happens |
|---|---|---|
| same | the names state the same product | compared |
| conflict | they state another product type, strength, size, pack, shade, model or condition | never compared |
| size not stated | everything else agrees, but only one store states a size or a count | shown apart, never with a price gap |

- A word that only one store adds is allowed under an equal barcode or part number only
  when it is on a short list of words that describe ("hydrating"). Any other word, "premium"
  included, may name another product and holds the pair. A word on how a thing is built
  ("wireless", "steel"), a colour or a model code is allowed there only at one price (D-027).
  For the name matcher every such word is a conflict, because there the names are all the proof.
- **What one name says more** (D-025) can be answered in two cases, and only when the prices are
  equal within 2 % and no store sells both names. For the name matcher: a word for the kind of
  device ("flagship", "integrated"). Under one part number of the maker: a year, the pins of a
  plug, or a word that names no type, shade, accessory or other member of a line. A size or a
  count that only one name states always holds the pair.
- An allowed word is still a conflict when some store sells both names as two products, or
  sells the product in several versions and the other store does not say which.
- **Options** are compared one by one, and a choice that stands at the end of a title is one of
  them. A note on one option only ("Translucent (Luminous)") is another shade when the product's
  other options have none (D-027).
- **Equal names at two prices are no proof** (D-023). One store sells a small and a large jar
  under one name, and nothing but the price tells them apart. So a pair whose names agree is
  still held as "size not stated" when its prices are further apart than this. Today's prices
  or those before a sale count, whichever are closer; the old price of one store and today's
  price of the other only when they are equal:

  | matcher | no size in either name | the same size in both |
  |---|---:|---:|
  | barcode | 50 % | 50 % |
  | part number | 25 % | 25 % |
  | name | 10 % | 20 % |

- **The condition** (open box, B-stock, refurbished, display piece) has to agree. Stores
  often put it only in the part number or the page address, so it is read there too.
- **The page address speaks where both names are silent:** two sizes or two model codes that
  differ, or a word on each side that the other does not have, are a conflict for every matcher;
  "women" or a colour on one side only is one for the name matcher, because two colours of a
  thing mostly have one price. A size, a set or another model that only one address has
  ("…-lens-kit") counts when the prices differ by more than 2 %: a page keeps the address it was
  born with.
- **For the name matcher the part numbers speak too** (D-026): "wireless", another plug or
  another generation there is a conflict. So is a colour or a finish that only one of them
  names ("-SILVER", "-BLK", or "-SL" where the store writes "Silver" beside it on its other
  products), and so are two different numbers of one maker's form ("300-AX-4016-00" and
  "300-AX-4017-00"). Two numbers that each name another colour, or two of one maker's form, are
  a conflict under one barcode too (D-027).
- **One name for two things in one store** is held for the name matcher, whatever the other store
  writes: a name at two prices (D-024), or on two pages that say two things ("phone-case",
  "phone-case-lens-kit", D-027). One of the two is another product, and nothing says which.
- A barcode that carries two different products is no proof for the rest: under it only
  names that agree in full stay, and none of a store that prints it on two products.
- Numbers typed to fill the barcode field (123456789012, 111111111117) are not barcodes.
- Every held pair is in [`data/latest/held.csv`](../data/latest/held.csv) from the first
  run after 22 Dec 2026, with the reason, and the run record counts them.
- A held pair is no truth for the blind test below: it counts neither for nor against
  a matcher.
- The check is tested on 57 pairs of real names
  ([`tests/fixtures/name-check.csv`](../tests/fixtures/name-check.csv)): the 7 cases of
  17 Dec, 40 more made to break it, and 10 that must stay compared. A second reader then
  tried to get two different products compared, and did: the first version let any extra
  word pass under an equal barcode. Those cases are tests now too
  ([`tests/test_identity.py`](../tests/test_identity.py)).

**What it costs:** it also holds pairs that are right. Of the 46 products, 36 stay, 7
become "size not stated" and 3 a conflict. The live check had called 3 of those 10 the
same product. We take that trade: a missing product is better than a false price gap.

**The last 8 published runs, replayed** (`python scripts/replay_name_check.py --runs 8`, no
request):

| run | compared | stay | conflict | size not stated |
|---|---:|---:|---:|---:|
| 2026-12-13 | 575 | 456 | 71 | 48 |
| 2026-12-16 | 49 | 39 | 3 | 7 |
| 2026-12-17 | 46 | 36 | 3 | 7 |
| 2026-12-18 | 46 | 36 | 3 | 7 |
| 2026-12-19 | 46 | 36 | 3 | 7 |
| 2026-12-20 | 0 | 0 | 0 | 0 |
| 2026-12-21 | 46 | 36 | 3 | 7 |
| 2026-12-22 | 46 | 36 | 3 | 7 |

On 13 Dec ten stores were compared; since 16 Dec it has been four, while the others rest.
On 20 Dec too few stores were read to compare anything.

**What it cannot see:** two products whose names say the same, or too little, at prices that
are close. The pair is compared when

- neither store states a size, a shade or a version, in the name, the part number or the address;
- only one page address says that it is another size, a set or another model ("…-lens-kit"), both
  prices are equal, and neither store sells the two under one name; under one barcode or part
  number also when it is a colour;
- under one barcode or part number, only one name states a colour, a model code or how the thing
  is built ("wireless"), both prices are equal, and no store sells both versions.

## The blind test, every run

1. Tiers 2 and 3 never read barcodes. They propose pairs from names, SKUs and
   options only.
2. Every proposed pair in which **both** stores publish a barcode is a test case:
   equal barcodes mean the pair is right, different barcodes mean it is wrong. Pairs
   held by the name check are left out.
3. **Precision** = right pairs / test cases, at the score threshold in use.
   **Recall** = barcode pairs the blind matchers also found / all barcode pairs.
4. A tier is used for the comparison only above the lowest score at which its
   precision reached **98 % on at least 100 test cases**. The threshold is chosen
   on one run and applied on the next, so the published precision is always
   measured on data the threshold was not fitted to.
5. Until a tier reaches that bar, only barcode pairs are compared.

This is a daily switch, not proof: it measures one matcher against another. Whether we
may say "matches checked" is decided only by the pass bar.

The numbers of every run, with their counts and the date, are committed in
[`data/precision/`](../data/precision/) (`latest.json` and one file per day). Code:
[`src/crossprice/precision.py`](../src/crossprice/precision.py). The same files
feed the dashboard and the `matching_precision` block of `data/public/feed.json`.

## What the blind test cannot see

Test cases need barcodes at both stores, so the pairs where one store publishes no
barcode (exactly the pairs tiers 2 and 3 add) are not covered by it. The check
sheet below covers them.

Different barcodes do not always mean different items. In the first daily run
(2026-11-21) the name matcher paired 184 products that carry a barcode at both
stores; 8 had different barcodes. Five of the 8 are the same item at the same
price under two barcodes, because the brand moved to a new GS1 company prefix
(one brand from 5060552 to 5060990, another from 850012 to 860014) or uses two
barcodes for one product (a sunscreen brand). The other three are, or may
be, different items: a mascara shade against the default listing, an eye cream
refill against the "Nomad" listing, and one eye cream at two prices under two
barcodes of the same brand. The blind test counts all 8 as wrong, so the
published precision is a lower bound.

## The truth set

A person's time is scarce, and a sheet is void after every change to a rule. So the rules
are first tried on pairs whose right answer is known from how the pair is made. Nobody is
asked and no request is made: `python -m crossprice.truth` reads the same private list of
files as the check sheet, plus a price file of 158 stores that each sell their own brand
(code: [`src/crossprice/truth.py`](../src/crossprice/truth.py)).

| part | the pair | right answer |
|---|---|---|
| one shelf | two listings of one store under one brand | different. A store's own doubles are counted apart: two pages with the same words and sizes at the same price or the same list price, unless each of their addresses says another word |
| answer gone | a listing whose partner was taken out of the other store, against everything that is left there | different, whatever is proposed. The whole path runs: candidates, scores, shelf check, threshold |
| one fact changed | a real name with one other fact: size, count, strength, shade, scent, material, generation, year, plug, condition, set, refill, left or right, men or women, model | different |
| another hand | a real name as another store in the data writes: brand in front, capitals, marks, units, word order, place of the size | the same |

- **Two numbers come out**, for each matcher and category: called the same though
  different, and refused though the same, each of how many.
- **The hardest case** of "answer gone" is a store that sells nothing else of the brand:
  there no better partner keeps a neighbour away. It is counted for the real pairs and, in
  every category, for a twin of each store that writes its names another way and lacks a
  third of its listings.
- **What it cannot show:** mistakes nobody thought of, and names that state too little on
  both sides. It is a test of the rules and never counts for the pass bar.
- **What is left** is mostly one text at two prices inside the limits above: 312 of the 386 pairs
  of one shelf that the name check still calls the same, and 705 of the 831 under one code. No
  name tells those apart. On the way to a real pair a name that one store sells at two prices is
  held (D-024).
- **It takes seven to eight minutes** on two cores, so it can run after every change of a rule. For names the
  pairs of one shelf come from an index. Asked one by one without it (`--every-pair`, 33 minutes on
  23 December 2026) the wrong ones were the same 386. Under one code a store with hundreds of
  options is asked for one option of each product.

The rules of 22 December 2026 ([`truth-2026-12-22.json`](../data/precision/truth-2026-12-22.json))
→ **the rules of today** ([`truth.json`](../data/precision/truth.json)):

| part | matcher | the mistake | how often |
|---|---|---|---:|
| one shelf | barcode or part number | called the same | 4,233 → **831** of 11,543,657 |
| one shelf | name | called the same | 4,132 → **386** of 113,462,554 |
| answer gone | barcode | called the same | 0 → **0** of 4,512 |
| answer gone | name | called the same | 0 → **0** of 4,512 |
| answer gone | part number | called the same | 0 → **0** of 4,512 |
| answer gone, nothing else sold | barcode | called the same | 0 → **0** of 4,512 |
| answer gone, nothing else sold | name | called the same | 0 → **0** of 4,512 |
| answer gone, nothing else sold | part number | called the same | 0 → **0** of 4,512 |
| answer gone, twin store | barcode | called the same | 0 → **0** of 480 |
| answer gone, twin store | name | called the same | 1 → **0** of 28,132 |
| answer gone, twin store | part number | called the same | 0 → **0** of 4,535 |
| answer gone, twin store, nothing else sold | barcode | called the same | 0 → **0** of 480 |
| answer gone, twin store, nothing else sold | name | called the same | 239 → **60** of 28,132 |
| answer gone, twin store, nothing else sold | part number | called the same | 1 → **0** of 4,535 |
| one fact changed | barcode or part number | called the same | 785 → **19** of 76,427 |
| one fact changed | name | called the same | 399 → **11** of 76,427 |
| another hand | barcode or part number | refused | 1,065 → **285** of 41,277 |
| another hand | name | refused | 1,592 → **1,284** of 41,277 |
| another hand, full shelf | barcode | refused | 41 → **30** of 943 |
| another hand, full shelf | name | refused | 5,565 → **2,215** of 52,608 |
| another hand, full shelf | part number | refused | 475 → **57** of 8,550 |

| category | barcode: wrong | barcode: missed | part number: wrong | part number: missed | name: wrong | name: missed |
|---|---:|---:|---:|---:|---:|---:|
| apparel (own brands) | 539 → **189** of 1,399,652 | 129 → **43** of 3,221 | 539 → **189** of 1,399,652 | 129 → **43** of 3,221 | 622 → **252** of 46,381,723 | 1,056 → **733** of 11,312 |
| audio (own brands) | 175 → **39** of 706,688 | 19 → **10** of 3,136 | 175 → **39** of 706,688 | 19 → **10** of 3,136 | 139 → **40** of 4,606,450 | 152 → **119** of 6,474 |
| beauty (own brands) | 641 → **7** of 201,123 | 44 → **14** of 3,776 | 641 → **7** of 201,123 | 44 → **14** of 3,776 | 605 → **6** of 1,590,101 | 283 → **162** of 5,831 |
| coffee equipment | 17 → **7** of 5,977 | 11 → **0** of 717 | 17 → **7** of 5,977 | 11 → **0** of 717 | 1 → **0** of 6,337 | 32 → **12** of 1,027 |
| coffee tea (own brands) | 83 → **8** of 183,812 | 62 → **24** of 4,364 | 83 → **8** of 183,812 | 62 → **24** of 4,364 | 76 → **46** of 1,614,836 | 560 → **178** of 7,164 |
| fitness (own brands) | 51 → **11** of 387,652 | 137 → **8** of 2,865 | 51 → **11** of 387,652 | 137 → **8** of 2,865 | 39 → **3** of 4,760,469 | 463 → **176** of 6,182 |
| headphones and audio | 233 → **18** of 3,464,149 | 65 → **12** of 2,491 | 234 → **18** of 3,469,065 | 377 → **25** of 7,073 | 120 → **6** of 3,470,943 | 728 → **370** of 8,804 |
| home kitchen (own brands) | 716 → **31** of 613,266 | 72 → **30** of 1,704 | 716 → **31** of 613,266 | 72 → **30** of 1,704 | 784 → **2** of 16,476,513 | 438 → **224** of 4,356 |
| outdoor | 4 → **0** of 2,633 | 60 → **0** of 591 | 4 → **0** of 2,633 | 60 → **0** of 591 | 0 → **0** of 2,919 | 77 → **3** of 808 |
| outdoor (own brands) | 699 → **14** of 564,077 | 179 → **56** of 4,600 | 699 → **14** of 564,077 | 179 → **56** of 4,600 | 652 → **16** of 9,885,544 | 711 → **451** of 9,438 |
| pet (own brands) | 108 → **25** of 681,948 | 176 → **38** of 3,286 | 108 → **25** of 681,948 | 176 → **38** of 3,286 | 49 → **4** of 1,576,412 | 549 → **207** of 6,239 |
| skincare and beauty | 282 → **3** of 922,472 | 97 → **56** of 4,894 | 282 → **3** of 925,666 | 219 → **70** of 7,919 | 234 → **1** of 928,678 | 1,406 → **277** of 10,644 |
| tech accessories (own brands) | 591 → **38** of 1,019,305 | 19 → **7** of 3,092 | 591 → **38** of 1,019,305 | 19 → **7** of 3,092 | 617 → **41** of 7,355,839 | 449 → **404** of 7,686 |
| toys kids (own brands) | 879 → **460** of 1,477,314 | 36 → **17** of 3,483 | 879 → **460** of 1,477,314 | 36 → **17** of 3,483 | 833 → **40** of 14,947,505 | 253 → **183** of 7,920 |
| **all** | 5,018 → **850** of 11,630,068 | 1,106 → **315** of 42,220 | 5,019 → **850** of 11,638,178 | 1,540 → **342** of 49,827 | 4,771 → **457** of 113,604,269 | 7,157 → **3,499** of 93,885 |

A barcode and a part number share one check of the names, so "barcode or part number" counts
for both. In the first part no barcode is really shared: the question there is what the names
would let through if a store printed one barcode on both.

## The pass bar

A person reads pairs from a check sheet and writes "same", "not the same" or "unsure".
Each of the three matchers passes on its own when, among the pairs it calls the same:

1. at least **200** pairs were read;
2. at least **98 %** of them are the same product, with "unsure" counted as wrong;
3. the lower end of the 95 % interval (Clopper-Pearson, two-sided) is at least **95 %**.

| pairs read | wrong or unsure, at most |
|---:|---:|
| 200 | 3 |
| 250 | 5 |
| 300 | 6 |
| 500 | 10 |

- **The sheet** (`python -m crossprice.checksheet`) holds every pair the matchers call the
  same and as many close calls: the refused pairs that came nearest. The order is random
  but fixed: the same data gives the same order. Only pairs up to the first one left
  blank count, so nobody can skip a hard one.
- **The close calls** do not count for the bar. They show how many true matches we miss.
- **The result** (`python -m crossprice.passbar SHEET.csv --out data/precision/checked.json`)
  is computed from the filled sheet. The sheet itself names stores and links, so it stays
  in the owner's private repository; only the counts are published in
  [`data/precision/checked.json`](../data/precision/checked.json). The README, the data
  card and the dashboard read their status line from that file.
- **After a change** to the rules of a matcher, its sheet is drawn and read again.

**The sheet of 23 Dec 2026** is drawn after the last change of a rule, from data already
read, without a new request. It has 206 proposed pairs for the barcode matcher, 243 for the
part-number matcher and 1,050 for the name matcher, so each of the three can reach its 200.
Read so far: 0. The first sheet, of 22 Dec 2026 (207, 155 and 733 pairs), is void: the rules
have changed since.

## Manual check of 21 Nov 2026

This earlier check read names and prices only and predates the name check. It does not
count for the pass bar.

A stable random sample of 100 compared pairs that are not barcode-verified (filled
up with barcode pairs if fewer exist) is checked by reading both stores' product
names, options, SKUs and prices against these criteria:

- **same item**: same brand, same model, same size or capacity, same colour or
  finish, same pack count;
- **different item**: any of those differs;
- **unclear**: the listings do not say enough to decide (counted as not right).

Each verdict and its reason is committed as a CSV in [`docs/manual-checks/`](manual-checks/),
with the date and the run it was drawn from. The sample is drawn by
`python -m crossprice.precision_sample`, so anyone can draw the same pairs again.

## Results so far

**Blind test, run of 2026-11-21 12:41 UTC**
([run](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/runs/44905134307),
[`data/precision/latest.json`](../data/precision/latest.json)). The name matcher used
the threshold 0.7643 chosen on the first run. Of its pairs with a barcode at both
stores, 246 of 253 had equal barcodes: **97.2 %**, recall 81.2 %. That is below the
98 % bar, and no threshold on this run reaches it (the best is 97.8 % at a score of
0.95 or more), so the next run compares barcode pairs only, until a later run's
blind test clears the bar again. Three of the 7 pairs counted as wrong are the
re-barcoded items above (the sunscreen brand's item, and a shampoo and a rich cream
of the brand with the new prefix); the other four are Korean skincare items listed under two different barcodes of
the same brand, which may be a new barcode or a different edition.

**Blind test, run of 2026-11-22 15:41 UTC**
([run](https://github.com/siddharthkumarx/cross-store-price-comparison/actions/runs/45039677577),
[`data/precision/2026/2026-11-22.json`](../data/precision/2026/2026-11-22.json)). This
run compared barcode pairs only (357 products). The name matcher still ran blind:
98.4 % right on 313 pairs at a score of 0.95 or more, 97.9 % on 335 at 0.8. The
lowest threshold that reaches 98 % on at least 100 pairs is 0.9062, so the next run
uses name matches again from that score, a stricter cut than the 0.7643 of the
first run.

**Manual check, same run**
([`manual-checks/2026-11-21.csv`](manual-checks/2026-11-21.csv)). All 100 pairs
in the sample were found by the name matcher without a barcode at one store.
97 are the same item, 1 is a different item and 2 are unclear: **97 of 100 right**
(97 of 98 if the two unclear pairs are left out).

- Different: a retinol serum, 30 ml, matched to the same brand's plain serum,
  30 ml, two serums at the same $380; the second store also lists the retinol
  serum.
- Unclear: two items of one brand (a bath soak, a lip treatment) with no size at
  either store and prices $5 to $11 apart.
- Most names differ only in the brand prefix, a descriptive word, an accent or a
  shade description; 9 of the 100 pairs show a price gap.
- The sample covers 53 product lines; shades of the same line (36 pairs of one makeup
  brand and 17 of another) make up half of it, so it says more about those brands than
  about the rest of the catalog.
- The check was done from the fields both stores publish (name, option, SKU,
  price), as listed in the CSV; product pages and photos were not compared.
