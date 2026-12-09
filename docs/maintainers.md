# Maintainers' guide

Working notes for anyone continuing this build. Read this file, then
`docs/plan.md` (the first item that is not `done`), `docs/architecture.md` and
`docs/decisions.md`.

## Goal

A daily cross-store price comparison: the same products sold by several US online
retailers, matched across stores, compared every day, with the matching precision
measured in public. Public portfolio repository of Siddharth Kumar, Founder of
SteadyData (steadydata.co). Readers: clients first, engineers second. **Every
number shown anywhere comes from a committed run** (recon results,
`data/runs.jsonl`, `data/precision/`, the Parquet history); none is typed by hand.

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

The development sandbox cannot reach retailers: never request a retailer from it.

1. Edit `checks/request.yml` (new `id`, `check: recon` or `check: catalog`, options).
2. Commit and push to `main`.
3. Start Actions, `checks`, Run workflow (`workflow_dispatch`).
4. `git pull` and read `checks/results/<id>/recon.md` and `recon.json`. Results are
   evidence: keep them.

### Scraping

- Public data only: no logins, no personal data; robots.txt respected (Protego,
  RFC 9309). No images or descriptions stored or republished.
- Never bypass CAPTCHAs or anti-bot systems: a retailer that challenges is dropped.
- No marketplaces (the large general ones), no Google.
- Excluded: alcohol, tobacco/vape, weapons, adult, CBD, medicines (D-007).
- One runner per run; at least 3 s between requests per host; one run-wide pace;
  a small fixed request budget per retailer per run; F1's back-off (D-004, D-005).
- Facts only: price differences as numbers, never judgments (D-012).

### Schedule

One daily run at a quiet minute, no extra runs around Black Friday. It must finish
in under 45 minutes on one runner.

GitHub starts `schedule` events for this account hours late or not at all (F1
INC-009, INC-003 here), so the slot is filled by the on-time trigger below.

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
  canvas with white cards. `scripts/render_media.cjs` frames `dashboard.png` and
  `dashboard-phone.png` (reduced motion) and draws the social preview's text in a
  white card on the canvas (`scripts/make_media.sh` renders them all).
- Exceptions: the dashboard page itself (`#FFFFFF` with `#F3F8F7` bands) and the
  favicon and app-icon tiles in `src/crossprice/site_assets/icons/`.
- `node scripts/check_canvas.cjs` (run by `tests/test_canvas_rule.py`) checks every
  edge pixel of every tracked PNG and the first `<rect>` fill of every SVG, and fails
  on anything else outside the exceptions.

### Wording rule (owner's permanent rule)

No invented content, and none of these words in public files (README, templates,
dataset card, visuals, alt text, workflow step names): example(s), sample (only "free
sample" is allowed), illustrative, synthetic, invented, dummy, placeholder, mock data,
demo data, fake, lorem; prose says "such as". The data dictionary column is "Real
value" with the run date. Stores by category only, product names generic.
`readme.check_rendered` and `readme.template_words` fail `python -m crossprice.readme`
on a banned word before anything is written; the stores' own text is left out of that
check (`tests/test_readme.py`).

### Public names (owner decision, 9 Dec 2026)

Every public surface shows a store by its alias and a product by a generic name,
never a store's name or host or a brand. The alias (category and letter, such as
"Beauty store A") sits next to the store in `config/retailers.yml`; a store keeps it
for life, a new store takes the next free letter and a removed store's alias moves to
`retired_aliases`, never reused (`python -m crossprice.sources --retailers-yml` keeps
them). `crossprice.naming.generic_name` makes the product name from the type and the
size or a plain option. The data files keep store ids and hosts.
`tests/test_public_names.py` fails on a store name, host or brand of the latest
offers in the README, dataset card, docs, templates, CITATION, the built dashboard or
the text and alt text of an SVG.

## Commands

```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest
uv run python -m crossprice.checks checks/request.yml   # what the checks workflow runs (runner only)
```

`UV_SYSTEM_CERTS=1` may be needed in the sandbox for uv to trust the proxy CA.

## Layout

```
src/crossprice/  polite.py, witness.py, gtin.py, screen.py, recon.py, checks.py and the
                 pipeline modules listed in docs/architecture.md
checks/          candidates.yml, request.yml, results/<id>/ (committed evidence)
config/          retailers.yml (generated from recon evidence), screen-review.yml
data/            pipeline outputs committed by the daily workflow
docs/            maintainers (this guide), architecture, decisions, plan, sources,
                 incidents, precision, repo-settings
tests/           pytest
```

## History rewrite of 2026-11-20

Early commits were signed with a key that the owner's GitHub account does not have,
so GitHub showed them as "Unverified". The history was rewritten once with
`git filter-repo` to drop every signature, keeping authors, committers, dates and
messages; commits are unsigned from then on (`commit.gpgsign false`). The two recon
results recorded the SHA of the commit they ran on: `git_sha` now names the
rewritten commit and `git_sha_before_rewrite` the original one, which is also the
`head_sha` of the Actions run linked in `run_url`.
