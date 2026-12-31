# Audit of the comparison page, 31 December 2026: what is repaired and what is open

For the person who reviews and merges the branch. The decision is D-032, the incident INC-012.

## Repaired

- **Numbers:** "Price moves 817" was two numbers under one name (566 and 251). "The same price at
  every chain" and "lowest price is a sale" were counted from rounded gaps. See
  [`numbers.md`](numbers.md).
- **Matching:** one wrong pair and 17 of 20 wrong titles in the lot of 300, and 10 goods of other
  groups outside it. See [`matching.md`](matching.md) and [`lot-300.csv`](lot-300.csv).
- **Prices:** a column for members, an app, a web shop, a price without tax or in the old currency
  could have been read as the price. No file of 28 December had such a case.
- **Page:** on a phone of 390 px it was 17,062 px long and is 8,884 px now. The lists fold by kind.
  A table on a phone names every column. At 320 px nothing runs over the edge.
- **Bad days:** a missing chain, a held or stopped run, a late run, an old price file and a day
  without a move are each told in one sentence, on the page and in the README.
- **Text:** a label and its number are apart in the bare text. Title, description and structured
  data name the day and the number of chains.

## Open

- `comparison.csv` of 31 December was made by the old rules. 40 products leave it and 129 get
  another title with the first daily run after the merge. The row with the widest gap on the page
  ("Razor or blades, 200 ml", 199.6 %) is one of those that leave.
- The run log keeps the old counts of the four days. It is a log, so nobody edits it.
- No workflow runs `scripts/recount.py` on the real files.
- A shade that is told in words only can still slip through, and so can a vague name for a wrong
  barcode.
- When a daily run lands on main before the merge, README.md and the pictures conflict. Take
  `data/` of main, then render them again.

## Not checked

- 14 of the 300 products could not be judged, and for 108 the size could not be checked.
- 39 of the 687 prices of the lot, because the chains' files of 29 to 31 December are not kept.
- Whether a sale is a real reduction. A file holds only the chain's own sale mark.
- Eleven numbers of the run of 31 December, which come from files that are not kept. They agree
  with the run log.
