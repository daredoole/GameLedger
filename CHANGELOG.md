# Changelog

All notable changes to GameLedger are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.33.0] - 2026-12-22

### Added

- Reconfigure shows a separate **Keep existing** or **Update** choice for each saved connection before saving changes.
- **Microsoft device code** lets each Xbox player sign in from a phone or computer without a client secret. New Xbox connections use this option by default.

### Fixed

- Xbox uses the detailed achievement count when the list accounts for all available gamerscore points.
- Xbox sync preserves earned achievements and gamerscore when a title refresh returns zero or an incomplete list.
- Reconfiguring an existing Epic sign-in now checks the account ID before saving a replacement.
- Xbox device sign-in now opens the Microsoft verification page issued with the code.

### Changed

- The Xbox setup form asks for an API key only after you select OpenXBL.
- **Xbox** now uses GameLedger’s own Microsoft sign-in. If you used Home Assistant’s Xbox integration, open **Reconfigure** and [set up Microsoft sign-in](README.md#xbox-sign-in) or enter an OpenXBL key to resume syncing. Existing OpenXBL keys keep working. GameLedger checks the saved Xbox account ID before switching sign-in methods to keep different players’ histories separate.
- **Nintendo Switch** tracks play from today’s public usage report. The previous month is no longer imported. Days already recorded stay in your history. The public report requires Home Assistant 2026.10 or later.

## [0.32.0] - 2026-12-15

### Added

- **Annual Wrapped** can fill gaps with monthly playtime from Steam Replay after checking the account, year and time already recorded across all years. Monthly totals leave days, streaks and sessions unchanged. Open **Data accuracy → Review Steam months** to exclude or restore a game’s contribution for one month.

## [0.31.2] - 2026-12-15

### Added

- **Made with GameLedger** opens the project on GitHub from the last slide, the Wrapped sharing dialog, shared cards and the end of monthly and annual PDFs.

## [0.31.1] - 2026-12-15

### Fixed

- Wrapped keeps play time clear of the joystick and gives long genres and game titles room to wrap. Posters, share cards, PDF stories, milestone badges and videos keep the natural shape of the lettering.

## [0.31.0] - 2026-12-15

### Added

- Open Library showcase to browse any collection against full-width artwork, with optional motion, keyboard navigation and a direct link to game details.
- Record the currency of each copy in Your notes. Showcase adds up visible purchases by currency and counts missing prices. Year to date also keeps costs per hour separate by currency.
- Download a monthly or annual Wrapped story as a single scrolling PDF. Every slide appears in order, including the annual poster. The full PDF includes game names and dates even when the short card hides your top game.

## [0.30.0] - 2026-12-15

### Added

- Send a monthly or annual Wrapped card by link, PNG or your device’s share menu. Friends can open the link without signing in. The top game is optional. Supported devices can also share a recorded Wrapped video.

- Order pinned achievements by game and platform in the trophy cabinet. Follow your next objective on Home and check the unlock rates behind difficulty estimates. Missing or zero rates stay unknown.

- Choose **Unfinished** in **What should I play?** to find games that fit your recent sessions and preferred genres. Dismiss and restore suggestions without changing your library or play totals.

- Preview and save a short portrait video from annual or Monthly Wrapped on supported devices. Your top game stays out unless you include it. Recording happens locally and the annual image remains available.

- Annual and Monthly Wrapped now highlight a change in weekend play, a streak with dates, or the day you reached an hours milestone. Pause, skip ahead or choose **Reduce motion** to see the numbers immediately. Years without streaks or sessions skip the empty slide.

- Choose **Explain total** in Insights to check exact measured and estimated time, excluded apps, overlapping play and the undated balance across all years. It follows your date and platform filters.

- Choose **Insights → Explore history** to go from a year to a game on a specific day. See measured and estimated play separately and jump to dates with a last-played record or unlock but no matching measured time.

- In Wrapped, open **Data accuracy → Missing durations** to check each copy’s last activity date by platform. Admins can jump to a matching history import preview. Dates alone add no playtime.

### Tests

- Give TV mode a chance to detect a released controller before simulating a new press in Wrapped and screenshot tests.

## [0.29.0] - 2026-12-14

### Added

- Review every new session in a Steam log or Playnite GameActivity import. Search by game, browse ten sessions at a time or show the newest first. **Import all** shows how many sessions will be saved across all pages.
- **Test controller** on Home shows which buttons the browser detects and how far the left stick moves before TV mode navigates. Check multiple controllers without opening a game or changing your library.

### Tests

- Check that delayed game details never replace a friend’s profile, even on a slow device.

### Changed

- Large Steam and Playnite imports check for overlapping play faster during preview and confirmation. Sessions that meet exactly at a start or end time still count separately.
- Playnite history now shows how many records the device skipped for missing fields or durations outside the supported range. Check the counts before confirming and again after import.
- Steam and Playnite session previews show Home Assistant’s date first, with your device’s time below when the zones differ. GMT offsets distinguish repeated hours when clocks go back.

### Fixed

- In TV mode, Left and Right now move through annual and monthly Wrapped and game screenshots without moving focus to another control. Back closes the gallery first and returns to the same game.
- Closing Settings or changing players while a Steam, Playnite or PC history file is loading now cancels the pending preview before sending it to Home Assistant.
- Primary buttons such as Save and active TV mode choose black or white text to stay readable with the light theme and custom accent colours.

## [0.28.0] - 2026-12-14

### Added

- Review the exact logged duration and the shorter Steam lifetime total when a single game-day exceeds it by less than a minute. The date stays skipped until you choose the shorter time and confirm the updated preview.

### Fixed

- The Jackbox Megapicker no longer causes the offline collector to discard a game running alongside it.
- TV mode waits for buttons and sticks to be released when a controller connects or disconnects. Waking a controller can no longer accidentally open a game or close a dialog.

## [0.27.0] - 2026-12-14

### Added

- Expand **PC play history** below a game's chart to review each measured date and its duration in hours, minutes and seconds. Each platform copy has its own list.
- Open **Data accuracy** in annual Wrapped to see measured time by game and store, PC imports, estimates, excluded apps, overlapping sessions and copies with missing durations. Days with at least 20 hours are flagged for review.

### Changed

- Wrapped now counts measured game time and compares matching dates. Matching titles across stores share a rank. Known launchers, utilities, media and streaming apps no longer count as games.
- Simultaneous timed play counts once. Streaks require five measured minutes per day. Personal records are recalculated quietly on upgrade. Your original sessions, store totals and household limits are preserved.

## [0.26.0] - 2026-12-14

### Added

- In Insights, see how much PC history has been dated and open the covered dates. Search the timeline for imported days without adding imaginary session times.
- Jump to a played month from Monthly story and revisit older years in Wrapped. Historical recaps use the selected year's genres and session hours.

### Changed

- Days played includes short measured days. Small durations show minutes and imported seconds are preserved through aggregation.

### Fixed

- The play calendar follows the selected end date even when exploring older history.
- TV mode now waits for release if a controller button is already held when you turn it on. Holding Confirm or Back can no longer open a game or immediately exit TV mode.

## [0.25.0] - 2026-12-14

### Added

- Fill gaps in Steam and Epic history with a downloadable offline Python collector for Windows, Linux and macOS. Review the player, dates and duration in Games before importing.
- Measured days replace estimates within existing playtime. Imports skip recorded days, unmatched games and durations beyond the available totals. They leave lifetime totals and sessions unchanged.

### Fixed

- Steam and Playnite imports now stop if a sync changes the sessions you reviewed. Choose the files again to see the new preview.

## [0.24.0] - 2026-12-14

### Added

- Check the start and duration of the first ten new Steam or Playnite sessions before importing. The total includes every eligible session in the batch.

### Fixed

- Ignore held controller buttons after a quick app or tab switch, even if the browser paused input checks in the background.
- Keep the time between the last PC poll and a Playnite stop, even for short sessions. A late stop for a different game no longer clears Now Playing.
- In TV mode, Down now enters Library and moves between rows of covers. Keep your column when loading more games, switching to compact covers or resizing the window.
- Show the first newly imported Steam session date even when the file begins with duplicates.
- Open GameLedger directly in Marketplace from the README and website. The setup guide also covers adding the repository by hand and using HACS on older versions.
- Keep the weekly goal test on the same week as its sample sessions when the calendar rolls over.

### Changed

- Release checks can verify a newer installation page separately while still checking the Marketplace download and demo against the published release.
- Move through TV mode with the left stick or D-pad. Hold a direction to keep moving. Confirm and Back respond once per press, and switching tabs pauses controller input.

## [0.23.0] - 2026-12-14

### Added

- Compare the longest streak from each available Steam Replay in Insights. Open a Steam game to see its first play date and best reported annual streak when available. These dates leave your play time and personal records unchanged.
- Check Playnite reporting on Windows PowerShell 5.1, including switching games when a previous game's stop arrives late. Live Playnite support remains in preview.

### Fixed

- Align the weekly sensor test with Home Assistant’s local date so it runs reliably when time zones fall on different days.
- Import GameActivity history when only the filename identifies the game. If two IDs disagree, the import names the file and stops before sending any sessions.
- The room restoration test now waits for the receiver to confirm both input changes and leaves the lights alone if someone changes them while it waits. Household automations are unchanged.

## [0.22.0] - 2026-12-13

### Added

- Shorten a closed session after checking the daily impact. The linked player or an administrator can confirm the change and restore the original end later. JSON backups preserve both times.
- Plan your next achievement from the trophy cabinet, jump to it from Home and hide spoilers. Explore progress by month and filter the rare achievement gallery to the top 1%.
- Try simulated lighting, audio and screen presets in Game room. Follow live play on a wall display or review recent sessions and estimate their energy use and cost. The preview never controls real devices.
- Added a test-only room restoration prototype for overlapping players, lighting and receiver inputs. Existing room automations keep their configured behavior.

### Fixed

- Re-import the session energy blueprint to ignore invalid readings and observed meter resets during play, handle direct game switches and track RetroAchievements.

## [0.21.0] - 2026-12-13

### Added

- Open session details from a game, the timeline or a chart breakdown. See dated unlocks, add a private note and screenshot, and spot overlaps or unusually long sessions. Flags leave the original time intact.
- Preview how shortening a closed session would affect each day. The preview explains when a daily record keeps the total unchanged. No history is edited.
- Compare play time, active days, games and session counts across two date ranges, platforms or games in Insights. Review imported and estimated time separately.

## [0.20.0] - 2026-12-13

### Added

- Customize a private **Personal showcase** on Home. Feature a game, an earned achievement and a personal record, or leave any of the three empty.
- Open **Monthly Wrapped** from Monthly story for a slideshow of tracked and imported time, your top games and busiest day. Return to the same month to manage goals.

## [0.19.0] - 2026-12-13

### Added

- Filter **What should I play?** by morning, afternoon, evening or night. See session counts and typical lengths from the last 90 days.
- Leave a **Next time** reminder for each platform copy and see it on Recently played. Game details show the last session and latest journal entry. Home also brings back a game you played a year ago when dated records are available.
- Select a play-time bar, drag across several bars at 1× or pick a calendar day to see games, imported time, estimates and recorded sessions. Open a game or apply the selected dates to Insights.
- Play time and achievements highlight matching dates on hover. Open unlocks for the displayed period and adjust chart height in Look and feel.

## [0.18.0] - 2026-12-13

### Added

- Insights now shows how play time built up across the selected dates, with a dashed line for the preceding period when available. Zoom in or compare matching days with a tap, hover or the arrow keys. Selecting one day shows two bars for that day and the day before.

### Fixed

- A stale tab can no longer silently replace newer journals, goals or library settings when you edit a filter. If two copies disagree, review and download them before choosing which one to keep.

## [0.17.0] - 2026-12-12

### Added

- Check off personal goals in Monthly story and see how many you have completed each month. Uncheck a goal to reopen it.

### Changed

- The PlayStation diagnostics privacy test now distinguishes sync timestamps from account IDs.
- Maintainers can check the published HACS ZIP and live demo against the same release tag.

### Fixed

- Closing a game no longer hides a weekly chart tooltip when keyboard focus has already moved to the chart.
- Monthly story keeps its navigation in place and starts goals in the month you are viewing. Press Enter to add a goal.

## [0.16.0] - 2026-12-12

### Added

- Keep a private gaming journal and reviews, choose custom covers and group or separate editions. Explore related games, friend rankings, Steam trailers and add-ons when available.
- Review your month, plan goals, compare matched years and see household play. Select the sync indicator to check source health.
- Try a monthly achievement challenge, optional levels and TV mode with keyboard or gamepad controls.
- Personalize Home, open a day from the weekly chart, revisit games, swipe between covers and pinch to zoom a chart.
- Save searches, choose a random game and move games between statuses on a backlog board. Collections and preferences sync through Home Assistant with a local copy and a settings backup.
- Filter room scenes by game title and measure a session with the optional energy blueprint and a dedicated kWh meter.
- Search all dated unlocks in Achievements, save a share card or open a game. The Insights timeline now searches sessions and unlocks beyond the latest 60 and shows session sources.

## [0.15.0] - 2026-12-12

### Added

- Switch between Home, Library, Insights, Achievements and Friends from a shared navigation bar. Settings can bring back the single-page layout.
- See session lengths and launcher shortcuts in Recently played. Time limits now hide games without recorded sessions unless you include them.
- Organize games with collections, favorites, pins and bulk status changes. Library filters and personal collections stay in this browser.
- Compare periods, review the gaming timeline and zoom into dated charts in Insights. See rare unlocks, pin achievements and find nearly completed games in the trophy cabinet.
- Review the destination and matches before importing session history. Backup restores preview game matches and check duplicate records during restore.
- Pick a game by time, mood and genre. Suggestions explain why a game fits and use recorded session lengths.
- Connect Playnite with the optional Windows script extension (preview). Admins can import past PC sessions from GameActivity JSON files in Games settings.

### Fixed

- Publish the documentation and demo from the released commit through the main branch so the Pages environment accepts the deployment.

## [0.14.0] - 2026-12-11

### Changed

- Wrapped tells your year in games through illustrated slides. Watch at your own pace, compare your top games and platforms, explore monthly totals and save a new share poster.

## [0.13.0] - 2026-12-11

### Added

- Zoom, pan and expand play time, achievements, the calendar, hourly activity and individual game histories. Chart controls work with a keyboard and on touchscreens.

- Game details link to the stores for each tracked copy. When a product page is unavailable, a labeled search opens the matching store with the game title filled in.

- A [documentation site](https://daredoole.github.io/GameLedger/) with a demo: the Games page running in your browser on made-up play history, in English, German, Spanish or French. It is rebuilt from each release, so the demo matches what HACS installs.

### Changed

- Browse game pages in your filtered Library order. Grid and list views show platform, play time and progress on desktop and mobile. Game pages bring play history and notes together and add shortcuts to notes and achievements.

- The Games page puts the current game and play trends up front. Jump straight to Activity, Library or Friends and open the featured game from the keyboard.

- The icon and logo are trimmed to the artwork, as Home Assistant's brand rules ask, so they show larger and sharper in Settings and the Marketplace.

## [0.12.0] - 2026-12-11

### Added

- The **Games** page in German, Spanish and French, following the language in your profile, with dates, weekdays and numbers to match.

## [0.11.0] - 2026-12-11

### Added

- The dashboard cards in German, Spanish and French, following the language in your profile, with dates and numbers to match.
- Restore from an export in **Settings** (admins): a GameLedger JSON export goes back in, in parts small enough for Home Assistant, without changing anything already recorded.
- Export from **Settings**: your games, play per day, sessions, achievements and notes as JSON, or each table as a CSV that spreadsheets open in your local time. Cells that a spreadsheet would run as a formula are kept as text.

## [0.10.0] - 2026-12-11

### Added

- Accessibility checks in the browser tests: every view, dialog and dashboard card is scanned with axe for WCAG 2.2 AA in dark and light themes and at 360 px, and keyboard use (open, close, focus returning, visible focus rings) is tested.
- Admins can change every option from **Settings** on the Games page (sidebar, idle time, friends, reports, person, workday sensor, chore list, handhelds and streaming), checked the same way as Home Assistant's options form; GameLedger restarts with them and the page reloads.
- A **Settings** button on the Games page: every account with its picture, name and sync state in one place, the Steam play history import (moved here from Look and feel, where it was hard to find), and a link to change accounts and sign-ins.
- Profile pictures: give any account another account's picture (Epic Games has none of its own) or upload one; uploads are shrunk to 256 px in the browser and only real PNG, JPEG or WebP images are kept.

### Changed

- Look and feel has a palette button; the gear now opens Settings.

### Fixed

- The Games page fits a 320 px phone: the header buttons and the filters wrap instead of pushing the page sideways, and the play time table scrolls on its own.
- The rating stars are bigger targets for touch.
- Muted text is easier to read: it now meets WCAG AA contrast in dark and light themes.
- Screen readers: the Settings dialog is announced as Settings (not Look and feel), the empty chart tooltip is hidden from them, and each day's bar in the play time card is announced with its total.
- Look and feel no longer runs off the right edge on narrow phones.

## [0.9.0] - 2026-12-11

### Added

- Playnite reports to Home Assistant: turn on **Playnite reports here** in the PC games step and send the address it shows Playnite's games and sessions as JSON (format in the README's Playnite section, which also says what to do when the address is only a path; a Playnite add-on that does this for you is planned). Games from every Playnite library (EA, Ubisoft, Battle.net, Amazon, itch.io, emulators) join the PC games account, with live sessions and Playnite's play time. The address is a local-only webhook with a secret id.
- Where you play: each session records its device when known. Xbox reports the console, PC, phone or browser; PlayStation PS5 or PS4; Steam Big Picture (and so a Steam Deck), VR or Remote Play Together. A new **Handhelds and streaming** option names sessions after an entity that is on, such as a Steam Deck or a Moonlight, Steam Link or GeForce NOW client. Shown in a game's sessions, the session calendar, the `played_on` attribute and event data, and as hours per device on the Games page.
- RetroAchievements: games played on emulators with achievements, points and rarity, a Points sensor, and live sessions and play time from rich presence. Set up with your username and Web API key.

## [0.8.0] - 2026-12-10

### Changed

- The README covers every action, event, entity and option, with new screenshots of records and goals, year on year, Wrapped and screen time. A test keeps it that way.
- Adding bonus time and answering requests need an administrator or an automation.
- Steam Replay months are placed on about as many days as the month had sessions (unlock days first, the rest spaced evenly), not spread thinly across the whole month.

### Added

- Household report: with two or more players, every Monday's `game_ledger_household_report` sums up everyone's week, and the weekly report blueprint can send it (*Household report*). The `game_ledger.household_report` action returns any week.
- Consoles to pause: the screen-time blueprint can pause the game, or put the console in standby, through the console's own integration when time is up, instead of cutting power.
- Chores: tick items off a Home Assistant to-do list to earn bonus time for today (*Chore list* and *Minutes per chore* in the options). Each item counts once.
- Asking for more time: an *Ask for more time* button on the Games page and the `game_ledger.request_more_time` action fire `game_ledger_time_requested`; the new **GameLedger more time** blueprint sends it to a parent's phone with Approve and Decline buttons, which call `game_ledger.answer_time_request`. Approved time becomes bonus time.
- Weekend and holiday limits, and bonus time: a *Weekend and holiday play limit* (following the daily limit until set), an optional workday sensor so holidays count as days off, an *Add 15 minutes of play* button and the `game_ledger.add_bonus_time` action. Time left, over limit and the Games page use today's limit.
- Wrapped: a year in review (this year so far, or last year) to scroll through from the Year on year section, with top games, months, streak and longest session, genres and time of day, achievements and the rarest unlock, and a 1080×1350 card to save or share as an image. Estimates count, and the first slide says how much of the year they make up. Also as the `game_ledger/wrapped` websocket command.
- Year on year on the Games page: the share of play per genre and per time of day (morning, afternoon, evening, night) this year so far against last year, following the platform filter. A background job looks up store details for the most played games a few each hour, so genres are known for more of the library; a game without a store page is tried again a week later.
- Goals: hours of play per week and games finished per year, set on the GameLedger device. Progress shows on the Games page and as two sensors, and meeting a goal fires `game_ledger_goal_reached` once per period, with a device trigger and a Logbook line.
- Monthly report: on the first of each month, the month before in numbers (play time and change, platforms, top games, busiest day, longest session, achievements and games first played), as the `game_ledger_monthly_report` event, a device trigger, a Logbook line and the `game_ledger.monthly_report` action.
- Records and milestones on the Games page: with every platform shown, a card under the totals lists the longest session, most play in a day, longest streak and most unlocks in a day, and the milestones reached.
- Personal records and milestones: `game_ledger_record_broken` (longest session, most play in a day, longest streak, most achievements in a day) and `game_ledger_milestone_reached` (lifetime hours, hours in one game, achievements, games completed), as events, device triggers on the GameLedger device, Logbook lines and a **Records and milestones** event entity.
- Where play came from: days and sessions record whether they were tracked or imported (Steam's log, Nintendo's history). The daily chart's tooltip shows imported time, and a game's recent sessions say which came from Steam's log.
- Nintendo Switch history from before setup: the last month of daily play per game that Home Assistant's Nintendo integration already holds is added once, on days before tracking began. Lifetime totals grow by it and live counting goes on unchanged.
- Import real Steam play from before installation: an admin chooses the Steam client's `gameprocess_log.txt` under Look and feel → Play history. Its sessions are added as tracked play (only games in the library, never over tracked time, safe to import twice), estimates are placed again around them, and long-term statistics are rewritten.

## [0.6.0] - 2026-12-10

### Added

- A **Play sessions** calendar: every tracked session is an event with the game, platform and length, so play time shows in Home Assistant's calendar and calendar cards; it is on while a game is being played.
- A **Backlog** to-do list: games with the Backlog status to play, and Beaten or 100% games as done. Add a game by name (from your library), check it off to mark it beaten, uncheck to put it back, and edit its description to change your notes; changes in the Games page show up straight away.
- A **Now playing cover** image: the cover of the game being played, for picture cards and notifications. Home Assistant fetches it once per game, only from public `https` addresses.
- **Play session** and **Achievement** event entities: each session start or end and each unlock also updates an event entity with the same data as the bus event, so it shows in the logbook and history and works as an entity trigger.
- **Long-term statistics** of play time per platform (*GameLedger Steam play time* and so on), hour by hour back to the first tracked session, for the Statistics graph card. Updated hourly; the last week is rewritten each time, so sessions that close late are counted right.
- **Play streak**, **Achievements this week** and **Most played this week** sensors. The streak counts days with at least 5 tracked minutes, as the Games page does, over up to the last 4096 days.
- Three blueprints: **GameLedger rare achievement** (rare unlocks to your phone), **GameLedger game started scene** (a scene when a game starts and another when it ends) and **GameLedger backlog nudge** (a random backlog game at a set time).
- Session and achievement events carry the player's `entry_id`, so automations can tell household players apart.

## [0.5.0] - 2026-12-10

### Added

- A Light theme for the Games page, with its own chart colours (checked for colour-blind separation and 3:1 contrast), and an Auto theme that follows Home Assistant's light or dark mode as it changes.
- Layout in Look and feel: hide any section of the Games page, move sections up or down (with keyboard-friendly arrows), and a Compact density.
- Every game's details have their own address on the Games page (`/game-ledger/game/<platform>/<id>`): the back button closes them, forward reopens them, and a bookmarked or shared address opens the game.
- **Play** and **Store** buttons at the top of a game's details: Play opens Steam (or GOG Galaxy) on the device you're using and starts or installs the game; Store opens its store page on Steam, Xbox, Epic or PlayStation.
- Achievements by rarity in a game's details: the rarest one you have, the next three to chase (the locked ones most players have), filters for unlocked, locked and rare (10% or less), and a rarest-first sort.
- Your notes on every game: a status (Playing, Backlog, Beaten, 100%, Dropped, Wishlist), a 1–5 star rating, the price you paid (with cost per hour played, in Home Assistant's currency) and free-text notes, saved as you change them. A player linked to a person can be annotated only by that person or an admin.
- A game you own on several platforms shows the split in its details: time on each platform as one bar, with each platform's hours, share and achievements, and a button per platform that switches to it (keyboard friendly).
- Library filters: show played, all, never played, under an hour, nearly 100% or 100% games (replacing the Unplayed checkbox); filter by your status, or by genre (from the store details GameLedger has fetched); and a Clear filters button when nothing matches.
- A list view for the library beside the grid (remembered on this device): cover, name, platforms, hours, completion, last played and status in one row.
- Long libraries scroll smoothly: games load as you reach the end (Show more stays for keyboards), loading adds only the new games, and off-screen games skip rendering.
- Search everywhere: **Ctrl+K** (**Cmd+K**, or **/**) or the Search button opens one box that finds games, friends and achievements (every achievement GameLedger has, not just recent ones) as you type; arrows move, Enter opens.
- Sessions and streaks in a game's details: how many sessions were tracked, the average and the longest (with its date), and the longest and current runs of days played.

## [0.4.1] - 2026-12-10

### Added

- Backgrounds from Steam and Wallhaven in Look and feel: the background equipped on your Steam profile (animated ones play as muted video, still with reduced motion), Points Shop backgrounds of your 30 most played Steam games, and a safe-for-work wallpaper search on wallhaven.cc that starts with the game you are playing. Home Assistant fetches and caches the lists; only images on Steam's and Wallhaven's own hosts are offered.
- Look and feel: a gear button on the Games page opens themes (Midnight, OLED black, Slate, Synthwave, Forest, Ember), an accent colour, a background (now playing art, any game's artwork, an image link or plain, with blur and strength), card opacity and custom CSS. Changes preview live and are saved for each Home Assistant user, on every device; `?safe` opens the page without custom CSS.

## [0.4.0] - 2026-12-10

### Added

- German, Spanish and French translations of setup, options, repairs, entities and services.
- Quality: strict typing (mypy `--strict`, now in CI), a `quality_scale.yaml` with every Bronze to Platinum rule done or exempt, devices of removed accounts cleaned up (and deletable by hand), one log line when a sync becomes unavailable and one when it is back, and README sections for known limitations, ideas and removal.
- PC games: pick one entity per game that is on while it runs (System Monitor, HASS.Agent or IoTLink process sensors, or any binary sensor, switch or helper) and GameLedger times its sessions every minute, whichever launcher started it. PC games appear in the Games page, cards and Assist ("on PC") in a neutral colour, since a seventh hue could not stay distinct from the other six.
- Xbox without OpenXBL: if Home Assistant's own Xbox integration is set up, pick its account and GameLedger uses that Microsoft sign-in to talk to Xbox Live directly. No API key and no hourly limit, so friends' libraries refresh about three times faster. OpenXBL keys keep working, and **Reconfigure** switches between the two.
- GOG (preview): sign in once with the code GOG shows after signing in, and every game on your GOG profile brings its lifetime play time, last session and unlocked achievement count. Daily history builds up from there. A repair notice explains a profile whose game stats are hidden.
- Nintendo Switch: play per game read from Home Assistant's own Nintendo Switch parental controls integration (no extra sign-in). Today's count per game becomes daily history and lifetime totals, the game whose count grows is shown as now playing, and the Games page, cards and Assist ("how long did I play on Switch") include it. Repair notices explain a missing integration or a player who is no longer on the Switch.
- The sixth tile on the Games page shows the most played game for Epic Games, Nintendo Switch, GOG and PC games, which have no score of their own, instead of Gamerscore.
- Weekly report: every Monday at 9:00, last week's play time and how it compares, platforms, top games, the busiest day, the longest session and achievements, with a ready-made notification. It arrives as the `game_ledger_weekly_report` event, a device trigger and a Logbook line, and the **GameLedger weekly report** blueprint sends it to a phone. The `game_ledger.weekly_report` action returns any week on demand. It can be turned off in the options.
- Dashboard cards: now playing, play time per day (7, 14 or 30 days, by platform) and a gamer card. They load on every dashboard automatically, appear in the card picker with a visual editor, follow the theme and support household players.

## [0.3.0] - 2026-12-10

### Added

- PlayStation (PS4 and PS5, preview: built against the community-documented PlayStation app API and tested with simulated responses; not yet verified on a live account): live presence and sessions, lifetime play time per game, trophies with their tier (bronze, silver, gold, platinum) and trophy points, trophy level, store details, and friends with play-time and trophy comparisons.
- `sensor.playstation_trophy_level`, plus PlayStation now-playing, playing, play time and trophy sensors.
- A PlayStation filter on the Games page. Trophies show their tier instead of points.
- A repair notice when PlayStation game history is private.
- Households: add a player per person (name, optional linked person). Each player has their own accounts, database, devices, limit and curfew. The Games page has a player switcher that opens on the signed-in person's stats, and Assist answers per player.
- Assist: *how long have I played today / this week / on Xbox* and *what am I playing / what is Nova playing*. AI-model assistants get these automatically. The built-in agent uses `custom_sentences/en/game_ledger.yaml` from the repository.
- Screen time: a daily play limit and a curfew window on the GameLedger device, `sensor.gameledger_play_time_left_today`, `binary_sensor.gameledger_over_daily_limit` and `binary_sensor.gameledger_curfew_active`. The Games page shows today's play against the limit. A **GameLedger screen time** blueprint warns, waits a grace period, then runs your actions.
- Events: `game_ledger_session_started`, `game_ledger_session_ended` and `game_ledger_achievement_unlocked`, with device triggers on each platform's device and one readable Logbook line per event. Unlocks are only reported for achievements already seen locked, so a first sync never floods automations.

### Security

- The NPSSO value is checked for shape, used once to sign in and never stored; only the rotating sign-in token is kept, and diagnostics redact it.
- PlayStation ids are validated before they are used in a request, and image and store links must be `https://`.
- PlayStation requests stay under Sony's rate limit (240 of 300 per 15 minutes).

### Changed

- The database gains a trophy `tier` column (schema version 2), added automatically on upgrade.

## [0.2.0] - 2026-12-09

### Added

- Game details: release date, developer, publisher, genres, Metacritic score, store and official links, a screenshot viewer and background art. Steam games also show their latest patch notes and news. Xbox and Epic games show store info.
- Friends (Steam and Xbox): who is online and what they are playing, games in common, play time or achievements side by side, Gamerscore, and the games they play that you don't own.
- On every game: which friends play it, and an achievement-by-achievement comparison with any of them (both, only you, only them).
- A **Track friends** option, on by default. Turning it off deletes stored friend data.
- A repair notice when the Steam friends list is private.
- A **Sponsor** button on the Games page.
- A new logo and icon.

### Security

- Game and friend ids are validated before any lookup, and only ids already in your library reach Steam, Xbox or Epic.
- Text from the store and news APIs is stripped of markup, and only https links are shown.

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
