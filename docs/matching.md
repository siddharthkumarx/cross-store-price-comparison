# Matching

How a product at one chain is found at another, what is set aside, and what the rules
cannot see. Code: `src/crossprice/products.py` and `src/crossprice/compare.py`.

## 1. The same barcode

A barcode is normalised to 14 digits. It counts only with a right check digit, and not
when its prefix is reserved for a shop's own use or when it is a filler such as
123456789012. A price under 5 cents is no price: one chain lists its gifts with purchase
at 2 cents.

A shared barcode is strong evidence, not the truth. In the first files, two chains wrote
one barcode for different shades of one powder (four times in one series), for a 25 ml and
a 55 ml cream, and for an eau de toilette and an eau de parfum of one name.

## 2. In scope

Beauty, personal care and household. Left out: food and drink, alcohol, tobacco,
medicines and food supplements, products for adults, pet food, toys, clothes, and sets,
whose content a name does not state.

- One chain's file has a category column. Its answer decides for the products it lists,
  and a brand that it sells mostly outside our groups is left out at the others too.
- A list of words leaves out the rest.
- The kind of product ("Shampoo") is read from the chains' names by fixed rules. A name
  that no rule knows is left out and counted (`kind_unknown` in the run record), never
  guessed.

## 3. The names against each other

Every chain writes its own short Croatian name. From each one the rules read the kind,
the amount in ml or g, the pieces or washes, the shade, the sun protection factor or
percentage, and whether a scent is an eau de parfum, de toilette or de cologne. The
product is set aside when two names state one of these and do not agree:

| reason | what the names say |
|---|---|
| `kind` | two exact kinds that differ, such as eyeliner and lip liner |
| `size` | amounts more than 3 % apart, 2.25 l and 2.5 l |
| `pack` | another number of pieces or washes |
| `shade` | numbers that share none, for make-up and hair dye |
| `strength` | SPF 30 and SPF 50, 6 % and 12 %, EDT and EDP |
| `price` | prices more than three times apart: usually a single piece and a case |
| `twice` | one chain lists the barcode at two prices |

A name that says nothing about a point contradicts nobody. A wide word ("krema") gives
way to an exact one ("krema za ruke"), and counts only when an amount stands beside it.

All of them are in `data/latest/held.csv` with their names. Some are the same product
after all, with a slip in one chain's name: leaving out a right product costs less than
comparing a wrong one.

## What was read before the first publication

On 28 December 2026 every product with a gap over 100 % was read name by name, 172 of
them, and 200 more drawn at random.

- In the 200, no two names stated different products. About a dozen had a wrong kind, size
  or shade in the title, and one was out of scope (a pencil case): the rules were changed.
- Among the 172 a handful were wrong: a gift at 2 cents, a football with "WC" in its name,
  two notebooks, an insect repellent, a palette against its case. Each is now left out or
  set aside by a rule. The rest are real prices: most of the widest gaps are one chain's
  sale against the others' usual price.

## What the rules cannot see

- Two chains that both write a vague name for one wrong barcode.
- A changed recipe or a new pack design under an old barcode.
- A kind that a rule reads wrongly from a cut-off word. The price is still right; the
  title is not.
