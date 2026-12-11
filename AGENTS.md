# AGENTS.md

Instructions for AI coding agents and AI code reviewers working on GameLedger. People should start with
[CONTRIBUTING.md](CONTRIBUTING.md); everything here applies to them too.

## What this is

A Home Assistant custom integration (`custom_components/game_ledger`, installed through HACS) that records play
time, achievements and presence from Steam, Xbox, PlayStation, Epic Games, Nintendo Switch, GOG and PC process
sensors into a local SQLite file, and shows it on a sidebar page (**Games**), dashboard cards, entities, events and
Assist sentences.

## Layout

| Path | What |
| --- | --- |
| `custom_components/game_ledger/api.py` | One client per source. All network calls live here. |
| `custom_components/game_ledger/parsers.py` | Pure functions from API JSON to plain dicts. Validate and drop anything unexpected here. |
| `custom_components/game_ledger/store.py` | SQLite schema and queries. Runs in the executor, never on the event loop. |
| `custom_components/game_ledger/ledger.py` | Scheduling, jobs, rate limits, caching, repair issues and events. |
| `custom_components/game_ledger/websocket_api.py` | Commands the Games page reads. Validate every field with voluptuous. |
| `tools/panel.html` | The Games page source (one file: style, markup, script). Built into `frontend/game-ledger-panel.js`. |
| `custom_components/game_ledger/frontend/game-ledger-cards.js` | The dashboard cards. |
| `tests/` | pytest (integration). `tests/ui/` Playwright (Games page and cards) against `tests/ui/harness.html`. |

## Commands

```bash
.venv/bin/pytest -q -p no:cacheprovider --cov -W error::DeprecationWarning   # 100% lines and branches
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/mypy                                                              # strict
.venv/bin/python tools/build_panel.py           # after editing tools/panel.html (CI runs --check)
npx playwright test                             # Node 24; fails below 100% panel coverage
```

## Rules that reviews enforce

1. **Coverage stays at 100%** for Python (lines and branches) and the panel (lines, branches, functions). Remove dead
   branches rather than adding tests that cannot happen in practice. Browser tests click and type like a person.
2. **Untrusted data stays data.** Anything from Steam, Xbox, PlayStation, Epic, Nintendo, GOG, Wallhaven or the user
   is text: build DOM with `textContent` and attributes, never `innerHTML`; put URLs into CSS only through
   `JSON.stringify` after `new URL()` validation; accept image and video URLs only from the hosts the parsers allow.
3. **No secrets anywhere.** Never log, return or raise with a URL, header or body that can carry a key or token.
   Diagnostics redact every credential. Test data uses made-up names and IDs only.
4. **Gentle on APIs.** New calls go through `ledger.py`'s schedule or `_cached`, respect documented limits (OpenXBL
   150/hour, Wallhaven 45/minute) and back off on errors.
5. **Never block the event loop.** SQLite and file work go through `hass.async_add_executor_job` / `ledger.db`.
6. **User-facing text** lives in `strings.json` (copied to `translations/en.json`). Keep German, Spanish and French
   keys in step: `tests/test_translations.py` checks keys, placeholders and code spans.
   On the Games page, wrap text in `tx('…')` (or `tn(n, one, many)` for counts, `N('…')` in tables) and add it to
   `tools/panel-text.json`; on the cards, use `t("…")` and the `TEXT` table. Their tests fail on any missing key.
7. **Charts follow the palette.** Platform colours are fixed and validated for colour-blind separation and 3:1
   contrast on every theme surface; never add a hue or reuse one for something else.
8. **Accessibility**: real buttons and labels, visible focus, `aria-pressed` for toggles, and reduced motion respected.
9. **Home Assistant quality scale**: the integration meets Platinum (`quality_scale.yaml`). Keep typing strict, keep
   `PARALLEL_UPDATES`, entity translation keys and repair issues as they are.
10. **One change per pull request**, with a CHANGELOG entry under **Unreleased** written for users.

## Reviewing a pull request

Look first for, in order: secrets or personal data; untrusted text reaching markup, CSS or URLs unchecked; network
calls outside the schedule or cache; blocking I/O on the event loop; missing input validation on websocket commands
and config flows; behaviour without a test; user-facing text outside `strings.json`; visual changes without
screenshots. Prefer specific, line-anchored findings with a concrete failure scenario over style remarks; ruff and
mypy already cover style.
