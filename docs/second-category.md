# The second category: a plan

Written 22 Dec 2026. A plan only: no store is added, and nothing is read until the owner
starts a check (D-003). The resting beauty stores stay as they are. Shop counts and catalog
sizes come from our own test of 20 Nov 2026 (`checks/results/recon-001`), candidates by
number in [sources.md](sources.md).

**Order:** coffee equipment first, then music gear, then bikes, then outdoor. A category
needs 4 to 6 shops that each sell many brands and share them with the others. One-brand
shops never overlap.

| | shops that passed in Nov | catalog pages a day | requests a day | about |
|---|---:|---:|---:|---:|
| 1 Coffee equipment | 6 | 35 | **167** | 11 min |
| 2 Music gear (headphones and audio) | 7 | 43 | **197** | 13 min |
| 3 Bikes | 2, needs 2 to 4 more | 12, about 40 with four shops | **56**, about 130 with four | 4 to 8 min |
| 4 Outdoor | 0, needs 4 to 6 | up to 64 for four shops | up to **152** | up to 10 min |

**How the cost is counted, at today's pace:** each shop costs 1 robots.txt, 1 page per 250
products, 1 product page for the currency and at most 20 barcode reads. The runs of 9 and 13
Dec took 3.8 seconds per request, all shops together. Beauty takes 99 requests with 5 stores
and took 265 with all 11, so beauty plus coffee is at most about 430 requests, or 27 of the
38 minutes a run may read. Two new categories on one day do not fit. A shop above 4,000
products is not read at all.

## Kinds of shops

1. **Coffee equipment:** a home espresso specialist; a shop for machines and grinders with
   its own repair desk; a cafe and restaurant equipment dealer; a parts and accessories
   shop; a brewing-gear shop (kettles, scales, drippers); a roaster that also sells many
   brands of machines.
2. **Music gear:** a headphone specialist; an in-ear and portable audio shop; a hi-fi dealer
   with a showroom; a turntable and cartridge shop; a studio and recording dealer; an
   instrument shop for guitars, keys and pedals (this last kind was never tested).
3. **Bikes:** a road and gravel specialist; a mountain bike shop; a parts and wheels shop; a
   clothing, shoes and helmets shop; a multi-brand dealer for complete bikes.
4. **Outdoor:** a climbing and mountaineering shop; an ultralight hiking shop; a ski and
   snowboard shop; a camping and paddling shop; a general outdoor dealer from one region.

## What each one has against it

- **Coffee:** 4 of the 6 shops showed no barcode in the November test, so the name matcher
  must pass [the bar](precision.md#the-pass-bar) before a comparison is worth publishing.
  One of the 6 sells mostly its own coffee and is the first to replace.
- **Music gear:** the best overlap we have measured (31 to 46 % between three headphone
  shops) and shops that do publish part numbers. If coffee fails on barcodes, start here.
- **Bikes:** the large shops hold 4,258 to 25,001 products, too many to read whole.
- **Outdoor:** of 13 shops tested, 4 answered with a block or a challenge, 6 run on another
  shop system and 3 are too large. New candidates are needed, so it comes last.

## What the owner must check first, shop by shop

1. **Terms:** do they forbid automated reading, or republishing prices? If so, the shop is
   out, whatever robots.txt says. Note the date and the link in the private folder.
2. **robots.txt:** it must allow the catalog pages, the product pages and the product data
   file. Any `Crawl-delay` is obeyed and makes the read longer.
3. **Shop:** US dollars, ships in the US, at most 4,000 products, no brand above half of it.
4. **Then a small test**, started by hand: at most 6 requests per shop, then one read of the
   whole catalog. A shop that answers with a challenge is dropped; one that says "too many
   requests" gets one more try after a pause (D-016).
5. **Go only if** 4 shops or more pass and at least 3 of them share 30 % of their products
   (D-002), measured on that one read.
