# Changelog

All notable changes to GameLedger are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/).

## [0.1.1] - 2026-12-09

### Fixed

- History imported from other collectors could store timestamps and objects encoded twice, which stopped the Steam library, Epic and estimate jobs. The database is now migrated on start.
- Diagnostics no longer include the Xbox gamertag.
- Sorting the library by name failed when a game had no name yet; such games now show as "Unknown game".
- Double-clicking a game opened its details and closed them again at once.

### Added

- Browser tests that click through every part of the Games page, with 100% coverage of its code.
- Security tests and scanning: CodeQL, zizmor, gitleaks, npm audit, dependency review and OpenSSF Scorecard.

## [0.1.0] - 2026-12-09

### Added

- Guided setup for Steam, Xbox (OpenXBL) and Epic Games, with every key and code checked as it is entered.
- Reconfigure (add or remove accounts, replace keys) and sign-in-again flows; options for the sidebar page and idle detection.
- A **Games** sidebar page: hours per day by platform, achievements over time, play calendar, time-of-day heatmap, most played, recent unlocks, library and per-game detail.
- Entities: now playing, playing, play time today and this week, lifetime play time, achievements, Gamerscore and a Sync now button.
- Estimates for play before installation from achievement dates, last-played dates, Steam's two-week total and Steam Replay.
- Steam idle detection: time spent Away with a game open is not counted.
- Repair notices when Steam game details are private; redacted diagnostics.
