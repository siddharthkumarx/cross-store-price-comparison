#!/bin/sh
# Render every visual from the committed data (offline, no request to a shop).
#
#   scripts/make_media.sh [data-dir]   # default data/; writes assets/
#
# Needs: uv, Node with Playwright (Chromium).
set -eu
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
data="${1:-data}"

uv run python -m crossprice.visuals --data "$data" --out assets
node scripts/render_media.cjs social src/crossprice/site_assets/fonts assets/social-preview.png
ls -la assets
