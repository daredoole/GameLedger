# Roadmap

GameLedger's aim: the one place for every hour you play, across every platform, that your home can act on. Apps such as Exophase, TrueAchievements, PSNProfiles, Backloggd and Playnite each cover one part; none joins play time from every platform with home automation and family screen time.

Every release keeps 100% test coverage (Python and browser), the security checks, every CI check green, and one feature per pull request.

## In 0.30.0

1. **History intelligence** — Explore the timeline, find gaps and see which sources could recover missing durations. Keep measured, estimated and undated play separate.
2. **Wrapped 2.0** — Tell personal stories with animated statistics, cinematic transitions and shareable recap videos.
3. **Game discovery** — Suggest unfinished games that fit the time available and the player’s preferences.
4. **Achievement hunting 2.0** — Plan completion with progress, difficulty estimates and an ordered path through achievements.

## In 0.31.0

5. **Library showcase** — Browse a collection with optional motion and totals for each purchase currency.

Wrapped also exports the full monthly or annual story as one scrolling PDF.

## Next priorities after 0.31.0

6. **Gaming command center** — Bring live play, energy use and opt-in room controls together on a wall display.
7. **1.0 polish** — Audit every view, improve performance and first-run setup, and strengthen regression testing.

The [development plan](DEVELOPMENT_PLAN.md#next-seven-priorities) tracks individual steps and outstanding hardware checks.

## Personalize

- [x] Look and feel: themes, accent colour, backgrounds (now playing, game artwork, image link, plain) with blur and strength, card opacity and custom CSS, saved per Home Assistant user.
- [x] Your equipped Steam profile background, animated ones included.
- [x] Steam Points Shop backgrounds from your most played games.
- [x] A free wallpaper search (Wallhaven, safe-for-work only), through Home Assistant so the browser never calls it directly.
- [x] A light theme, and following Home Assistant's light or dark setting.
- [x] Layout: choose and reorder the sections of the Games page, compact density.

## 0.5: the game page and backlog

- [x] Every game gets its own address, so the back button and sharing work.
- [x] **Play** (Steam, GOG Galaxy) and **Store** buttons at the top of a game's details. Xbox has no launcher link a browser can open.
- [x] Achievement rarity (Steam global percentages, Xbox rarity, PlayStation earned rate), the rarest unlock, rarity filters and "next to chase".
- [x] Sessions per game: longest and average session, streaks.
- [x] Your status (Backlog, Playing, Beaten, 100%, Dropped, Wishlist), rating, notes and price paid (cost per hour).
- [x] One game owned on several platforms shows as one, with the split.
- [x] Library filters (never played, under an hour, nearly 100%, status, genre), grid or list, and smooth scrolling for 5,000+ games.
- [x] Search everywhere (Ctrl+K): games, friends and achievements.

## 0.6: native to Home Assistant

- [x] Calendar entity of play sessions.
- [x] To-do entity for the backlog.
- [x] Image entity with the now-playing cover.
- [x] Event entities for sessions and achievements.
- [x] Long-term statistics of play time per platform.
- [x] Streak, achievements-this-week and most-played-this-week sensors.
- [x] Blueprints: rare achievement alert, game started scene, backlog nudge.

## 0.6.x: real history from before installation

Real play time, not estimates, from sources that keep history. Each import is idempotent, never overlaps tracked sessions, and records where its data came from.

- [x] Steam process log import: the Steam client's `gameprocess_log.txt` records game starts and exits on that computer, but Steam trims it as it grows, so it usually covers weeks to a few months, not years. Upload it on the Games page; sessions become real tracked history.
- [x] Nintendo Switch history: the last month of daily play per player and game, from Home Assistant's Nintendo integration.
- [ ] Nintendo monthly reports (up to 12 months back), once their format is checked on a live Switch.
- [x] Data source on every session and day (tracked, Steam log, Nintendo history), shown in the daily chart and a game's sessions; exports follow with 1.0.
- [x] Steam Replay session counts: a month's hours go on about as many days as it had sessions.
- [x] Steam Replay lifetime first-play dates, annual streak comparison and best reported single-year game streak. Checked the [field definitions](https://github.com/SteamDatabase/Protobufs/blob/master/webui/service_salefeature.proto) and two public Replay responses, including one without streaks. Keep these dates separate from session accounting.

Checked and left for later: GOG's gameplay sessions endpoint (unverified, needs a live account), PlayStation `playCount` (PlayStation stays in preview), Xbox Playback (a time-limited Microsoft site without an API).

## 0.7: insights and a year in review

Records and recaps first, since the yearly recap builds on them.

- [x] Personal records and milestones, as events too.
- [x] Records and milestones on the Games page.
- [x] Monthly recap alongside the weekly report.
- [x] Goals with progress (games finished, hours per week).
- [x] Genre and time-of-day mix, compared year on year.
- [x] Wrapped: a yearly recap to scroll through, shareable as an image.

## 0.8: family

- [x] Weekday, weekend and holiday limits; a bonus-time button.
- [x] Ask for more time from a phone; a parent approves from the notification.
- [x] Earn time by finishing chores in a Home Assistant to-do list.
- [x] Pause through the console's own integration instead of cutting power.
- [x] A weekly summary across all children.

## 0.9: more sources

- [x] Playnite reporting extension for the PC games account (preview).
- [x] Run the reporting extension in Windows PowerShell 5.1 with fictional SDK objects and a loopback receiver. Test library batches, game switches, stale stops, heartbeats, restart and disconnect.
- [x] Check GameActivity 3.7 [session fields](https://github.com/Lacro59/playnite-gameactivity-plugin/blob/v3.7/source/Models/Activity.cs#L60-L66) and [filename handling](https://github.com/Lacro59/playnite-plugincommon/blob/f4296738def99fce6cfba1fa984fec14fe88c4fc/CommonPlayniteShared/Database/ItemCollection.cs#L191-L206) against the upstream source. Test filename-only IDs, conflicting IDs and malformed exports with fictional files.
- [ ] Verify the extension and GameActivity import with a live Windows installation. Compare a completed session in Playnite to the import preview, confirm the correct game and duration, then repeat the preview to check for duplicates.
- [x] RetroAchievements.
- [x] Steam Deck and game-streaming sessions.
- [ ] PlayStation and GOG out of preview once checked on live accounts.

## 1.0: polish and reach

- [x] The dashboard cards translated (German, Spanish, French).
- [x] The Games page translated (German, Spanish, French).
- [x] Accessibility checks in the browser tests, full keyboard use, phone layouts checked at 360 px.
- [x] Export (CSV and JSON).
- [x] Import of a GameLedger export.
- [x] Playnite GameActivity history import from per-game JSON files.
- [x] A documentation site with screenshots from a built-in demo mode.
- [x] Brand images: shipped in the integration's `brand/` folder, which Home Assistant 2026.3 and later shows. The brands repository no longer takes custom integrations; its Marketplace sync picks the folder up once GameLedger is in the Marketplace catalog.
- [ ] [Marketplace catalog listing](https://github.com/hacs/default/pull/16129) submitted. Until approved, use the Marketplace button or **Add from link**.
- [x] A Settings page on the Games page: every account and player in one place, every option changeable there (not only in Home Assistant's integration settings), and the Steam play history import where it can be found.
- [x] Profile pictures: upload your own, or use one account's picture for another (Epic Games has none to set).

Not planned: free-game and deal alerts; scraping sites without an API (such as HowLongToBeat).

## Active development

See the [development plan](DEVELOPMENT_PLAN.md) for the detailed work after 0.15.0, verification and requested changes.
