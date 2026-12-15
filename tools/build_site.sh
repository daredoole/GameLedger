#!/usr/bin/env bash
# Assemble the documentation site and demo in _site: the landing page, the screenshots and the Games page on made-up data.
set -euo pipefail
cd "$(dirname "$0")/.."
python tools/demo.py
python tools/build_panel.py
rm -rf _site
mkdir -p _site/demo
cp -r tools/site/wrapped _site/
cp tools/site/index.html _site/
cp -r docs/images _site/images
cp tools/site/demo/index.html tools/preview/demo.json custom_components/game_ledger/frontend/game-ledger-panel.js _site/demo/
