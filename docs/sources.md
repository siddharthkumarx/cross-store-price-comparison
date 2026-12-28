# Sources

## Why these chains

The page needs prices that change every day, with barcodes, from shops that want them
read by software. Croatian law gives exactly that: traders publish their retail prices on
their own website as a `.csv` or `.xml` file with name, brand, price and barcode, update
it on the day of a change, and let software tools collect it (Articles 3, 5 and 6 of the
ordinance in the [Official Gazette 132/2026](https://narodne-novine.nn.hr/clanci/sluzbeni/2026_11_132_1584.html),
in force since 17 November 2026).

Chains are shown by kind and a letter that each keeps; the addresses are in
`config/chains.yml`. Evidence: `checks/results/chains-001/`.

| chain | why | branch |
|---|---|---|
| Drugstore A | the widest overlap with the others | a large branch in Zagreb |
| Drugstore B | the largest range of the four, strong in make-up and perfume | its largest branch file in Zagreb |
| Supermarket C | household and personal care, frequent sales | its largest format in Zagreb |
| Hypermarket D | household and personal care; the only file with a category column | the branch with the most products of the two we compared |

Two drugstore chains and two food chains, because a drugstore's real competitor for a
shampoo is often the supermarket next door.

## Does one branch stand for its chain?

Nearly. On 28 December 2026 we read two Zagreb branches of three of the chains and
compared the prices of the barcodes that both list:

| chain | barcodes in both branches | another price |
|---|---:|---:|
| Drugstore A | 38,710 | 29 |
| Drugstore B | 45,559 | 0 |
| Hypermarket D | 19,618 | 332 (1.7%) |

## Rules

- One branch per chain, the same one every day. Prices can differ between branches, so
  another branch is never read in its place; when its file is missing, the chain is
  missing that day.
- The newest file that is not dated in the future, at most three days old.
- One page and one file per chain a day, robots.txt first, at least 3 seconds between two
  requests to one host. A chain that refuses is not asked again that day.
- A new chain is tried with the `checks` workflow first.

## Not used

One more drugstore chain publishes its files too, but its website refuses the address
range of GitHub's runners. It is left out, not worked around.
