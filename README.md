<h1 align="center">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="docs/images/brand/wordmark-light.png">
<img src="docs/images/brand/wordmark.png" width="360" alt="GameLedger">
</picture>
</h1>

<p align="center">
Your Steam, Xbox, PlayStation, Epic Games, Nintendo Switch, GOG, RetroAchievements and PC play history in Home Assistant:<br>
hours per day and week, what you're playing now, achievements, friends and lifetime totals, on one page.
</p>

<p align="center">
<a href="https://my.home-assistant.io/redirect/marketplace_repository/?owner=daredoole&amp;repository=GameLedger&amp;category=integration"><img src="https://my.home-assistant.io/badges/marketplace_repository.svg" alt="Open GameLedger in the Home Assistant Marketplace"></a>
</p>

<p align="center">
<a href="https://github.com/daredoole/GameLedger/actions/workflows/ci.yml"><img src="https://github.com/daredoole/GameLedger/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
<a href="https://github.com/daredoole/GameLedger/actions/workflows/validate.yml"><img src="https://github.com/daredoole/GameLedger/actions/workflows/validate.yml/badge.svg" alt="Validate"></a>
<a href="https://github.com/daredoole/GameLedger/actions/workflows/security.yml"><img src="https://github.com/daredoole/GameLedger/actions/workflows/security.yml/badge.svg" alt="Security"></a>
<a href="https://scorecard.dev/viewer/?uri=github.com/daredoole/GameLedger"><img src="https://api.scorecard.dev/projects/github.com/daredoole/GameLedger/badge" alt="OpenSSF Scorecard"></a>
<a href="https://www.bestpractices.dev/projects/17955"><img src="https://www.bestpractices.dev/projects/17955/badge" alt="OpenSSF Best Practices"></a>
<img src="https://img.shields.io/badge/coverage-100%25%20Python%20%2B%20panel-brightgreen" alt="100% test coverage of the integration and the panel">
<a href="https://github.com/sponsors/daredoole"><img src="https://img.shields.io/badge/sponsor-%E2%9D%A4-db61a2" alt="Sponsor"></a>
</p>

![Gaming Home with recent games, unlocks and personalized picks](docs/images/overview.webp)

<p align="center"><sub>Screenshots use fictional games or anonymized library data.</sub><br>
<b><a href="https://daredoole.github.io/GameLedger/demo/">Try the Games page in your browser</a></b>, on made-up play history.</p>

## What you get

- **Five views in Games.** Switch between Home, Library, Insights, Achievements and Friends. Choose a platform in the header to filter them together. In Settings, turn on **Show all sections on one page** for the original scrolling layout.
- **Personal showcase.** At the bottom of Home, choose a platform copy, an earned achievement from recent, rare or pinned unlocks, and a personal record. Preview your choices, then save. Choose **None** to remove any item. Your selection belongs to your account and the selected player. **Customize Home** moves or hides it.
- **Game room preview.** On Home, open **Game room** beside **View game**. Try artwork lighting, sound and screen presets, then switch to **Wall display**. Choose a recent session to see unlocks and estimate energy and cost. This [simulation](docs/ROOMS.md) leaves your devices alone.
- **Your week.** See the last seven days of tracked play, compare them with the previous seven and select a bar to explore that day. **Customize Home** rearranges or hides sections. **TV mode** enlarges controls and enables arrow keys and standard gamepads. Move with the D-pad or left stick. Hold a direction to keep moving. In Library, press Down to enter the grid, then use Up and Down to move a row at a time. In Wrapped and the screenshot viewer, use Left and Right to change slides or pictures. Up and Down move between controls. Press A to choose and B or Escape to go back. After switching tabs or connecting or disconnecting a controller, release the buttons and center the sticks before resuming.
- **Recently played.** Save a **Next time** reminder on the game page for the copy you last played. Clear the field and save to remove it. Your latest journal entry stays inside game details. Use the play button for supported Steam and GOG copies. **A year ago today** opens a game with recorded play on that date.
- **What should I play?** Pick a time budget, mood or genre. With at least three sessions in the last 90 days, select Morning, Afternoon, Evening or Night to see games you started then. The time budget uses the median of matching sessions. Select the same period again to use the full loaded history. Games without session history are opt-in. Suggestions run locally in the Games page.
- **Unfinished** in the mood menu shows games with recorded play, unlocks or a Playing status. It leaves out beaten, completed, dropped and wishlist titles. Picks use the last 90 days of measured sessions, your chosen genre and the genres of other games you played recently. The duration describes a typical session. Use the × to dismiss a suggestion across matching editions. Bring it back or restore all picks below the list. This preference follows your player profile and leaves your library and play totals unchanged.
- **Library.** Switch between grid and list views, search, filter and sort. Use **Select games** to create collections, favorite titles, pin games to the top or change statuses in bulk. A status change applies to each selected platform copy and keeps existing ratings, notes and prices.
- **Library showcase.** Select a collection and open **Library showcase**. Browse the covers with taps or arrow keys, then choose **View game** to open the selected copy. **Animate artwork** adds a slow pan when your device allows motion. Filters and sorting still apply.
- **Recorded prices.** Enter the price and currency for each copy under **Your notes**. Zero counts as free. Leave unknown prices blank. Showcase totals the visible copies in each currency separately and lists how many have no price. Older prices use Home Assistant’s currency until you select one. Totals reflect your purchases. GameLedger does no currency conversion or price lookup.
- **Library tools.** Save the current search as a dynamic collection, choose compact covers, pick a random matching game or back up your preferences. The **Backlog board** lets you drag an individual platform copy or choose a status from its menu. Unsorted titles start in the Backlog column until you assign a status.
- **Insights.** Choose a month, year or custom date range. Follow the running total against the previous period. Hover, tap or use the arrow keys to compare matching days. Select one day for a comparison with the day before. Select a play-time bar or calendar day, then open **Games and sessions**. Drag across bars at 1× to combine dates. Zoom in to pan, or adjust **Chart height** in Look and feel. Choose **View unlocks** for the displayed period. The calendar and year-on-year panels keep their own time frames.
- **Compare play time.** In Insights, select two periods, games or platforms. Each side has its own filters. Compare daily totals, active days, games and sessions. Switch estimates off to see only recorded and imported time. Sessions count once per period they overlap. Undated lifetime hours stay out of both totals.
- **Session details.** Open a recent session from a game, a chart breakdown or the timeline. See its times, source, device and dated unlocks. Add a private note and one screenshot. These sync with your library preferences and are included in a settings download. Clear both and save to remove them.
- **Preview a shorter session.** Open a completed session longer than one minute and move the slider to shorten it by whole minutes. The preview uses Home Assistant’s local days. A platform may already have reported more time than the shorter session, so the day can stay unchanged. The slider only previews. To save, choose **Apply correction** and **Confirm change**. The linked player or an administrator can make corrections. For an unlinked player, only an administrator can save. **Undo correction** restores the original end even after a restart. Undo before changing the duration again. JSON backups carry both end times. CSV reports the adjusted time. Platform lifetime totals stay unchanged.
- **Session flags.** Overlapping records show how much time they share. A possible idle flag appears after at least five prior sessions on the same copy when play lasts at least three hours and three times the median. These hints use the loaded history and leave recorded time unchanged.
- **Monthly story** combines recorded play, personal goals and known release dates from cached listings. Choose **Monthly Wrapped** for a slideshow of tracked and imported time, favorite games, busiest day, unlocks and goals. For the current month it compares the same dates in the previous month when available. Check off goals to track monthly progress or uncheck one to reopen it. **Year to date** compares tracked time through the same calendar date in both years. It divides game time equally among known genres. Price per hour uses lifetime play for games with prices. Backlog age starts at first sync. **Household** shows each player’s current game or lifetime play time.
- **Achievements.** Browse rare unlocks, find games close to 100% and compare shared games with friends. Open a game and pin an achievement from its list to see it in the trophy cabinet. Choose a monthly challenge, enable optional levels or use **Unlock history** to download an SVG card.
- **Achievement paths.** Pin objectives from a game, then use the arrows in the trophy cabinet to order the remaining steps for that game and platform. The progress bar counts your pins. Unlocking the next objective advances the path. Home follows your first unfinished pin across the selected platforms.
- **Estimated difficulty.** GameLedger uses the platform’s reported unlock rate. The four bands run from lower (50% or more) to moderate (above 10% and below 50%), high (above 1% through 10%) and very high (up to 1%). Missing, zero and invalid rates show as unknown. Optional content and time commitments can make an achievement rare. The estimate cannot tell you the skill, hours or prerequisites needed.
- **Achievement hunting.** Choose **Hunting plan** on a locked pin to add a note and make it your next objective on Home. Select it to jump to that achievement on the right platform. Hide locked names, descriptions and icons to avoid spoilers. The completion ring counts every unlock, while the chart lets you scrub through months with dated unlocks. Browse rare achievements earned by up to 10% of players and filter to 1% or less.
- **Game details.** See sessions, streaks and achievements. Save your status, rating, notes and price paid. Open a tracked copy in its store or search the store by title if a product link is unavailable. **Play** starts Steam or GOG Galaxy on your device. Bookmark a game to come back to it.
- **Journal and editions.** Write dated entries, keep a personal review or upload cover art. Give two copies the same group name to display them together. Use a unique name to split editions or clear the field to restore automatic matching. These changes preserve the original game IDs and history. Steam listings can include trailer and add-on links when available.
- **Dashboard cards.** Now playing, play time per day and a gamer card, ready in the card picker with a visual editor. They follow your theme, light or dark.
- **Entities for automations and dashboards.** Now playing (with cover art), playing on/off, play time today and this week, lifetime play time, achievements and Gamerscore.
- **History from before you installed it.** Lifetime totals are placed on the days you were probably playing, using achievement unlock dates, last-played dates, Steam's two-week total and Steam Replay. These estimates are hatched in the charts, and you can hide them.
- **Everything about a game.** Release date, developer and publisher, genres, Metacritic score, store and official links, a screenshot viewer, and the latest patch notes and news (Steam), with store info for Xbox and Epic games too.
- **Your friends.** Who is online and what they're playing, games you have in common, play time (Steam, PlayStation) or achievements and Gamerscore (Xbox) side by side, and the games they play that you don't own. On any game, see which friends play it and compare achievements or trophies one by one.
- **The whole household.** Add a player for each person, each with their own accounts, history, devices, daily limit and curfew. The Games page switches between them and opens on your own stats.
- **Records, milestones and goals.** Your longest session, best day and longest streak, milestones such as 500 hours played, and weekly and yearly goals with progress, on the Games page and as events.
- **Year on year.** Genres and time of day this year against last.
- **Wrapped.** Watch your year in games unfold as an illustrated slideshow. See how close your top two games were, which platform got the most time, your busiest month, your longest streak and session, and your rarest unlock. Your play style comes with the numbers behind it.
- **Weekly and monthly reports.** Every Monday morning: last week's play time and how it compares, the most played game, the busiest day and achievements, sent to your phone by a blueprint; on the first of the month, the same for last month. With several players, one household summary too.
- **Voice.** Ask Assist how long you've played today or what a friend is playing.
- **Screen time.** A daily limit, a separate one for weekends and holidays, and a curfew, with time-left and over-limit sensors and a blueprint that warns, then pauses the console through its own integration. Bonus time at the press of a button, earned by ticking off chores, or asked for from the Games page and approved from a parent's phone.
- **Nintendo Switch.** Play per game from Home Assistant's own Nintendo Switch parental controls integration: daily history, lifetime totals and what is being played now. No extra sign-in.
- **Any PC game.** Point GameLedger at a process sensor per game (System Monitor, HASS.Agent, IoTLink or any on/off entity) and it times every session, whatever the launcher. Or let [Playnite](#playnite) report every game it knows: EA, Ubisoft, Battle.net, Amazon, itch.io and emulators at once.
- **Retro games.** RetroAchievements: your emulator games with achievements, points and rarity, and live sessions from rich presence.
- **GOG** (preview). Your GOG library with lifetime play time, last session and unlocked achievements per game, from your GOG profile.
- **PlayStation trophies** (preview). Bronze, silver, gold and platinum on every trophy, trophy points per game, and your trophy level.
- **No idle time.** If a game is left open (or crashes and its launcher hangs) while Steam shows you as Away, that time is not counted.

![Weekend picks in Library showcase with seven covers and a purchase total](docs/images/library-showcase.webp)

![Library grid with covers, play time, platforms and achievement progress](docs/images/library.webp)

<details>
<summary>Backlog board and monthly story on a phone</summary>
<p>
<img src="docs/images/backlog.webp" width="30%" alt="Individual copies in the Backlog column with status menus">
<img src="docs/images/monthly-wrapped.webp" width="30%" alt="Monthly Wrapped highlights the busiest day on a play calendar">
<img src="docs/images/month.webp" width="30%" alt="Monthly play, busiest day and progress on two personal goals">
</p>
</details>

<details>
<summary>Game room preview and wall display</summary>

![Simulated lighting, sound and screen controls with an editable energy estimate](docs/images/game-room.webp)

![Wall display showing the current game, platform and elapsed time](docs/images/wall-display.webp)
</details>

![Ordered achievement path with upcoming steps, difficulty and progress](docs/images/achievement-path.webp)

![Pinned objectives, hunting plan and rare achievements](docs/images/hunting.webp)

![Completion ring and dated unlocks by month](docs/images/completion.webp)

![Personal showcase with a featured game, achievement and longest streak](docs/images/showcase.webp)

![Evening recommendations with their session counts and typical durations](docs/images/picks.webp)

![Unfinished picks showing recent session counts and a way to dismiss each game](docs/images/unfinished.webp)

![Insights showing cumulative play time for the selected dates and the preceding period](docs/images/period.webp)

<img src="docs/images/session.webp" width="43%" alt="A session with start and end times, a private note and an optional screenshot">
<img src="docs/images/comparison.webp" width="54%" alt="Comparing Steam this month with all platforms in the preceding period">

<img src="docs/images/session-correction.webp" width="430" alt="Reviewing the shorter session and daily totals before confirming a correction">

<img src="docs/images/session-preview.webp" width="43%" alt="A shorter session preview showing the daily minimum reported by the platform">
<img src="docs/images/explorer.webp" width="54%" alt="Four games and two recorded sessions for one day, with the option to apply the dates">

![Personal records, yearly Steam Replay streaks and progress towards weekly and yearly goals](docs/images/insights.webp)

**Steam Replay** compares the longest streak for each available year in Insights. Choose Steam or all platforms. Each bar covers a full Replay year regardless of the chart date range. Open a Steam game to see its first play date in your Home Assistant time zone and the longest streak reported for that game across individual Replays. Streak dates follow Steam’s UTC calendar. Missing dates stay hidden. These highlights add no sessions or hours and never trigger a personal record.

The regular Steam sync checks older saved Replays once for these fields. Previously saved play time stays available if a Replay is no longer shared.

![Year on year: genres and time of day, this year against last](docs/images/year-on-year.webp)

<table>
<tr>
<td><img src="docs/images/game.webp" alt="Starfall Tactics with platform links, achievements, play history and notes"></td>
<td width="30%"><img src="docs/images/phone.webp" alt="The Library in list view on a phone"></td>
</tr>
</table>

<table>
<tr>
<td width="40%"><img src="docs/images/wrapped.webp" alt="A Wrapped share image: hours of play, top game, longest streak, achievements, top genre and play per month"></td>
<td>

Open **Wrapped** under **Year on year** and choose a year. Press Play to watch, or use the arrows, swipe or scroll to move at your own pace. Select a month to see its total. **Reduce motion** turns effects off for both recaps until you reload the page. Wrapped also follows your device’s motion setting. Save the final poster or share it on supported devices. GameLedger draws the image locally without your account name, avatar or notes.

Open **Data accuracy** to see where your hours came from. Expand a game to check its store copies, or look up excluded apps, simultaneous sessions and games with a last-played date but no measured duration. The annual recap separates **Measured** play on known dates from **Steam verified** time known only to the month. Estimates and undated hours stay out of the recap. Undated time covers all years.

[Try Wrapped with fictional games](https://daredoole.github.io/GameLedger/demo/#wrapped)

</td>
</tr>
</table>

<details>
<summary>Send a Wrapped card or save the full story as a PDF</summary>

<img src="docs/images/wrapped-share.webp" width="650" alt="Wrapped card preview with a top game switch, link, image and full PDF options">

Choose **Send Wrapped** at the top of a monthly or annual recap. Check the preview, then choose **Copy link**. Friends can open the card in a browser and save it without a Home Assistant account. You can also save a PNG or choose **Share image** on supported devices.

Choose **Save full story as PDF** to download every slide in the selected month or year on one continuous page. Use **Fit to width** in your PDF viewer and scroll. The illustrated PDF uses images, so its text cannot be selected. It includes the games, dates and statistics shown in the story, even with **Include top game** switched off. That switch controls the short card only. The PDF is created on your device and stays there until you share it.

The **Made with GameLedger** credit on the last slide, in the sharing dialog, on the shared card page and at the bottom of the PDF opens [GameLedger on GitHub](https://github.com/daredoole/GameLedger). The destination is the same for everyone and contains no play data.

The share link carries the period, language, play time rounded to the minute, days played and achievement count. **Include top game** adds up to 96 characters of the title. It starts off each time. The card leaves out your profile, Home Assistant address, notes, goals and session dates.

Anyone with the link can read, change or forward those numbers. Links are snapshots and cannot be revoked. The data is in the part after `#`, which the browser reads locally. Send the image instead if a messaging app removes that part.

</details>

<details>
<summary>Save or share a Wrapped video</summary>

<img src="docs/images/wrapped-video.webp" width="360" alt="Local video preview with play time, days played and achievements. The top game is optional.">

Choose **Preview video** on the final annual slide or the film button at the top of Monthly Wrapped. The cards show exactly what goes into the silent portrait video. Your top game is optional and starts off. No profile names, notes, exact dates, microphone or screen capture are used.

Choose **Create video** and keep the page visible for about 8 seconds, or 10 with the game included. Watch the result, then choose **Save video** or **Share video** on supported devices. Close the preview to discard the recording. Your browser makes the file locally in WebM or MP4 format. If recording is unavailable, you can still share a card for either period.

</details>

<details>
<summary>How GameLedger calculates Wrapped</summary>

<img src="docs/images/wrapped-highlight.webp" width="620" alt="A 13-day streak with its dates and 32 hours 44 minutes of recorded play">

Annual and Monthly Wrapped pick one highlight when there are at least three dates with recorded play. A change of at least 25 percentage points in the weekend share comes first, with at least four dates in each period. A streak of seven days or more covering at least a tenth of the dates takes priority over an hours milestone. Each day in a streak needs five minutes of play. Ties go to the latest streak. If you reached a milestone, its date comes from adding measured seconds in order. Below five hours, a three-day streak can still earn a highlight. Shorter histories skip the extra slide.

<img src="docs/images/wrapped-accuracy.webp" width="340" alt="Wrapped accuracy report with measured play, imported time and exclusions">
<img src="docs/images/wrapped-recovery.webp" width="340" alt="Missing durations grouped by platform with last activity dates and links to import previews">

Open **Missing durations** to find copies with a last activity date in the selected year but no measured time that year. Each date uses Home Assistant’s time zone. It helps you locate records and adds no minutes on its own. Admins with connected sources can open **PC play history** for Steam or Epic, **Steam process log**, or **Playnite history** for GameActivity files. Choose a file to preview it before confirming an import.

- Annual Wrapped checks Steam Replay records from 2022 onward against the connected account and requested year. Saved results from earlier versions need a successful refresh first. Only per-game monthly seconds qualify. Annual percentages and dates inferred from monthly totals remain estimates.
- For each Steam game, GameLedger subtracts recorded play, including corrected or overlapping intervals, and checks adjacent local dates near UTC month boundaries. Months through the first store reading can fill gaps. The first reading and current lifetime total limit how much can be added across **all years**. Later months rely on regular tracking.
- Steam month totals can change hours, rankings and the monthly chart. Only measured dates count toward days, streaks and sessions. Monthly Wrapped still uses dated play. Steam totals alone cannot reveal whether two games ran together. In **Data accuracy → Review Steam months**, users with correction access can exclude or restore a game’s extra time for one month without changing recorded history or lifetime totals.
- For each game and local day, GameLedger uses the larger of the recorded store increase and the combined session time. Where timed sessions overlap, the game that started first gets the shared seconds. Recognized utilities, launchers, media and streaming apps are excluded. Streaming overlap is already part of excluded app time.
- Matching titles share a rank across stores. The most played copy supplies the artwork. Different games can share a title, so check the copies in the report. Each store keeps its own library entry and lifetime total.
- A day counts toward a streak at five measured minutes. First recorded play means the earliest measured date available. The current year is compared with the same dates last year.
- Only timed sessions can establish time of day and session length. A daily import can fill a date but cannot reveal simultaneous play or idle time. Days reaching 20 hours are flagged and kept in full. Missing logs can leave the recap incomplete.
- Original history, lifetime milestones and household screen-time limits stay intact. Choose **With estimates** in Insights to explore inferred dates.

</details>

![Friends: who is online, what they are playing and how many games you share](docs/images/friends-section.webp)

<table>
<tr>
<td width="50%"><img src="docs/images/friend.webp" alt="A friend's page: games in common with both play times side by side"></td>
<td width="50%"><img src="docs/images/compare.webp" alt="Comparing achievements with a friend: both, only you, only them"></td>
</tr>
</table>

## Set up (about two minutes)

1. **[Open GameLedger in Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=daredoole&repository=GameLedger&category=integration)** (Home Assistant 2026.11 or later). If prompted, connect GitHub and add the custom repository. Select **Install**, then restart Home Assistant.

   - **Adding it by hand?** Go to **Settings → Marketplace → Add from link**, enter `daredoole/GameLedger` and select **Add**. Choose **Integration** if asked. Open GameLedger and install it as above.
   - **Home Assistant 2025.6–2026.10** users can [open GameLedger in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=daredoole&repository=GameLedger&category=integration), download it and restart Home Assistant.
   - **Manual install** — Extract `game_ledger.zip` from the [latest release](https://github.com/daredoole/GameLedger/releases/latest) into `config/custom_components/game_ledger/` so that `manifest.json` is directly inside that folder. Restart Home Assistant.

2. **Add the integration.** Go to **Settings → Devices & services → Add integration** and pick **GameLedger**.
3. **Pick your accounts.** Choose any of Steam, Xbox, PlayStation, Epic Games, Nintendo Switch, GOG, RetroAchievements and PC games. Follow the setup steps for each account.

   | Account | You paste | Where it comes from |
   |---|---|---|
   | Steam | A Web API key and your profile link | [steamcommunity.com/dev/apikey](https://steamcommunity.com/dev/apikey) (any domain, for example `localhost`) |
   | Xbox | An Xbox account | Choose [Microsoft device code](#xbox-sign-in), use your own Microsoft app, or enter an OpenXBL key. |
   | PlayStation | Your NPSSO value | Sign in at [playstation.com](https://www.playstation.com/), then open [this page](https://ca.account.sony.com/api/v1/ssocookie) and copy the `npsso` value. It is the same sign-in Home Assistant's built-in PlayStation Network integration uses. |
   | Epic Games | A one-time code | The setup screen links to Epic's sign-in page. Copy the `authorizationCode` value, or paste the whole page. |
   | GOG (preview) | The address GOG shows after you sign in | The setup screen links to GOG's sign-in page. After signing in GOG shows a blank page: copy its whole address (it contains `code=`). |
   | RetroAchievements | Your username and Web API key | Your [RetroAchievements settings](https://retroachievements.org/settings), under **Authentication**. |
   | PC games | Nothing | Pick one entity per game that is on while it runs, such as System Monitor's `binary_sensor.system_monitor_process_eldenring_exe`. The game takes the entity's name. Or turn on **Playnite reports here** and copy the address it shows into the [Playnite add-on](#playnite); then no entities are needed. |
   | Nintendo Switch | Nothing | Set up Home Assistant's [Nintendo Switch parental controls](https://www.home-assistant.io/integrations/nintendo_parental_controls/) integration first (Home Assistant 2026.10 or later), then pick the Switch and the player. |

   Every key and code is checked as you enter it, so a typo shows up straight away.
4. **Done.** Open **Games** in the sidebar. The first sync takes a minute.

For Steam achievements and play time, your profile's **Game details** must be **Public** ([privacy settings](https://steamcommunity.com/my/edit/settings)). If it isn't, GameLedger raises a repair notice that tells you exactly that.

## Xbox sign-in

**Upgrading from the built-in Xbox sign-in?** Xbox sync pauses until you open **Settings → Devices & services → GameLedger** and choose **⋮ → Reconfigure** on the existing player row. Keep Xbox checked, submit, and choose **Update** for Xbox on the **Review connections** screen. Then choose one of the options below. GameLedger checks the saved Xbox ID to prevent mixing histories. To track another Xbox account, add a separate GameLedger player. Existing OpenXBL users can keep their keys.

**Microsoft device code** is the default for new Xbox connections. Each player signs in separately. GameLedger handles the app registration, so you can skip Application Credentials.

1. Choose **Microsoft device code** in the Xbox step and submit. The next screen shows your code.
2. Keep the setup window open. On a phone or computer, follow the Microsoft link shown **with the code** in Home Assistant and enter that code. For personal Xbox accounts, Microsoft typically uses [microsoft.com/link](https://www.microsoft.com/link).
3. Sign in with the player's Xbox account. Confirm the app is **GameLedger** before approving. Only enter a code from a setup you started yourself. Never share the code.
4. Home Assistant continues automatically after GameLedger verifies the Xbox profile. Complete the remaining setup steps to save your changes. If Epic is already connected, leave its code blank and press **Submit** to keep the same account. If the code expires, restart setup for a new code. GameLedger renews the sign-in in the background.

**OpenXBL** works without a Microsoft app registration. Select **OpenXBL** and submit. On the next screen, paste your API key from [xbl.io](https://xbl.io/), and submit. You can leave the field blank to keep an existing key.

**Microsoft with application credentials** is an alternative for administrators who want to use their own Microsoft app. Only this method requires the following web app setup.

1. In [Microsoft Entra](https://entra.microsoft.com/), go to **App registrations → New registration**. Name it **GameLedger** and choose **Personal Microsoft accounts only**. See [Microsoft's Xbox sign-in guide](https://learn.microsoft.com/en-us/xbox/gdk/docs/services/fundamentals/s2s-auth-calls/service-authentication/live-website-authentication).
2. Choose **Web** and enter `https://my.home-assistant.io/redirect/oauth` as the redirect URI. If you disabled My Home Assistant, use your Home Assistant HTTPS address followed by `/auth/external/callback`. Select **Register**.
3. Copy the **Application (client) ID**. Under **Certificates & secrets → New client secret**, create a secret and copy its **Value**. Keep it private and note its expiry.
4. In Home Assistant, open **Settings → Devices & services → ⋮ → [Application credentials](https://www.home-assistant.io/integrations/application_credentials/) → Add**. Select **GameLedger**, give the credentials a name, and enter the client ID and secret value.
5. In GameLedger's **Xbox** step choose **Microsoft with application credentials** and submit. Choose the credentials if prompted. Sign in with the player's Microsoft account and approve Xbox access for background sync.

GameLedger refreshes only its own Microsoft sign-in. The built-in Xbox integration is independent.

## How accurate is it?

GameLedger keeps every reading and works out the change since the last one, so daily and weekly totals build up from the day you install it.

| Account | How often | What's exact |
|---|---|---|
| Steam | Presence every minute, library every 15 minutes | Sessions to the minute while the game is running. Daily and weekly totals. |
| Xbox | Presence every 2 to 4 minutes, play time hourly | Sessions to a few minutes. Daily and weekly totals. |
| PlayStation | Presence every 2 minutes, play time every 30 minutes | Daily and weekly totals for PS4 and PS5 games. Sessions follow presence while you are online. |
| Nintendo Switch | Every 5 minutes | Daily and weekly totals per game. Nintendo reports play a few minutes late, so a session ends 15 minutes after the count stops growing. GameLedger uses the public `device_usage_report` action. Tracking begins with today's report. Previously imported days stay in your history. |
| GOG (preview) | Every 30 minutes | Daily and weekly totals from GOG's lifetime play time per game, which GOG Galaxy counts. Your GOG profile's game stats must be visible. |
| RetroAchievements | Presence every 2 minutes, games hourly, achievements every 15 minutes | Sessions and totals while an emulator reports rich presence (RetroArch and other RetroAchievements emulators send it about every 2 minutes, so a session ends about 5 minutes after the last update). Play from before you add it is not known. |
| PC games | Every minute | Sessions and totals to the minute while the entity is on. |
| Playnite | As Playnite reports | Sessions while a game runs. Play time is Playnite's own count, added when the game stops; a game's play time from before is not spread over past days. |
| Epic Games | Hourly | Daily and weekly totals. Epic uploads play time when you quit a game, so a long evening appears in one go at the end. |

### Check a period’s total

In **Insights**, choose your dates and platform, then select **Explain total**. The headline uses the same rounding and estimate setting as the chart. The breakdown shows hours, minutes and seconds. The PC import line is part of measured play. Steam Replay’s monthly allocation is part of estimated play for individual days. Choose **Tracked only** to move all estimates outside the headline.

<img src="docs/images/period-accuracy.webp" width="520" alt="Play time breakdown separating measured time, estimates, overlap and the undated balance">

The report shows excluded apps separately. Overlapping seconds belong to the game that started first, even if you filter to the other platform. Undated time belongs to lifetime totals across all years. A dash means the undated balance is unavailable.

### Explore your history

Open **Games → Insights → Explore history**. Choose a year, select a monthly bar and pick a day to see the games, platforms, imports and unlocks behind it. The explorer uses the platform and estimate filters from Insights. Browsing leaves your report dates unchanged.

![History explorer showing measured play, hatched estimates and a day with an Xbox unlock but no measured Xbox play](docs/images/history-explorer.webp)

Solid bars show measured time. Hatching shows estimates, including days inferred from Steam Replay monthly totals. A diamond marks a possible gap. Choose **Next gap** to move through these dates across years. GameLedger checks each copy’s latest play date against measured time for that copy. It also flags an unlock when there is no measured time on that platform that day. A delayed unlock can be misleading. These clues never add minutes. An unmarked day with no records means there is no known activity for the selected filters.

### Fill missing Steam and Epic days on PC

Have older logs or replays? GameLedger can give some of your **existing** playtime a date. Your store totals stay the same. You can use a partial collection. Time without a reliable date stays estimated or undated.

1. [Download collect_history.py](https://github.com/daredoole/GameLedger/releases/latest/download/collect_history.py) to your gaming PC. Use Python 3.11 or newer. Open a terminal in the download folder.
2. Run `py collect_history.py` on Windows or `python3 collect_history.py` on Linux or macOS. The collector checks common Steam locations and Windows folders for Rocket League and Fortnite. You can also give it folders copied from another PC or supported reports.
3. In **Games → Settings → History and data → PC play history**, choose `gameledger-history.json` as an administrator. Review the player, duration, skipped rows and up to ten example game-days. Cancel to discard the preview or select **Import** to save. Repeating an import leaves the same days alone.

After an import, open **Games → Insights → PC play history**. The shortcut shows the full imported duration for the selected platform in hours, minutes and seconds. It selects the first through last imported dates and opens the timeline with estimates off. The charts include all tracked play in that interval. Open a dated row to see the game. In the Library, expand **PC play history** below the game's chart to see each measured date and exact duration for that platform.

Use **Monthly story** to jump to a month with recorded play. The play calendar ends on the last date of a custom range. Annual **Wrapped** also offers earlier years. It shows estimates separately in **Data accuracy**. A day with no known start time contributes to playtime without inventing a session or a time of day.

If a Steam log exceeds a whole-minute lifetime total by less than one minute, the preview normally skips it. **Review with Steam totals** lets you compare the logged and shorter durations before deciding. It appears only for a single date matching the last play, with no measured time for that game and no conflict with Steam Replay. The first and latest lifetime readings must agree. **Skip these dates** returns to the original preview. Only **Import** saves the reviewed days.

<details>
<summary>Example of a Steam duration review</summary>

![Steam preview with a shorter lifetime total and a separate review button](docs/images/steam-duration-review.webp)

</details>

For example, to combine two exported reports in the same folder, run

```sh
python3 collect_history.py steam.zip epic.zip --output combined.json
```

- Steam supports completed runs in `gameprocess_log*.txt` and measured per-app seconds from `history/daily.csv` or `report/direct_only/daily.csv` with overall rows. Keep those folder names if you extract a report. The extended report’s mixed `report/daily.csv`, shader estimates, crash intervals and activity dates without durations are ignored. Epic supports completed Rocket League and Fortnite logs, timed replays and `verified/events.jsonl` with UTC starts and durations. Pass ZIP files directly or select the report files. Other ZIP contents are ignored. For custom paths, pass a Steam logs folder, a Rocket League `TAGame` folder or a Fortnite `FortniteGame/Saved` folder.
- Use files belonging to one player. Close games first. Use the computer's original time zone for wall-clock times or specify e.g. `--timezone America/New_York` if time zone data is installed. Daily Steam reports already have calendar dates. Check that they match your Home Assistant time zone.
- The collector works offline. Only platform, game ID, date and seconds go in the JSON. Keep this file private. Overlapping recordings of the same game count once. Conflicting daily reports are skipped. The collector skips unfinished events, ambiguous overlaps, days shorter than one minute and today. It never overwrites an output file.
- Each game-day must predate the game's first reading and fit its remaining lifetime and available Steam Replay totals. GameLedger checks oldest dates first. Existing days and sessions take priority. A measured day replaces estimates for that game on that date. Daily evidence cannot establish individual session times. To import detailed Steam sessions, use **Play history** first.

### Steam play from before you installed GameLedger

The Steam client keeps a log of every game it starts and stops on a computer: `logs/gameprocess_log.txt` in the Steam folder (`~/.local/share/Steam` on Linux, `C:\Program Files (x86)\Steam` on Windows). Steam trims it as it grows, so it usually covers the last few weeks or months. An admin can add it under **Settings → Play history** on the Games page (the gear button): its sessions become real tracked play, replacing estimates on those days. Only games in your Steam library are added, never over time already tracked, so importing the same file again adds nothing. Sessions shorter than a minute are left out, and relaunches a minute apart count as one.

Polling Epic more often would not make it more precise: Epic only reports a lifetime total, updated when a game closes. Epic counts play through the Epic Games Launcher; games started from other launchers don't report time to Epic.

## Entities

| Entity | Example | Notes |
|---|---|---|
| `sensor.gameledger_now_playing` | `Starfall Tactics` | Cover art as the entity picture; `source`, `since` and `played_on` attributes. |
| `binary_sensor.gameledger_playing` | `on` | Also one per account that reports live play (Steam, Xbox, PlayStation, Nintendo Switch, RetroAchievements, PC games). |
| `sensor.gameledger_play_time_today` | `1.5 h` | Also per account. Resets at midnight. |
| `sensor.gameledger_play_time_this_week` | `9.2 h` | Week starts on Monday. |
| `sensor.gameledger_play_streak` | `4 d` | Days in a row with at least 5 tracked minutes, up to today (or yesterday, until you play today), as on the Games page. |
| `sensor.gameledger_achievements_this_week` | `7` | Unlocks since Monday. |
| `sensor.gameledger_most_played_this_week` | `Starfall Tactics` | `platform`, `game_id` and `minutes` attributes. Unknown until something is played this week. |
| `sensor.steam_lifetime_play_time` | `1,204 h` | One per account. |
| `sensor.steam_achievements` | `412` | Steam, Xbox, PlayStation (trophies), GOG and RetroAchievements. |
| `sensor.playstation_trophy_level` | `214` | PlayStation only. |
| `sensor.retroachievements_points` | `1,234` | RetroAchievements only. |
| `sensor.xbox_gamerscore` | `23,450` | |
| `button.gameledger_sync_now` | | Syncs every account now. |
| `calendar.gameledger_play_sessions` | `on` | On while a game is being played. Every tracked play session as an event (game, platform, length), for the calendar panel, the calendar card and automations. |
| `event.gameledger_play_session` | time of the last event | `event_type` is `session_started` or `session_ended`, with the same data as the bus event. Shows in the logbook and works as a state trigger. |
| `event.gameledger_achievement` | time of the last unlock | `event_type` `achievement_unlocked`, with the unlock's data. |
| `image.gameledger_now_playing_cover` | | The cover of the game being played, for picture cards and notifications. No image while nothing is played. |
| `todo.gameledger_backlog` | `3` | Games you marked Backlog, to play (and those Beaten or 100% as done). Add a game by its name, check it off to mark it beaten, and its description is your notes. Works with Assist: "add Hades to my backlog". |
| `sensor.gameledger_play_time_left_today` | `40 min` | Unknown while no daily limit is set. |
| `binary_sensor.gameledger_over_daily_limit` | `off` | On once today's play reaches the limit. |
| `binary_sensor.gameledger_curfew_active` | `off` | On during the curfew window while the curfew is switched on. |
| `number.gameledger_daily_play_limit`, `number.gameledger_weekend_and_holiday_play_limit`, `switch.gameledger_curfew`, `time.gameledger_curfew_starts`, `time.gameledger_curfew_ends` | | Screen-time settings, on the GameLedger device. The weekend and holiday limit follows the daily limit until set. |
| `button.gameledger_add_15_minutes_of_play` | | Adds 15 minutes of bonus time for today. |
| `number.gameledger_weekly_play_goal`, `number.gameledger_games_to_finish_this_year` | `10` | Goals; 0 for none. |
| `sensor.gameledger_weekly_play_goal`, `sensor.gameledger_yearly_finished_games_goal` | `65 %` | Progress towards each goal, with `target`, `current` and `period` attributes. Unknown without a goal. |
| `event.gameledger_records_and_milestones` | time of the last event | `event_type` `record_broken`, `milestone_reached` or `goal_reached`, with the event's data. |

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

### Long-term statistics

GameLedger also keeps hourly statistics of play time for each platform, going back to the first session it knows of (imported history included), not just to the day it was installed. Pick **GameLedger Steam play time** (and the other platforms) in a **Statistics graph** card, with *Change* as the stat type, to see hours per day, week or month. They update a few minutes past each hour.

## Dashboard cards

![The now playing, play time per day and gamer cards](docs/images/cards.webp)

GameLedger adds three cards to every dashboard. There is nothing to install or add as a resource: edit a dashboard, choose **Add card** and search for *GameLedger*.

| Card | Shows |
|---|---|
| `custom:game-ledger-now-playing-card` | The game being played, on which platform and for how long, or the last one played. Also today's time left. |
| `custom:game-ledger-week-card` | Play time per day by platform for the last 7, 14 or 30 days, compared with the period before. Hover or focus a day for details. |
| `custom:game-ledger-gamer-card` | Profile, platforms with Gamerscore and trophy level, today, the last 7 days, lifetime, achievements and today's limit. |

Every card takes an optional `title` and `entry_id` (a household player; leave it out for the first). The week card also takes `days` (7, 14 or 30).

```yaml
type: custom:game-ledger-week-card
title: Gaming
days: 14
```

## Settings and profile pictures

The gear button on the **Games** page opens **Settings**. You’ll find every account with its picture, name and when it last synced (or what went wrong), the Steam play history import and every option for admins (the same ones as in Home Assistant's **Configure**; saving restarts GameLedger), and a link to change accounts and sign-ins.

Under **History and data**, admins can preview a Steam log or Playnite GameActivity files. Check the player, skipped counts and total duration of new sessions. Each new session shows the game, start time and exact duration. For more than ten sessions, use the arrows to browse the full batch, search by game or turn on **Newest first** to check your latest play. The duration above the results follows your search. The count and duration below show the full batch. **Import all** saves every eligible session, including those outside the search results. For Playnite, **Skipped on this device** counts incomplete records and sessions under a minute or over 24 hours. **Already tracked** counts overlaps, including duplicates in the same batch. **Outside library** counts sessions for games that haven’t synced. Choose **Cancel** to leave history unchanged or **Import** to save all eligible sessions. If a sync changes which sessions qualify, GameLedger saves none of them. Choose the same files again to review the changes.

The preview shows the date and time in Home Assistant’s time zone first. If your device uses a different zone, its time appears below. The GMT offset distinguishes repeated hours when the clocks go back. If the browser cannot display the home zone, the preview shows only **This device**. For Steam logs, use a device set to the gaming PC’s original time zone. Steam records local clock times.

![Playnite preview with one new session, one overlap and three records skipped on the device](docs/images/session-clocks.webp)

<details>
<summary>Reviewing a larger import</summary>

![Session preview showing game search, newest sessions first, the first ten of 24 sessions and the full import count](docs/images/session-browser.webp)

</details>

For a GameLedger backup, the preview checks game identities across the file. The restore checks for duplicate history as it processes each part.

Each account can show its own picture, another account's (Epic Games has no picture of its own, so it can borrow your Steam or Xbox one), or one you upload. Uploads are cropped to a square and shrunk to 256 px in your browser, and only PNG, JPEG or WebP pictures up to 200 kB are kept, in GameLedger's database. Pictures show on the Games page and the dashboard cards. A player linked to a person can change only their own pictures, unless they are an admin.

## Look and feel

The palette button on the **Games** page opens **Look and feel**. Everything previews as you change it; **Save** keeps it for your Home Assistant user on every device, and **Cancel** puts it back.

- **Themes**: Midnight (the default), Light, OLED black, Slate, Synthwave, Forest and Ember, or **Auto**, which follows Home Assistant's light or dark mode (Light or Midnight) and switches as soon as Home Assistant does. Each keeps every platform colour readable in the charts; Light has its own darker chart colours, checked for colour-blind separation like the dark ones.
- **Accent colour** for highlights, focus rings and sliders.
- **Background**:
  - **Now playing**: the art of what you are playing (the default).
  - **A game**: any game's wide artwork from your library.
  - **Steam**: the background equipped on your Steam profile (animated ones play as muted video, and stay still when your system asks for reduced motion), and the Points Shop backgrounds of your most played Steam games.
  - **Wallpapers**: a search of [wallhaven.cc](https://wallhaven.cc/), safe for work only, starting with the game you are playing. Home Assistant runs the search, cached for a day; the images belong to their owners.
  - **Image link**: any `http(s)` address, or a file in your `www` folder as `/local/wallpaper.jpg`.
  - **Plain**.

  Blur and strength sliders set how much it shows.
- **Card opacity**, from glassy to solid.
- **Layout**: hide any section of the page (the now-playing header included) and move sections up or down; charts redraw to their new width. **Compact** tightens spacing and covers to fit more on screen.
- **Custom CSS** for anything else. It only styles this page, for your user. If a rule breaks the page, add `?safe` to the address to open it without your CSS, then fix or reset it.

Background images load straight from their site (Steam's CDN, Wallhaven or your link) in your browser, so that site sees the request.

### Test a controller

In **Games → Home**, select **Test controller** next to **TV mode**. Keep the tab active and press a button to wake the controller. If the browser blocks access, try opening Home Assistant over HTTPS.

- Press A, B and each direction on the D-pad. Each button gets a checkmark when the browser sees it.
- Move the left stick. The dashed line shows where TV mode starts moving the selection. If the dot crosses that line at rest, the stick may be drifting.
- Check each connected controller separately. Choose **Close**, press Escape or hold B for two seconds to return. Release the buttons and center the sticks before navigating again.

The test runs locally in your browser. GameLedger does not save or send the readings.

![Controller test with all six buttons checked and the left stick pointing right](docs/images/controller-check.webp)

## Households

Add GameLedger again (**Settings → Devices & services → Add integration → GameLedger**) for each player. Give them a name and, optionally, link their Home Assistant person.

- Each player gets their own accounts, history database, devices (for example *GameLedger Alex* and *Alex Steam*), daily limit and curfew. The first player keeps the names they always had.
- The Games page shows a player switcher. It opens on the signed-in person's own stats and remembers a manual choice.
- Assist answers for the asker's linked player, or for anyone by name: *"How long has Alex played today?"*
- Everyone who can open the Games page can see every player's stats.

## Screen time

Set a **Daily play limit** (minutes, 0 for none) and a **Curfew** window on the GameLedger device. The Games page shows today's play against the limit, and the curfew when it applies.

![Today's play against the limit, on a day off with bonus time, and the Ask for more time button](docs/images/screen-time.webp)

- **Weekends and holidays**: set a **Weekend and holiday play limit**. Until you do, the daily limit applies on those days too. Saturday and Sunday count as days off. To add holidays, pick a **Workday sensor** in the options: a binary sensor that is off on days off, such as one from Home Assistant's Workday integration with your country's holidays and any school breaks added.
- **Bonus time**: press **Add 15 minutes of play**, or call `game_ledger.add_bonus_time` with any number of minutes (up to 12 hours a day), for example from a notification action. Bonus time adds to today's limit and ends at midnight; it does nothing on a day without a limit.
- **Asking for more time**: once 15 minutes or less are left, the Games page offers **Ask for more time** (30 minutes). The **GameLedger more time** blueprint sends the request to a parent's phone with **Approve** and **Decline** buttons; approving adds the time as bonus time, and the answer shows on the Games page. A request also comes from `game_ledger.request_more_time`, and one that waits 10 minutes unanswered can be replaced. Only an administrator or an automation can answer (`game_ledger.answer_time_request`) or add bonus time.
- **Chores**: pick a **Chore list** (any Home Assistant to-do list) and **Minutes per chore** in the GameLedger options. Each item ticked off adds that much bonus time for today, once per item: unticking and ticking it again earns nothing, and items already done when you pick the list do not count. Bonus time stays capped at 12 hours a day.

[![Import the more time blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fdaredoole%2FGameLedger%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fgame_ledger%2Fmore_time.yaml)

[![Import the screen-time blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fdaredoole%2FGameLedger%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fgame_ledger%2Fscreen_time.yaml)

The **GameLedger screen time** blueprint warns when time is running low. When the limit is reached or the curfew starts during play, it waits a grace period to save and quit. If a game is still running after that, it runs your actions: a notification, or pausing or turning off the console through its own integration or a smart plug. Today's play counts every connected account. For Xbox and PlayStation, time between syncs is counted from live presence.

To stop play without cutting power, pick **Consoles to pause** in the blueprint: when time is up or the curfew starts, and the game is still running after the grace period, it pauses the game (or puts the console in standby, if you choose) through the console's own Home Assistant integration, such as Xbox or PlayStation. A console that is asleep or refuses does not stop the other actions.

## Goals

Set a **Weekly play goal** (hours) and **Games to finish this year** on the GameLedger device; 0 means no goal. The Games page shows each goal's progress, and the **Weekly play goal** and **Yearly finished games goal** sensors give it as a percentage, with the target, the amount so far and the period as attributes. A game counts as finished when its status becomes *Beaten* or *Completed* during the year. Each goal fires `game_ledger_goal_reached` once per week or year when it is met, also as a device trigger and on the *Records and milestones* event entity.

## Weekly and monthly reports

Every Monday at 9:00, GameLedger sums up the week before for each player. The summary covers play time and how it compares with the week before, play time per platform, the top three games, the busiest day, the longest session, and achievements unlocked. It comes with a ready-made title and message, such as *Your gaming week: 12 h 30 min of play last week, 2 h more than the week before. Most played: Starfall Tactics (5 h 10 min). Busiest day: Saturday (3 h). 14 achievements unlocked.*

[![Import the weekly report blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fdaredoole%2FGameLedger%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fgame_ledger%2Fweekly_report.yaml)

- **To your phone:** the **GameLedger weekly report** blueprint sends it through the Home Assistant app. You can limit it to one household player and add more actions.
- **The whole household:** with two or more players, GameLedger also sums up everyone's week in one `game_ledger_household_report` event: each player's play time, the change from the week before and their most played game. Turn on **Household report** in the weekly report blueprint to get it on your phone, or call `game_ledger.household_report` for any week.
- **In your own automations:** use the **The weekly report is ready** trigger on the GameLedger device, or the `game_ledger_weekly_report` event.
- **Any week, on demand:** the **GameLedger: Weekly report** action (`game_ledger.weekly_report`) returns the report as a response. Pass `weeks_ago: 0` for this week so far, and `config_entry_id` for a household player. Assistants that use an AI model can call it from a script.

### Monthly report

On the first of each month at 9:00 the month before is summed up the same way, plus the games played for the first time that month, such as *Your gaming month: 42 h of play in November, 6 h more than the month before. Most played: Starfall Tactics (18 h). Busiest day: Saturday (5 h). 3 new games started.* Use the **The monthly report is ready** trigger, the `game_ledger_monthly_report` event, or the **GameLedger: Monthly report** action (`game_ledger.monthly_report`, with `months_ago: 0` for this month so far).

Turn both off with **Weekly and monthly reports** in the options.

## Voice (Assist)

Ask *"How long have I played today?"*, *"How much did I play this week on Xbox?"*, *"What am I playing?"* or *"What is Nova playing?"*. The play-time answer includes the time left when a daily limit is set.

- **Assistants that use an AI model** (OpenAI, Anthropic, Google, Ollama) with **Assist** control enabled pick these up on their own.
- **The built-in Assist agent** needs the sentences: copy [`custom_sentences/en/game_ledger.yaml`](custom_sentences/en/game_ledger.yaml) to `custom_sentences/en/` in your Home Assistant config folder, then restart.

## Events and automation triggers

GameLedger fires these events. Each Steam, Xbox and PlayStation device offers the game events as triggers, and the GameLedger device offers the reports, records, milestones, goals and requests for more time, in the automation editor (**Device → GameLedger**), and the Logbook shows each one as a single line, such as *Steam started playing Starfall Tactics* or *PlayStation unlocked the gold trophy “Lift Off” in Astro Trail*.

| Event | Data |
|---|---|
| `game_ledger_session_started` | `entry_id`, `platform`, `platform_name`, `game_id`, `game`, `started_at`, `played_on` (see [Where you play](#where-you-play)), `device_id` |
| `game_ledger_session_ended` | The same, plus `ended_at` and `minutes` |
| `game_ledger_weekly_report` | `entry_id`, `player`, `title`, `message`, `week_start`, `week_end`, `minutes`, `previous_minutes`, `change_minutes`, `days_played`, `platforms`, `top_games`, `busiest_day`, `achievements`, `longest_session`, `device_id` (the GameLedger device) |
| `game_ledger_achievement_unlocked` | `entry_id`, `platform`, `platform_name`, `game_id`, `game`, `achievement`, `description`, `icon`, `rarity`, `score`, `tier` (PlayStation), `unlocked_at`, `device_id` |
| `game_ledger_record_broken` | `entry_id`, `record` (`longest_session`, `best_day`, `longest_streak`, `best_unlock_day`), `value`, `unit` (`min`, `days` or `achievements`), `previous`, `day`; for the longest session also `platform`, `platform_name`, `game_id`, `game`; `device_id` (the GameLedger device) |
| `game_ledger_monthly_report` | `entry_id`, `player`, `title`, `message`, `month_start`, `month_end`, the weekly report's figures for the month, `new_games`, `new_games_count`, `device_id` (the GameLedger device) |
| `game_ledger_household_report` | `title`, `message`, `minutes`, and `players`: for each, `entry_id`, `player`, `minutes`, `previous_minutes`, `change_minutes`, `days_played`, `achievements`, `top_game`. Only with two or more players. |
| `game_ledger_goal_reached` | `entry_id`, `goal` (`weekly_hours` or `yearly_finished`), `target`, `current`, `period`, `device_id` (the GameLedger device) |
| `game_ledger_time_requested` | `entry_id`, `player`, `request_id`, `minutes`, `today`, `today_limit`, `device_id` (the GameLedger device) |
| `game_ledger_time_answered` | `entry_id`, `player`, `approved`, `minutes`, `device_id` (the GameLedger device) |
| `game_ledger_milestone_reached` | `entry_id`, `milestone` (`total_hours`, `game_hours`, `achievements`, `completed_games`), `value` (the threshold reached, such as 100 hours); for hours in one game also `platform`, `platform_name`, `game_id`, `game`; `device_id` (the GameLedger device) |

With every platform shown, the Games page lists them in a **Records and milestones** card under the totals. Records come from tracked play only (never estimates), and are checked after syncs, at most every 10 minutes. The first check after installing only notes where things stand, so years of history do not arrive as events. Milestones are lifetime hours (10, 25, 50, 100, 250, 500, 1,000 and up), hours in one game (from 10), achievements unlocked (from 10) and games completed (from 1).

The session, achievement, record and milestone events are also the **Play session**, **Achievement** and **Records and milestones** event entities of each player, carrying the same data (without `device_id`), so they show in the logbook and history and can be used as entity state triggers.

Unlocks are reported only for achievements GameLedger has already seen locked. The first sync of a game never floods your automations with old unlocks, and at most 25 unlocks are reported per game per sync.

Example: announce rare unlocks.

```yaml
automation:
  - alias: Rare achievement
    triggers:
      - trigger: event
        event_type: game_ledger_achievement_unlocked
    conditions:
      - condition: template
        value_template: "{{ (trigger.event.data.rarity or 100) <= 5 }}"
    actions:
      - action: notify.notify
        data:
          message: "{{ trigger.event.data.achievement }} in {{ trigger.event.data.game }} ({{ trigger.event.data.rarity }}% of players)"
```

### Actions

| Action | What it does |
|---|---|
| `game_ledger.weekly_report` | Returns one player's week (`weeks_ago`: 0 for this week, 1 for last), with a ready-made title and message. |
| `game_ledger.monthly_report` | Returns one player's month (`months_ago`). |
| `game_ledger.household_report` | Returns every player's week together. |
| `game_ledger.add_bonus_time` | Adds bonus time for today (administrators and automations only). |
| `game_ledger.request_more_time` | Asks a parent for more time; fires `game_ledger_time_requested`. |
| `game_ledger.answer_time_request` | Approves or declines a request (administrators and automations only). |

### More blueprints

[![Import the rare achievement blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fdaredoole%2FGameLedger%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fgame_ledger%2Frare_achievement.yaml)

**GameLedger rare achievement** sends an unlock that few players have (10% or fewer by default) to your phone, with its icon, and runs any other actions you add, such as flashing a light.

[![Import the game started scene blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fdaredoole%2FGameLedger%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fgame_ledger%2Fgame_started_scene.yaml)

**GameLedger game started scene** turns on a scene when a game starts and another when the session ends, optionally filtered by game title, platform and household player. Extra start and end actions can control a room or announce the game. [Examples for speakers, phones and Discord](docs/ROOMS.md).

[![Import the session energy blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fdaredoole%2FGameLedger%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fgame_ledger%2Fsession_energy.yaml)

**GameLedger session energy** monitors a dedicated cumulative kWh meter and calculates cost at a fixed rate. It skips reports after an observed reset or missing reading. When a poll closes one game and starts the next, the new `game_ledger_session_started` event includes `previous_started_at` for the handoff. [Setup and limits](docs/ROOMS.md).

[![Import the backlog nudge blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fdaredoole%2FGameLedger%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fgame_ledger%2Fbacklog_nudge.yaml)

**GameLedger backlog nudge** suggests a random game from your **Backlog** list at a time and on days you choose (Friday to Sunday at 19:00 by default), unless a game is already being played.

## Playnite

[Playnite](https://playnite.link/) is a free Windows launcher that brings EA, Ubisoft, Battle.net, Amazon, itch.io, emulators and other libraries into one place. The [GameLedger script extension](playnite/GameLedger) reports games to your PC games account in Home Assistant. This preview has been tested with a simulated receiver and still needs verification on Windows.

1. In GameLedger, reconfigure (or add) **PC games** and turn on **Playnite reports here**. The next screen shows an address. If it starts with `/api/webhook/`, Home Assistant does not know its own local address: put it in front, such as `https://homeassistant.local:8123/api/webhook/…`. Use your HTTPS address if Home Assistant has one: over plain HTTP, anyone watching your home network could read the secret id.
2. Close Playnite. Copy the [GameLedger folder](playnite/GameLedger) with its two files into the Playnite data folder under `Extensions`. For a standard Windows install the manifest should be at `%AppData%\Playnite\Extensions\GameLedger\extension.yaml`. Portable installations use the Playnite folder. Restart Playnite.
3. Choose **Extensions → Connect GameLedger** and paste the full address. Playnite sends the library at startup and after updates, then reports starts, a heartbeat every three minutes and stops for the current game. Check the PC games library in Home Assistant. To disconnect, submit an empty address. Windows protects the saved address for your user.
4. For past sessions, sync the library first. As a Home Assistant admin, open **Games → Settings → Playnite history**. Choose per-game JSON files from `ExtensionsData\playnite-gameactivity-plugin\GameActivity` in your Playnite data folder. The importer targets [GameActivity 3.7](https://github.com/Lacro59/playnite-gameactivity-plugin/tree/v3.7). Keep the original `<game-id>.json` filenames. GameLedger can read the ID from the filename or the file contents. When the two IDs disagree, the whole batch stops before preview. Only game IDs, dated starts and durations leave the browser. Choose up to 5,000 sessions per batch and 32 MB per file. A missing date or non-integer duration counts as an incomplete record. An invalid date string or missing time zone offset rejects the batch. Sessions under a minute, over a day, outside the synced library or overlapping PC history are skipped. Reimporting the same records is safe.

The address works only from your home network and is a secret: anyone with it can add play to your history. To get a new one, turn Playnite off and on again in the PC games step.

The add-on posts small JSON bodies, so anything else can report the same way:

```json
{"event": "library", "games": [{"id": "6f2c1e0a-1b2c-4d5e-8f90-0123456789ab", "name": "Starfield Run", "source": "EA app", "minutes": 120, "last_played": 1796835600}]}
```

`event` is `library` (every game, when Playnite opens), `playing` (a game started, then every few minutes while it runs) or `stopped` (with the game's new `minutes`); `playing` and `stopped` carry one `game`. A game needs `id` (letters, digits and dashes) and `name`; `source`, `minutes` and `last_played` (Unix time) are optional.

GameLedger uses the time it receives a matching `stopped` report as the session end, including the seconds since the last PC poll. After 10 minutes without a `playing` report, the session expires at the last recorded poll. A late stop can still update lifetime minutes without interrupting a different game.

## Where you play

Each session records the device it was played on when that is known, shown in the game's sessions, the session calendar, the `played_on` attribute and event data, and as hours per device on the Games page:

- **Xbox** reports the device: Xbox Series X|S, Xbox One, PC, a phone or tablet (Xbox Cloud Gaming or Remote Play), or a browser.
- **PlayStation** reports PS5 or PS4.
- **Steam** reports when it runs in Big Picture, which is also how a Steam Deck runs (`Steam Deck or Big Picture`), in VR, or with Remote Play Together.
- **Your own entities**: pick **Handhelds and streaming** in the options. While one of them is on (or playing), sessions on any account are named after it. Use anything that is on only while that device is played: a Steam Deck's own entity, a template binary sensor for a Moonlight or Sunshine stream, a Steam Link or a TV's GeForce NOW app as a media player. The first one on, in the order chosen, wins over what the platform reports.

## Options

**Settings → Devices & services → GameLedger → Configure**

- **Show Games in the sidebar**: turn the page off if you only want the entities.
- **Idle after**: how long Steam must show you as Away, with a game open, before that time stops counting (default 10 minutes).
- **Weekly and monthly reports**: sum up last week every Monday at 9:00, and last month on the first (on by default).
- **Person**: the Home Assistant person this player is, so the Games page opens on their own stats.
- **Workday sensor**: a binary sensor that is off on days off, such as one from the Workday integration, so holidays get the weekend and holiday limit.
- **Handhelds and streaming**: entities that are on while a Steam Deck or a streaming client is in use (see [Where you play](#where-you-play)).
- **Chore list** and **Minutes per chore**: a to-do list whose ticked-off items earn bonus time (see [Screen time](#screen-time)).
- **Track friends**: show your Steam, Xbox and PlayStation friends and compare games with them (on by default). Turning it off deletes the friend data GameLedger has stored.

Use **⋮ → Reconfigure** on the player row. Keep all accounts you want under **Accounts to track**. Press **Submit** to open **Review connections**. Each existing connection has its own **Keep existing** or **Update** choice. For example, choose **Update** for Epic and **Keep existing** for Steam and Xbox to renew only Epic. New accounts always open setup. Unchecking an account in the first list removes its connection. If a key stops working, the Epic sign-in expires (after about three weeks without Home Assistant running) or the PlayStation sign-in ends (about two months), Home Assistant asks you to sign in again.

## Privacy

Library filters, collections, favorites, pins, journal entries, personal reviews, custom covers, Home layout and goals sync through Home Assistant’s per-user frontend storage for each player. The browser also caches a copy. If another device saves while you are editing, **Review changes** lets you compare both copies. You can download either copy before you choose one for both devices. This replaces the entire set of personal settings for that player. Unsent edits stay in your browser when local storage is available. Refresh older tabs after updating so they use the same checks. **Library tools → Download settings** saves a separate JSON backup. Keep it private. Restoring it replaces personal settings for the selected player. Standard GameLedger exports still cover shared player records, including game notes and prices. Demo changes last only while the page is open.

- Keys and the Microsoft, Epic, GOG and PlayStation sign-ins are stored in Home Assistant's config entry, like any other integration's credentials. They are only sent to the service they belong to.
- A Steam log you import is read in Home Assistant and not kept: only the game sessions found in it are stored.
- Play history and your notes on games are kept in `game_ledger.db` in your config folder and never leave Home Assistant. Removing the integration deletes it.
- **Settings → Export** downloads your games, play per day (tracked and estimated), sessions, achievements and notes: everything as JSON, or one table at a time as CSV in your local time. Friends are left out, since that is other people's data. A player linked to a person can export only their own history, unless they are an admin.
- **Settings → Restore from an export** (admins) adds the history in a GameLedger JSON export, for example after reinstalling. Nothing already recorded changes: existing games, days, achievements and notes are kept, rows for games no account has are skipped, and sessions over time already recorded are left out, so the same file twice adds nothing.
- Downloaded diagnostics leave out every key, token and account id. The NPSSO value is used once to sign in and never stored.
- Cover art and avatars load straight from Steam, Xbox, PlayStation and Epic's image servers in your browser.
- The **Now playing cover** image is the exception: Home Assistant fetches the cover itself (only from a public `https` address, once per game) so it can be shown in notifications and on any dashboard.
- For friends, GameLedger stores only what the services show any friend: gamertag, Online ID or profile name, avatar, online status, and their games and achievements. Real names are never stored. Friends who keep their library private stay private.
- Answers about friends go to whichever voice assistant you ask. With a cloud AI model, that service receives the friend's name and what they are playing.
- Game info and news come from Steam's public store and news APIs (no key sent) and are cached for a week and six hours respectively.

## Languages

Setup, options, repairs, entity names and services are available in English, German, Spanish and French; Home Assistant picks the one set in your profile. The **Games** page and the dashboard cards follow the language in your profile too. Corrections and new languages are welcome as pull requests to `custom_components/game_ledger/translations/` (and, for the Games page, `tools/panel-text.json`; for the cards, the `TEXT` table at the top of `frontend/game-ledger-cards.js`).

## Troubleshooting

- **"Steam hides this library"**: set Steam **Game details** to **Public**, then try again.
- **"Steam hides your friends list"**: set Steam **Friends List** to **Public** in the same privacy settings, or turn off **Track friends**.
- **"Epic did not accept that code"**: codes work once and expire within minutes. Open the link again for a fresh one.
- **PlayStation is a preview.** It follows the community-documented PlayStation app API and is fully tested against simulated responses, but has not yet been checked on a live account. If something looks wrong, please open an issue with diagnostics.
- **"PlayStation did not accept that NPSSO value"**: sign in at playstation.com again and copy a fresh value. Signing out there invalidates it.
- **"PlayStation game history is private"**: on playstation.com, open **Privacy settings** and set **Gaming | Media** to at least **Only Me**.
- **Xbox shows "hourly limit reached"**: OpenXBL's free plan allows 150 calls an hour. GameLedger stays under it on its own, but other tools using the same key count too. It recovers by itself. You can switch to [Microsoft sign-in](#xbox-sign-in) to bypass the OpenXBL quota.
- **GOG is a preview** as well, built on the endpoints GOG Galaxy and open-source GOG tools use. **"GOG play time is private"**: let others see your profile's game stats in GOG's privacy settings.
- **Nintendo Switch shows nothing**: confirm that Home Assistant offers the `nintendo_parental_controls.device_usage_report` action under **Developer tools → Actions**, then check that Home Assistant's Nintendo Switch parental controls integration reports play for the player, and that the player's nickname has not changed (**Reconfigure** picks it again).
- **A PC game never shows as playing**: open the entity you picked and check it turns on while the game runs. System Monitor only creates process sensors for the processes listed in its options.
- **Something else**: open an [issue](https://github.com/daredoole/GameLedger/issues) and attach diagnostics (**⋮ → Download diagnostics**).

## Known limitations

- **History starts when you add an account.** Lifetime totals from before are estimated onto likely days (hatched in the charts) where there is evidence. Nintendo Switch, GOG and PC history start on the day you add them.
- **Live sessions depend on presence.** Epic Games and GOG only report lifetime totals, so their play shows up in daily totals but not as live sessions.
- **PlayStation and GOG are previews**: they could not be checked against live accounts during development.
- **One GameLedger player per person.** Shared consoles count for whoever's account is signed in.

## Ideas

- Turn the living-room lights down when a game starts, and back up when the session ends, with the **GameLedger game started scene** blueprint.
- Send the **GameLedger weekly report** blueprint's summary to the family chat every Monday.
- Use the **GameLedger screen time** blueprint to warn ten minutes before a child's daily limit, then pause the console's smart plug.
- Show the **now playing** card on a wall tablet, or the **play time per day** card next to the energy dashboard.
- Ask Assist "how long did I play this week on Switch?" from a phone or voice satellite.

## Removing GameLedger

1. Go to **Settings → Devices & services → GameLedger**, open **⋮** on each player and choose **Delete**. GameLedger deletes that player's history database with it.
2. To remove the code too, uninstall **GameLedger** from **Settings → Marketplace** (or HACS on older versions). For a manual install, remove `custom_components/game_ledger`. Restart Home Assistant.
3. Sign-ins you created for GameLedger can be revoked at the source: the Microsoft grant in your Microsoft account permissions, the OpenXBL key at xbl.io, the Steam Web API key on Steam's key page, and the Epic, PlayStation and GOG sign-ins from each account's connected-apps or security page.

## Support the project

GameLedger is free and open source. If it's useful to you, you can [sponsor on GitHub](https://github.com/sponsors/daredoole) or [buy me a coffee](https://buymeacoffee.com/daredoole). The **Sponsor** button at the top of the Games page has the same links. Thank you!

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

`tests/test_readme.py` keeps this README in step with the code: every action, event, entity, option, blueprint,
language and screenshot must be described here, and every YAML example must parse. The screenshots come from the
same made-up data; `npm run screenshots` renders the newer ones again (it needs `ffmpeg`).

See [CONTRIBUTING.md](CONTRIBUTING.md). GameLedger is not affiliated with Valve, Microsoft, Sony Interactive Entertainment or Epic Games.

## License

[MIT](LICENSE)
