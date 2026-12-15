# Contributing

Thanks for helping! Bug reports, ideas and pull requests are all welcome.

## Getting started

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/pytest

# The Games page, in a real browser (Node 24):
npm ci
npx playwright install chromium
npx playwright test
```

`npx playwright test` fails unless every line, branch and function of the panel ran. When you run only some
tests (`npx playwright test modal`), set `UI_COVERAGE_REPORT_ONLY=1` to report coverage without failing on it;
`coverage-ui/index.html` shows what is missing.

For the Playnite extension, run `./playnite/test-reporting.ps1` in Windows PowerShell 5.1. It creates a temporary data directory and a temporary HTTP listener on `localhost` above port 1024. The test uses fictional games and needs neither Playnite nor Home Assistant. Keep the separate live Playnite and GameActivity verification on the [roadmap](docs/ROADMAP.md) until it has been performed.

## Ground rules

- **Tests stay at 100% coverage**: every line and branch of the integration (pytest) and every line, branch and function of the panel (Playwright, `tests/ui/`). CI fails below that. Prefer tests that exercise real behaviour (the store is a real SQLite file in tests; HTTP is faked at the session level).
- **Lint, format and type-check**: `ruff check . && ruff format --check . && mypy` (strict). `pre-commit install` runs them, plus the bundle and translation checks, before each commit.
- **The icon and logos** in `custom_components/game_ledger/brand/` are rendered from `docs/images/brand/*.svg` by `tools/brand.sh`; `tests/test_brand.py` checks them against Home Assistant's brand rules.
- **The Games page is `tools/panel.html`.** Edit that, then run `python tools/build_panel.py`; CI checks the bundle is up to date. `python tools/demo.py` plus `python -m http.server` gives you a preview with made-up data at `/tools/preview/` (add `?open` to show a game's detail, `?narrow` for the phone layout). `tools/build_site.sh` builds the documentation site and its demo into `_site/`; the Site workflow publishes it to GitHub Pages on each release.
- **Panel tests click, not call.** `tests/ui/` drives the shipped `game-ledger-panel.js` against a stand-in for Home Assistant and synthetic data (`tests/ui/fixtures/demo.json`, refreshed with `python tools/demo.py tests/ui/fixtures/demo.json`). Cover a new control by using it the way a person would.
- **Text from Steam, Xbox and Epic is untrusted.** The panel builds every element with `textContent` and attributes, never `innerHTML`; `tests/ui/security.spec.mjs` checks hostile names and URLs stay inert.
- **Never log or return secrets.** API keys travel in request parameters and headers; errors must not include URLs or response bodies that could carry them. Diagnostics redact every credential.
- **Be gentle with the APIs.** OpenXBL's free tier allows 150 calls an hour, and Steam's Web API has daily limits. New calls should fit the existing schedule in `ledger.py`.
- Keep user-facing text in `strings.json` (and copy it to `translations/en.json`).

## Pull requests

- One feature or fix per pull request, from a branch. The template's checklist is what review looks at.
- Commit messages: a short imperative subject ("Add Wallhaven backgrounds"), then a body that says why.
- [AGENTS.md](AGENTS.md) lists the rules reviews enforce, for people and AI tools alike.
- **AI-assisted contributions are welcome** when you have read, run and understood every line, the tests are real,
  and you can answer questions about it. Do not paste real account data into an assistant or a pull request.
- Be kind: see the [code of conduct](CODE_OF_CONDUCT.md).

## Releasing

1. Bump the version in `manifest.json`, `const.py` and `pyproject.toml`, and add a CHANGELOG entry.
2. Tag the tested tip of `main` as `vX.Y.Z` and push the tag. The release workflow checks the versions match, zips the integration for HACS and publishes a GitHub release.
3. Verify the separate Site run on `main`. Pages accepts only that branch. The release dispatch passes the tagged commit so Site refuses to publish a different build. To retry, run Site on `main` with the same release SHA.

4. Once Pages finishes, verify the public files against the release tag. Run the following from the repository root with the GitHub CLI signed in and the release tag fetched. The check reads the tagged files directly from Git, so it also works on a newer checkout.

```bash
set -eu
tag=v0.23.0
work=$(mktemp -d)
mkdir -p "$work/site/demo" "$work/site/wrapped"
gh release download "$tag" --pattern game_ledger.zip --dir "$work"
gh attestation verify "$work/game_ledger.zip" --repo daredoole/GameLedger \
  --source-ref "refs/tags/$tag" --source-digest "$(git rev-parse "refs/tags/$tag^{commit}")" \
  --signer-workflow daredoole/GameLedger/.github/workflows/release.yml
files=(index.html demo/index.html demo/game-ledger-panel.js demo/demo.json)
if git cat-file -e "$tag:tools/site/wrapped/index.html" 2>/dev/null; then
  files+=(wrapped/index.html wrapped/card.js)
fi
for file in "${files[@]}"; do
  curl -fsSL "https://daredoole.github.io/GameLedger/$file" -o "$work/site/$file"
done
python tools/verify_release.py "$tag" "$work/game_ledger.zip" "$work/site"
```

The check compares every integration file, the landing page, demo, panel and any tagged Wrapped viewer files byte for byte. Demo dates change at build time, so it checks that games, the latest 60 unlocks and the longer history are present. If Pages still serves the previous build, confirm the deployed commit and retry after the cache refreshes.

### Restoring shared links

When rolling back Pages, keep the viewer at `/GameLedger/wrapped/`. For an older build, restore both `index.html` and `card.js` from the last compatible `tools/site/wrapped/` directory and keep the copy step in `tools/build_site.sh`. Redeploy and test an existing link in a signed-out browser. Recipients can reuse their original links once the viewer is back. Restarting Home Assistant alone cannot restore a missing public page.

### Checking an intentionally updated landing page

Keep the tag-only check for release day. If the landing page later changes independently, find the successful [Site run](https://github.com/daredoole/GameLedger/actions/workflows/site.yml) that published the page. Confirm its commit and fetch the history back to the release tag. For example, run 49326976076 updated the Marketplace link after v0.23.0. Using the download and site files from above, run

```bash
run=49326976076
landing=$(gh run view "$run" --json headSha,headBranch,workflowName,conclusion \
  --jq 'select(.workflowName == "Site" and .headBranch == "main" and .conclusion == "success") | .headSha')
python tools/verify_release.py "$tag" "$work/game_ledger.zip" "$work/site" --landing-commit "$landing"
```

Only the landing page uses the specified commit. The verifier checks its ancestry and rejects changes to the integration, panel sources, demo artwork, demo code or build scripts. The signed ZIP and deployed demo still have to match the release.
