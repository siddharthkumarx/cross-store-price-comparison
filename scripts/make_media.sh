#!/bin/sh
# Render every visual and media file from the committed data (offline, no store requests).
#
#   scripts/make_media.sh [data-dir]   # default data/; writes assets/ and media/
#
# A data dir other than data/ (such as an earlier run's data/, from git archive) renders
# the visuals and media from that committed run; the README is always rendered from data/.
#
# Needs: uv, Node with Playwright (Chromium), ffmpeg with libx264.
set -eu
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
data="${1:-data}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

uv run python -m crossprice.visuals --data "$data" --retailers config/retailers.yml --out assets
uv run python -m crossprice.readme
uv run python -m crossprice.site --data "$data" --retailers config/retailers.yml --out "$work/site"
node scripts/render_media.cjs dashboard "$work/site" assets/dashboard.png 1280
node scripts/render_media.cjs dashboard "$work/site" assets/dashboard-phone.png 390
stores="$(grep -c '^- id:' config/retailers.yml)"
products="$(python3 -c '
import json
import sys
runs = [json.loads(line) for line in open(sys.argv[1] + "/runs.jsonl") if line.strip()]
good = [r for r in runs if r.get("status") in ("ok", "partial")]
print(format(good[-1]["comparison"]["products_matched"], ","))
' "$data")"
node scripts/render_media.cjs social src/crossprice/site_assets/fonts "$stores" "$products" assets/social-preview.png
uv run python -c "
from pathlib import Path
from crossprice.visuals import collect, hero_square
Path('$work/hero-square.svg').write_text(hero_square(collect(Path('$data'), Path('config/retailers.yml'))).render())
"
node scripts/render_media.cjs frames "$work/hero-square.svg" "$work/frames"
mkdir -p media
ffmpeg -loglevel error -y -framerate 30 -i "$work/frames/f%04d.png" \
  -c:v libx264 -pix_fmt yuv420p -crf 20 -preset slow -movflags +faststart media/linkedin-hero.mp4
ls -la assets/*.svg assets/*.png media/linkedin-hero.mp4
