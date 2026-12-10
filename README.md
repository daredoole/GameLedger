<p align="center"><img src="docs/images/icon.png" width="112" alt=""></p>

<h1 align="center">GameLedger</h1>

<p align="center">
Your Steam, Xbox and Epic Games play history in Home Assistant:<br>
hours per day and week, what you're playing now, achievements and lifetime totals, on one page.
</p>

<p align="center">
<a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=daredoole&repository=GameLedger&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open in HACS"></a>
</p>

<p align="center">
<a href="https://github.com/daredoole/GameLedger/actions/workflows/ci.yml"><img src="https://github.com/daredoole/GameLedger/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
<a href="https://github.com/daredoole/GameLedger/actions/workflows/validate.yml"><img src="https://github.com/daredoole/GameLedger/actions/workflows/validate.yml/badge.svg" alt="Validate"></a>
<a href="https://github.com/daredoole/GameLedger/actions/workflows/security.yml"><img src="https://github.com/daredoole/GameLedger/actions/workflows/security.yml/badge.svg" alt="Security"></a>
<a href="https://scorecard.dev/viewer/?uri=github.com/daredoole/GameLedger"><img src="https://api.scorecard.dev/projects/github.com/daredoole/GameLedger/badge" alt="OpenSSF Scorecard"></a>
<img src="https://img.shields.io/badge/coverage-100%25%20Python%20%2B%20panel-brightgreen" alt="100% test coverage of the integration and the panel">
<a href="https://github.com/sponsors/daredoole"><img src="https://img.shields.io/badge/sponsor-%E2%9D%A4-db61a2" alt="Sponsor"></a>
</p>

![The Games page: now playing, hours per day by platform, achievements over time and a play calendar](docs/images/overview.png)

## What you get

- **A Games page in the sidebar.** Hours per day stacked by platform, cumulative achievements, a year-long play calendar, when in the day you play, most-played games, recent unlocks, and your whole library with cover art. Tap any game for its history, sessions and achievements.
- **Entities for automations and dashboards.** Now playing (with cover art), playing on/off, play time today and this week, lifetime play time, achievements and Gamerscore.
- **History from before you installed it.** Lifetime totals are placed on the days you were probably playing, using achievement unlock dates, last-played dates, Steam's two-week total and Steam Replay. These estimates are hatched in the charts, and you can hide them.
- **No idle time.** If a game is left open (or crashes and its launcher hangs) while Steam shows you as Away, that time is not counted.

<table>
<tr>
<td><img src="docs/images/game.png" alt="A game's detail: play history, recent sessions and achievements"></td>
<td width="30%"><img src="docs/images/phone.png" alt="The Games page on a phone"></td>
</tr>
</table>

## Set up (about two minutes)

1. **Install.** Click **Open in HACS** above, then **Download**, and restart Home Assistant.
   Without HACS: copy `custom_components/game_ledger` into your `config/custom_components` folder and restart.
2. **Add it.** Go to **Settings → Devices & services → Add integration** and pick **GameLedger**.
3. **Pick your accounts.** Choose any of Steam, Xbox and Epic Games. Each one is a single short screen:

   | Account | You paste | Where it comes from |
   |---|---|---|
   | Steam | A Web API key and your profile link | [steamcommunity.com/dev/apikey](https://steamcommunity.com/dev/apikey) (any domain, for example `localhost`) |
   | Xbox | An OpenXBL API key | Sign in at [xbl.io](https://xbl.io/) with your Xbox account and create a key. OpenXBL is a free Xbox Live API. |
   | Epic Games | A one-time code | The setup screen links to Epic's sign-in page. Copy the `authorizationCode` value, or paste the whole page. |

   Every key and code is checked as you enter it, so a typo shows up straight away.
4. **Done.** Open **Games** in the sidebar. The first sync takes a minute.

For Steam achievements and play time, your profile's **Game details** must be **Public** ([privacy settings](https://steamcommunity.com/my/edit/settings)). If it isn't, GameLedger raises a repair notice that tells you exactly that.

## How accurate is it?

GameLedger keeps every reading and works out the change since the last one, so daily and weekly totals build up from the day you install it.

| Account | How often | What's exact |
|---|---|---|
| Steam | Presence every minute, library every 15 minutes | Sessions to the minute while the game is running. Daily and weekly totals. |
| Xbox | Presence every 2 to 4 minutes, play time hourly | Sessions to a few minutes. Daily and weekly totals. |
| Epic Games | Hourly | Daily and weekly totals. Epic uploads play time when you quit a game, so a long evening appears in one go at the end. |

Polling Epic more often would not make it more precise: Epic only reports a lifetime total, updated when a game closes. Epic counts play through the Epic Games Launcher; games started from other launchers don't report time to Epic.

## Entities

| Entity | Example | Notes |
|---|---|---|
| `sensor.gameledger_now_playing` | `Starfall Tactics` | Cover art as the entity picture; `source` and `since` attributes. |
| `binary_sensor.gameledger_playing` | `on` | Also one per account that reports live play (Steam, Xbox). |
| `sensor.gameledger_play_time_today` | `1.5 h` | Also per account. Resets at midnight. |
| `sensor.gameledger_play_time_this_week` | `9.2 h` | Week starts on Monday. |
| `sensor.steam_lifetime_play_time` | `1,204 h` | One per account. |
| `sensor.steam_achievements` | `412` | Steam and Xbox. |
| `sensor.xbox_gamerscore` | `23,450` | |
| `button.gameledger_sync_now` | | Syncs every account now. |

Example: dim the lights when a game starts.

```yaml
automation:
  - alias: Game on
    triggers:
      - trigger: state
        entity_id: binary_sensor.gameledger_playing
        to: "on"
    actions:
      - action: light.turn_on
        target: { entity_id: light.living_room }
        data: { brightness_pct: 25 }
```

## Options

**Settings → Devices & services → GameLedger → Configure**

- **Show Games in the sidebar**: turn the page off if you only want the entities.
- **Idle after**: how long Steam must show you as Away, with a game open, before that time stops counting (default 10 minutes).

To add or remove an account or replace a key, use **⋮ → Reconfigure**. If a key stops working or the Epic sign-in expires (after about three weeks without Home Assistant running), Home Assistant asks you to sign in again.

## Privacy

- Keys and the Epic sign-in are stored in Home Assistant's config entry, like any other integration's credentials. They are only sent to the service they belong to.
- Play history is kept in `game_ledger.db` in your config folder and never leaves Home Assistant. Removing the integration deletes it.
- Downloaded diagnostics leave out every key, token and account id.
- Cover art and avatars load straight from Steam, Xbox and Epic's image servers in your browser.

## Troubleshooting

- **"Steam hides this library"**: set Steam **Game details** to **Public**, then try again.
- **"Epic did not accept that code"**: codes work once and expire within minutes. Open the link again for a fresh one.
- **Xbox shows "hourly limit reached"**: OpenXBL's free plan allows 150 calls an hour. GameLedger stays under it on its own, but other tools using the same key count too. It recovers by itself.
- **Something else**: open an [issue](https://github.com/daredoole/GameLedger/issues) and attach diagnostics (**⋮ → Download diagnostics**).

## Support the project

GameLedger is free and open source. If it's useful to you, you can [sponsor on GitHub](https://github.com/sponsors/daredoole) or [buy me a coffee](https://buymeacoffee.com/daredoole). Thank you!

## Development

```bash
python3.13 -m venv .venv && .venv/bin/pip install -r requirements_test.txt
.venv/bin/pytest            # 100% line and branch coverage is enforced
.venv/bin/ruff check . && .venv/bin/ruff format --check .

npm ci && npx playwright install chromium   # Node 24
npx playwright test         # clicks through the panel in Chromium; 100% of its code must run
```

Every push runs the integration tests on the oldest supported and the current Home Assistant, the browser tests,
hassfest and HACS validation, CodeQL (Python, JavaScript and the workflows), a workflow audit (zizmor), a secret
scan of the full history (gitleaks), an npm audit and OpenSSF Scorecard.

The Games page is one plain HTML file, `tools/panel.html`. After editing it, run `python tools/build_panel.py` to regenerate the panel bundle. To preview it with made-up data:

```bash
python tools/demo.py && python -m http.server 8000   # then open http://localhost:8000/tools/preview/
```

See [CONTRIBUTING.md](CONTRIBUTING.md). GameLedger is not affiliated with Valve, Microsoft or Epic Games.

## License

[MIT](LICENSE)
