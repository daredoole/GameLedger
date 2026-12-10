# Roadmap

GameLedger's aim: the one place for every hour you play, across every platform, that your home can act on. Apps such as Exophase, TrueAchievements, PSNProfiles, Backloggd and Playnite each cover one part; none joins play time from every platform with home automation and family screen time.

Every release keeps 100% test coverage (Python and browser), the security checks, every CI check green, and one feature per pull request.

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

- [ ] Calendar entity of play sessions.
- [ ] To-do entity for the backlog.
- [ ] Image entity with the now-playing cover.
- [ ] Event entities for sessions and achievements.
- [ ] Long-term statistics of play time per platform.
- [ ] Streak, achievements-this-week and most-played-this-week sensors.
- [ ] Blueprints: rare achievement alert, game started scene, backlog nudge.

## 0.7: insights and a year in review

- [ ] Wrapped: a yearly recap to scroll through, shareable as an image.
- [ ] Monthly recap alongside the weekly report.
- [ ] Personal records and milestones, as events too.
- [ ] Goals with progress (games finished, hours per week).
- [ ] Genre and time-of-day mix, compared year on year.

## 0.8: family

- [ ] Weekday, weekend and holiday limits; a bonus-time button.
- [ ] Ask for more time from a phone; a parent approves from the notification.
- [ ] Earn time by finishing chores in a Home Assistant to-do list.
- [ ] Pause through the console's own integration instead of cutting power.
- [ ] A weekly summary across all children.

## 0.9: more sources

- [ ] A Playnite add-on that reports to Home Assistant, covering EA, Ubisoft, Battle.net, Amazon, itch.io and emulators at once.
- [ ] RetroAchievements.
- [ ] Steam Deck and game-streaming sessions.
- [ ] PlayStation and GOG out of preview once checked on live accounts.

## 1.0: polish and reach

- [ ] The Games page and cards translated (German, Spanish, French first).
- [ ] Accessibility checks in the browser tests, full keyboard use, phone layouts checked at 360 px.
- [ ] Export (CSV and JSON), import of older history, database migrations.
- [ ] A documentation site with screenshots from a built-in demo mode.
- [ ] Home Assistant brands entry; HACS default listing (submitted).

Not planned: free-game and deal alerts; scraping sites without an API (such as HowLongToBeat).
