# Security policy

## Reporting a vulnerability

Please report security issues privately through
[GitHub security advisories](https://github.com/daredoole/GameLedger/security/advisories/new),
not in public issues. You can expect a reply within a week.

## What GameLedger stores

- **Credentials**: the Steam Web API key, OpenXBL API key, Microsoft OAuth tokens and Epic Games sign-in (a refresh token that rotates on every use) are stored in Home Assistant's config entry. They are sent only to the service they belong to, over HTTPS.
- **Microsoft sign-in** uses a public client ID for device authorization or the administrator’s own Home Assistant Application Credentials for web authorization. Each player authorizes Xbox access separately. The short code is displayed only during setup. GameLedger stores the resulting grant in its own config entry and excludes it from diagnostics.
- **Epic Games sign-in** uses the same public launcher client as the Epic Games Launcher and open-source launchers such as Legendary. The one-time authorization code is exchanged immediately and never stored.
- **Your notes** (status, rating, price paid and notes per game) are stored in the same local database. Only the player's linked Home Assistant user or an admin can change a linked player's notes; notes are capped at 2,000 characters and always shown as text.
- **Play history** is stored locally in `game_ledger.db` in the Home Assistant config folder and deleted when the integration is removed.
- **Diagnostics** redact every key, token, account id and gamertag.

## How it is checked

- `tests/test_notes.py`: every notes field is validated (status, rating, length, price range, NaN and infinity) and only the right user can save them.
- `tests/test_security.py`: websocket input validation, authentication, SQL injection through game ids, the static file path, and that failures never log credentials.
- `tests/ui/security.spec.mjs`: hostile game names, achievement text and image URLs render as text and never run script, inject styles or contact other hosts.
- Diagnostics are tested to contain no keys, tokens, account ids or gamertags.
- On every push: CodeQL (Python, JavaScript and the workflows, `security-extended` queries), zizmor, gitleaks over the full history, npm audit, dependency review on pull requests, and OpenSSF Scorecard. Every action is pinned to a commit and every workflow starts with no permissions.
- Releases carry signed build provenance: `gh attestation verify game_ledger.zip --repo daredoole/GameLedger`.

## Supported versions

Only the latest release receives fixes.
