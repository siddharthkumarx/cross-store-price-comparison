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

15 of the 300 had a wrong word or number in the title that we give them, beside right prices:
a shampoo shown as make-up remover, a sun factor read as a size, "3 in 1" read as shade 1.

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

Measured on the files of 28 December: 5,547 products before, 5,535 after. The products that
left were doubtful pairs and sets of two products. About 30 pairs that were held back by
mistake came in, and about 100 titles are now right. No price changed.

The committed files of 31 December were made by the old rules. The one wrong pair and the wrong
titles leave the page with the first daily run after this change.
