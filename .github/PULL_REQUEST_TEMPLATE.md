<!-- One feature or fix per pull request. Thanks for contributing! -->

## What and why

<!-- What changes for the person using GameLedger, and why. Link the issue: "Fixes #123". -->

## How it was tested

<!-- Commands you ran, and what you clicked through in Home Assistant if it touches the Games page or cards. -->

## Screenshots

<!-- For any change to the Games page, the cards or the setup screens: before and after. Use made-up data
(`python tools/demo.py`), never a real account. -->

## Checklist

- [ ] `pytest` passes with 100% line and branch coverage
- [ ] `npx playwright test` passes with 100% panel coverage (when the Games page or cards changed)
- [ ] `ruff check . && ruff format --check .` and `mypy` are clean
- [ ] `python tools/build_panel.py --check` passes (when `tools/panel.html` changed)
- [ ] User-facing text is in `strings.json` and `translations/en.json`; other languages updated or left for translators
- [ ] `CHANGELOG.md` has an entry under **Unreleased**, written for users
- [ ] README updated if behaviour, setup or entities changed (`tests/test_readme.py` checks actions, events, entities, options, blueprints and screenshots); `npm run screenshots` for a changed section that has one
- [ ] No secrets, tokens, real account names, gamertags, IDs or screenshots of real accounts in code, tests or this description
- [ ] New network calls fit the rate limits in `ledger.py`, and untrusted text stays text (no `innerHTML`)
- [ ] If an AI assistant helped: I have read, run and understood every line, and I take responsibility for it
