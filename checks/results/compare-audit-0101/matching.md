# 300 products by lot (31 December 2026)

`random.Random(101).sample(sorted(barcodes), 300)` from the 5,566 products of
`data/latest/comparison.csv` of 31 December 2026. Each line is in [`lot-300.csv`](lot-300.csv)
with its verdict. All names of a product were read against each other by one reader. The sizes
were taken from the names and from the size columns of the chains' files, with a script that
uses none of the matcher's code.

| verdict | products |
|---|---:|
| the same product: the names fit, and two chains or more state the same size or count | 177 |
| the same product by its names, but one chain or none states a size: the size is **not checked** | 108 |
| not clear from the names: **not judged** | 14 |
| wrong: 30 ml at one chain, 50 ml at the other | 1 |

So 178 products could be judged in full, 108 in part, and 14 not at all. "Not judged" does not
mean wrong. It means that the names alone do not settle it: a word of the variant is missing,
two names of one line differ, or a shade is told in words only.

20 of the 300 had a wrong or missing word or number in the title that we give them, beside right
prices: a shampoo shown as make-up remover, a sun factor read as a size, "3 in 1" read as
shade 1. The rules behind 17 of them were changed. The other three stay: a razor whose five
blades are not named, and two laundry perfumes that one chain itself calls fabric softener.

## A second reading, outside the lot

A reader who had not seen this work, and then a list of all brands with few products, showed
what 300 products by lot could not: among the 5,566 stood 10 goods of other groups. They were
an inflatable mattress ("Lip liner"), two salty snacks, a pet treat, a child's crown and a wand
("Cotton pads or buds"), a costume ("Hair mask"), a make-up case ("Foundation"), an epilator
("Hair removal") and a shower for the teeth ("Eyeliner"). All are left out now.

## Prices and sale marks

The 300 products have 687 prices, 65 of them with a sale mark. The chains' own files are kept
for 28 December only (branch `lists-scratch`).

- 648 of the 687 prices stood in the file of 28 December with the same price and the same mark.
- 64 of the 65 sale marks stood there with the same price.
- The other 39 prices changed later or were new. Their files of 29 to 31 December are not kept,
  so these were **not checked**.
- All 12,646 prices and sale marks that the matcher makes from the files of 28 December are the
  same as in those files.

A sale price is what the chain marks as a sale in its own file. Whether the usual price was
really higher before that day cannot be seen in the files of one day.

## What changed in the matcher

Measured on the files of 28 December: 5,547 products before, 5,540 after. 37 left: 23 are goods
of other groups or sets of two products, and 14 are set aside because the names differ. 30 pairs
that were held back by mistake came in. 142 titles changed. No price changed.

The first version of the new rules went too far in one place. It read the size column of a file
for make-up too, where one chain writes the weight with the packaging into its names. That threw
out 14 pairs that are the same product by their names. They are back.

The committed files of 31 December were made by the old rules. Read again by the new ones, 40 of
their 5,566 products leave: 26 are out of scope and 14 are set aside, among them the wrong pair of
the lot. 129 get another title by their names. For five of the 14 the size column of a file
decides, and that was read in the files of 28 December. All of them stay on the page until the
first daily run after this change. `data/` is never edited by hand.
