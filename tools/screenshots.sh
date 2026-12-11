#!/usr/bin/env bash
# Render the README's screenshots from synthetic data, then convert them to WebP.
set -euo pipefail
cd "$(dirname "$0")/.."
python tools/demo.py
npx playwright test --config playwright.docs.config.mjs
for png in docs/images/*.png; do
  ffmpeg -loglevel error -y -i "$png" -c:v libwebp -quality 82 "${png%.png}.webp"
  rm "$png"
done
