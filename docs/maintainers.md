# Maintainers' guide

Working notes for anyone continuing this build. Read this file, then
`docs/architecture.md`, `docs/matching.md` and `docs/decisions.md` (from D-028 on).

## Goal

A daily cross-store price comparison: the same products at several store chains, matched
by barcode, compared every day. Public portfolio repository of Siddharth Kumar, Founder
of SteadyData (steadydata.co). Readers: clients first, engineers second. **Every number
shown anywhere comes from a committed run** (`data/runs.jsonl`, `data/latest/`); none is
typed by hand, except those in `docs/matching.md`, `docs/sources.md` and
`docs/incidents.md`, which name their day.

## Hard rules

### Git

- Author: `Siddharth Kumar <273157498+siddharthkumarx@users.noreply.github.com>`.
- `git config core.hooksPath .githooks`. Commit messages: no trailers except
  `Signed-off-by`, no "Generated with" footer, no session links, tool-neutral
  wording. The hook strips them; the CI job `commit-messages` fails on them.
- Work on `main`, small commits (`area: what and why`). Workflows commit `data/`
  and `checks/results/` to `main` too: always `git pull --rebase` before pushing.
- No secrets in the repository. No notes, placeholders or HTML comments in
  published files. Maintainer notes live here, not in a tool-specific file.

### Live checks

The development sandbox cannot reach shops: never request one from it. To try a new chain:

1. Edit `checks/request.yml` (a new `id`, the chain's price list page, a pattern for one
   branch in `prefer`) on a branch and push it.
2. Start Actions, `checks`, Run workflow, on that branch.
3. `git pull` and read `checks/results/<id>/pricelists.md`.

### Reading

- Only price files that a chain publishes for software to read. No logins, no personal
  data, no images or descriptions. robots.txt first, for every host.
- A chain that refuses or challenges us is left out, never worked around.
- One page and one file per chain a day, at least 3 s between requests to one host.
- One branch per chain, always the same (D-028). If its file is gone for good (a closed
  shop), choose another large branch in `config/chains.yml` and say so in a decision.
- Out of scope: food, alcohol, tobacco, medicines, adult products (D-028).
- Facts only: a gap is a number, never a judgment (D-012).

### When a chain is missing

The run record says why (`retailers_not_updated`). The usual causes: the page moved (new
address in `config/chains.yml`), the file name changed (new `branch` pattern), a column
got another name (`_COLUMNS` in `pricelists.py`), or the chain refuses GitHub's address
(nothing to do but wait). An issue opens when the same chain is missing twice in a row.

### When a product is wrong

1. Find its barcode in `data/latest/comparison.csv` and read the chains' names.
2. Wrong kind or size in the title: change the rule in `products.py` and add the name to
   `tests/test_products.py`.
3. Two different products: add the words that tell them apart, so that the names
   contradict each other. Never delete a row from `data/` by hand.

### Schedule

One daily run at a quiet minute, no extra runs around Black Friday. It takes about two
minutes.

GitHub starts `schedule` events for this account hours late or not at all (F1
INC-009, INC-003 here). The on-time trigger below fills the slot when it is set up.

The `slot` gate (`python -m crossprice.schedule gate`) runs a dispatch only for
the current slot and only if no run filled it; one up to 10 minutes early waits
for the slot. GitHub's late `schedule` event then skips. Without the trigger the
schedule and the watchdog still fill each day, late. `status.json` counts every
slot as on time (a good run within 2 hours), late (later the same UTC day), held
or missed; the on-time count starts with the first slot the trigger dispatched.

### On-time trigger

cron-job.org (no VPS, no other server, D-019) calls the `workflow_dispatch` API
with a **fixed** body; `slot: auto` makes the gate pick the active slot (07:43
UTC) within 10 minutes of now, before or after. With no such slot the run skips
with a one-line reason. Otherwise it is an explicit slot: a dispatch up to 10
minutes early waits for the slot, at most one pipeline run per slot, and the run
records `dispatch.by` "trigger" (on-time accounting).

- URL: `https://api.github.com/repos/siddharthkumarx/cross-store-price-comparison/actions/workflows/daily.yml/dispatches`
- Method: `POST`
- Headers: `Authorization: Bearer <token>`, `Accept: application/vnd.github+json`.
  The token is fine-grained, this repository only, **Actions: read and write**
  and nothing else, 90-day expiry; it lives only in cron-job.org, never in the
  repository. Renew it before it expires.
- Body: `{"ref":"main","inputs":{"slot":"auto"}}`
- Schedule, time zone UTC: `43 7 * * *` (every day; no extra runs around Black
  Friday).
- Success is HTTP 204. Test the token with the body
  `{"ref":"main","inputs":{"slot":"check"}}` (runs nothing). A call at any other
  time skips, so an extra or mistimed call is harmless.

### Canvas rule (owner decision, 22 Nov 2026)

Every image's outermost background is `#F3F8F7`: never pure white `#FFFFFF`, never
dark `#0B1416`, never transparent with dark text. Cards inside stay `#FFFFFF` with
border `#E2EAE8` and radius 14 px. A screenshot of a white page is shown framed: the
page as a card (radius 14, border `#E2EAE8`) on about 40 px of `#F3F8F7`.

- `src/crossprice/visuals.py` draws `hero.svg`, `pipeline.svg` and their stills on the
  canvas with white cards. `scripts/render_media.cjs` draws the social preview's text in a
  white card on the canvas; it holds no number, so it never goes stale.
- Exceptions: the page itself (`#FFFFFF` with `#F3F8F7` bands) and the
  favicon and app-icon tiles in `src/crossprice/site_assets/icons/`.
- `node scripts/check_canvas.cjs` (run by `tests/test_canvas_rule.py`) checks every
  edge pixel of every tracked PNG and the first `<rect>` fill of every SVG, and fails
  on anything else outside the exceptions.

### Wording rule (owner's permanent rule)

No invented content, and none of these words in public files (README, templates,
dataset card, visuals, alt text, workflow step names): example(s), sample (only "free
sample" is allowed), illustrative, synthetic, invented, dummy, placeholder, mock data,
demo data, fake, lorem; prose says "such as". Chains by kind only, product names generic.
`readme.check_rendered` and `readme.template_words` fail `python -m crossprice.readme`
on a banned word before anything is written (`tests/test_readme.py`).

### Public names (owner decision, 9 Dec 2026)

Every public surface shows a chain by its alias and a product by its kind, never a chain's
name or host or a brand. The alias (kind and letter, such as "Drugstore A") sits next to
the chain in `config/chains.yml`; a chain keeps it for life and a removed chain's letter is
not used again. `products.shown_name` makes the product's name. The data files keep the
names as published. `tests/test_public_names.py` fails on a chain's name or host or a
well-known brand in the README, the dataset card, the docs, the templates, CITATION, the
page or the text and alt text of an SVG.

## Commands

```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest
uv run python -m crossprice.site --out site             # the page, from the committed data
scripts/make_media.sh                                   # README visuals and the preview image
python scripts/recount.py                               # the published numbers, counted again
```

`scripts/recount.py` reads `site/index.html`, so build the page first. It must import nothing
from `crossprice` (D-032). When you add a sentence with a number to the page, the README, the
dataset card or a picture, add it there too: the script reports a number that it does not know,
and the tests fail. No workflow runs it on the real files, so run it by hand after a change.

### Words about the day

The page and the README are files that stay until the next run. Never write "today" or "now"
beside a number. Take the day, a missing chain, a late run and the rest from `facts.py`.

### Folds

A long list folds with a checkbox and its label (`fold` in `page.html.j2`), never with a
script, and never by leaving rows out. A table on a phone names each column beside its value.

`UV_SYSTEM_CERTS=1` may be needed in the sandbox for uv to trust the proxy CA.

## Layout

```
src/crossprice/  the modules listed in docs/architecture.md
checks/          request.yml, results/<id>/ (committed evidence)
config/          chains.yml, public.yml
data/            outputs committed by the daily workflow
docs/            maintainers (this guide), architecture, matching, sources, decisions,
                 incidents, repo-settings
templates/       README and dataset card
scripts/         media, checks, recount.py
tests/           pytest; tests/lists.py holds the four small price files
```

## History rewrite of 2026-11-20

Early commits were signed with a key that the owner's GitHub account does not have,
so GitHub showed them as "Unverified". The history was rewritten once with
`git filter-repo` to drop every signature, keeping authors, committers, dates and
messages; commits are unsigned from then on (`commit.gpgsign false`). The two recon
results recorded the SHA of the commit they ran on: `git_sha` now names the
rewritten commit and `git_sha_before_rewrite` the original one, which is also the
`head_sha` of the Actions run linked in `run_url`.
