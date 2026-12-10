# Contributing

Thanks for helping! Bug reports, ideas and pull requests are all welcome.

## Getting started

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/pytest
```

## Ground rules

- **Tests stay at 100% line and branch coverage.** CI fails below that. Prefer tests that exercise real behaviour (the store is a real SQLite file in tests; HTTP is faked at the session level).
- **Lint and format with ruff**: `ruff check . && ruff format --check .`
- **The Games page is `tools/panel.html`.** Edit that, then run `python tools/build_panel.py`; CI checks the bundle is up to date. `python tools/demo.py` plus `python -m http.server` gives you a preview with made-up data at `/tools/preview/` (add `?open` to show a game's detail, `?narrow` for the phone layout).
- **Never log or return secrets.** API keys travel in request parameters and headers; errors must not include URLs or response bodies that could carry them. Diagnostics redact every credential.
- **Be gentle with the APIs.** OpenXBL's free tier allows 150 calls an hour, and Steam's Web API has daily limits. New calls should fit the existing schedule in `ledger.py`.
- Keep user-facing text in `strings.json` (and copy it to `translations/en.json`).

## Releasing

1. Bump the version in `manifest.json`, `const.py` and `pyproject.toml`, and add a CHANGELOG entry.
2. Tag `vX.Y.Z` and push the tag. The release workflow checks the versions match, zips the integration for HACS and publishes a GitHub release.
