# Security policy

## Reporting a vulnerability

Please report security issues privately through
[GitHub security advisories](https://github.com/daredoole/GameLedger/security/advisories/new),
not in public issues. You can expect a reply within a week.

## What GameLedger stores

- **Credentials**: the Steam Web API key, OpenXBL API key and Epic Games sign-in (a refresh token that rotates on every use) are stored in Home Assistant's config entry. They are sent only to the service they belong to, over HTTPS.
- **Epic Games sign-in** uses the same public launcher client as the Epic Games Launcher and open-source launchers such as Legendary. The one-time authorization code is exchanged immediately and never stored.
- **Play history** is stored locally in `game_ledger.db` in the Home Assistant config folder and deleted when the integration is removed.
- **Diagnostics** redact every key, token and account id.

## Supported versions

Only the latest release receives fixes.
