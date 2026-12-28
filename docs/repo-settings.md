# Repository settings

Settings that live on GitHub, not in files. Paste them once.

## About

**Description** (under 350 characters):

> The same product at four store chains, every day: thousands of beauty, personal care and household products matched by barcode, with the lowest price and the price gap. CSV, live page and the log of every run. Python, GitHub Actions. By SteadyData.

**Website:** https://compare.steadydata.co/

**Topics** (14):

```
price-comparison
competitor-price-monitoring
price-monitoring
product-matching
gtin
barcode
web-scraping
ecommerce
retail
data-pipeline
python
github-actions
open-data
croatia
```

Home page: Releases off (the monthly files of the first version stay under their own releases), Packages off, Deployments on (GitHub Pages).

## Social preview

Settings, General, Social preview: upload `assets/social-preview.png` (1280 x 640).

## GitHub Pages

1. Settings, Pages, Build and deployment, Source: **GitHub Actions**.
2. Settings, Secrets and variables, Actions, Variables: add `PAGES_ENABLED` = `true`.
3. The next `daily` run (or Actions, daily, Run workflow) deploys `site/`.
4. Settings, Pages, Custom domain: `compare.steadydata.co` (DNS: CNAME `compare` to
   `siddharthkumarx.github.io` at the steadydata.co DNS host; the domain is verified on
   the account), then Enforce HTTPS. The page is https://compare.steadydata.co/;
   the old project address forwards there.

## Actions

Settings, Actions, General, Workflow permissions: "Read and write permissions"
(the workflows commit `data/` and `checks/results/`). Each workflow still declares
only the permissions it needs.
