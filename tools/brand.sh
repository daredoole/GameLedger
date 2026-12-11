#!/usr/bin/env bash
# Render custom_components/game_ledger/brand/ from docs/images/brand/*.svg, trimmed to the artwork as
# github.com/home-assistant/brands asks. Needs Node with Playwright (npm ci) and ImageMagick 7.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
WORK="$work" node --input-type=module <<'JS'
import { chromium } from "playwright";
import { readFileSync } from "node:fs";
const browser = await chromium.launch();
const page = await browser.newPage();
for (const [name, width, height] of [["mark", 2048, 2048], ["wordmark", 4480, 960], ["wordmark-light", 4480, 960]]) {
  const svg = readFileSync(`docs/images/brand/${name}.svg`, "utf8").replace("<svg ", `<svg width="${width}" height="${height}" `);
  await page.setViewportSize({ width, height });
  await page.setContent(`<style>html,body{margin:0;background:transparent}svg{display:block}</style>${svg}`);
  await page.screenshot({ path: `${process.env.WORK}/${name}.png`, omitBackground: true });
}
await browser.close();
JS
out=custom_components/game_ledger/brand
png=(-strip -interlace PNG -define png:compression-level=9 -define png:compression-filter=5)
side=$(magick "$work/mark.png" -trim -format "%[fx:max(w,h)]" info:)
magick "$work/mark.png" -trim +repage -background none -gravity center -extent "${side}x${side}" "$work/icon.png"
magick "$work/icon.png" -filter Lanczos -resize 512x512 "${png[@]}" "$out/icon@2x.png"
magick "$work/icon.png" -filter Lanczos -resize 256x256 "${png[@]}" "$out/icon.png"
for pair in wordmark:logo wordmark-light:dark_logo; do
  magick "$work/${pair%%:*}.png" -trim +repage "$work/trimmed.png"
  magick "$work/trimmed.png" -filter Lanczos -resize x256 "${png[@]}" "$out/${pair##*:}@2x.png"
  magick "$work/trimmed.png" -filter Lanczos -resize x128 "${png[@]}" "$out/${pair##*:}.png"
done
