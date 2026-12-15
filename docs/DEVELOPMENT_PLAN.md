# GameLedger development plan

The features originally planned for 0.16 through 0.21 are bundled in 0.16.0. The headings below preserve the original planning milestones. Unchecked items still need verification.

## Next seven priorities

Work in this order. Mark each step complete after its checks pass. Keep the account and device checks below open until verified on real hardware.

### 1. History intelligence

- [x] Make missing durations actionable. Show the store’s last activity date, separate copies by platform and suggest the appropriate recovery source. Never credit time from a last-played date alone.
- [x] Add an interactive timeline where players can zoom from a year to a day, inspect source evidence and distinguish gaps from days with no known activity.
- [x] Explain the accuracy of each period with measured, estimated, excluded and undated breakdowns. Verify that reviewing and importing gaps preserves lifetime totals.

### 2. Wrapped 2.0

- [x] Choose personalized stories from measured milestones, surprises, streaks and changes in habits. Handle sparse years and months.
- [x] Animate statistics and transitions with pause, skip and reduced-motion controls. Keep the experience usable on phones, keyboards and TV.
- [x] Export a shareable recap video locally where supported. Keep image sharing available and preview private details before export.
- [x] Share a monthly or annual card by link or image with an optional top game, a no-login viewer and native video sharing where supported.
- [x] Export all monthly or annual slides as one continuous PDF with a separate disclosure for game names and dates. Verify slide order and adjoining edges.

### 3. Game discovery

- [x] Recommend unfinished games by available time, preferred genres and recent play patterns. Explain each choice and let the player dismiss it.
- [x] Check sparse libraries, duplicate editions and hidden games. Keep suggestions separate from recorded time.

### 4. Achievement hunting 2.0

- [x] Plan an ordered path to completion with progress and next steps per game.
- [x] Show difficulty estimates with their basis and indicate when the evidence is insufficient.

### 5. Library showcase

- [x] Build cinematic views of custom shelves with optional animated artwork and still-image fallbacks.
- [x] Show collection value using known prices, keeping currencies separate and flagging unpriced games. Tested with 5,000 titles at 320 px in Chromium and Firefox.

### 6. Gaming command center

- [ ] Combine live play and energy use in a wall display. Distinguish dedicated meter readings from estimates.
- [ ] Verify opt-in controls and restoration on real devices before enabling them. Follow the [room checks](#023--home-assistant).

### 7. 1.0 polish

- [ ] Walk through setup from an empty profile through the first sync and import. Provide recovery steps for missing or unavailable sources.
- [ ] Audit visuals, accessibility and performance across devices, themes and languages. Extend regression tests for every issue found.
- [ ] Repeat the signed download, live demo and installed-panel checks before declaring 1.0 ready.

## Active roadmap for 0.29.0 and beyond

### 0.29 · Verify imports and TV controls

- [x] Review all eligible Steam and Playnite sessions with search and newest first. Speed up overlap checks and preserve the full batch and counts.
- [x] Add a local controller check, fix TV gallery navigation and improve primary button contrast. Physical verification remains open below.

### 0.28 · Recover verified Steam dates

- [x] Exclude the Jackbox launcher before checking for overlapping game time in both daily reports and process logs.
- [x] For a single date matching Steam's last play, offer a separate preview if the log is less than a minute above the unchanged lifetime reading. Show both durations, keep the default strict and recheck at confirmation. Keep larger conflicts, other dates and Replay discrepancies out.
- [x] Verified the [0.28.0 downloads](https://github.com/daredoole/GameLedger/releases/tag/v0.28.0) and [published demo](https://github.com/daredoole/GameLedger/actions/runs/49386486453). Replayed the collector offline, checked Steam duration review with a synthetic player on the installed panel in Firefox and compared both player histories before and after the update. Lifetime totals and measured days matched.

### 0.27 · Explain and reconcile play time

- [x] Build annual Wrapped, rankings and records from measured game time. Compare the same calendar dates, keep five-minute streaks and recalculate old records without sending spurious notifications.
- [x] Filter recognized software and media. Count simultaneous game sessions once, identify streaming overlap and group matching store copies for rankings. Preserve source data, lifetime totals and household screen time.
- [x] Explain the numbers in **Data accuracy**. Show imported time, estimates, undated totals, missing durations, excluded apps, overlapping days and unusually long days.
- [x] Expand the imported days for one game and platform under Play history. Show the exact total, most recent dates first and a keyboard-accessible way to reveal earlier days. Keep estimates and timed sessions separate.
- [x] Verified the [released demo](https://github.com/daredoole/GameLedger/actions/runs/49375207381) and installed 0.27.0 against a pre-update export. Historical years, per-game dates and lifetime totals agreed. Checked the served UI in Firefox at six widths in four languages.

### 0.26 · Explore imported history

- [x] Show measured PC time and dates in Insights. Link to the tracked range and make imported days searchable in the timeline without creating sessions.
- [x] Jump to older months and years in Monthly story and Wrapped. Use the selected year for genres and session hours and the selected end date for the play calendar.
- [x] Include short measured days and aggregate imported time without rounding each row. Test historical filters and keep lifetime totals intact.
- [x] Protect TV mode against controller buttons held during entry. Physical controller and account verification remain open below.

### 0.25 · Fill gaps from Steam and Epic on PC

[Released 0.25.0](https://github.com/daredoole/GameLedger/releases/tag/v0.25.0) and [verified the public demo](https://github.com/daredoole/GameLedger/actions/runs/49353778693) on December 14, 2026.

- [x] Provide one offline collector for Windows, Linux and macOS, including copied folders and the existing Steam and Epic exports. Keep private paths and raw data on the computer. Read only direct pairs from extended Steam archives and exclude conflicting reports.
- [x] Preview missing dates per game, separate measured play from estimates, skip existing history and leave lifetime totals intact. Recheck the selection before saving.
- [x] Verify duplicate uploads, overlapping replays, midnight, utilities, library mismatches, backups and estimate replacement. Then resume the hardware and account checks below.

The headings below describe release candidates. Check off individual changes as they pass verification.

### 0.19 · Explore Insights and personalize Home

[Released 0.19.0](https://github.com/daredoole/GameLedger/releases/tag/v0.19.0) and [verified the public demo](https://github.com/daredoole/GameLedger/actions/runs/49171945314) on December 13, 2026.

- [x] Open the games behind a day, week, month or selection of bars. Keep platform, date and estimate filters consistent. Show sessions separately from estimates.
- [x] Link calendar dates to the same breakdown. Support mouse, touch, keyboard, fullscreen and existing zoom controls.
- [x] Connect cursors across related charts and support adjustable chart sizes. Check resize and motion preferences.
- [x] Review artwork, typography, controls, loading and empty states across all five views. Include Firefox widths 320, 390, 768, 1440, 1920 and 2560 in release review.

- [x] Show the last session and a reminder on Recently played. Keep journal text inside game details, where the latest entry appears beside the reminder.
- [x] Add a playable anniversary from dated history. Omit it when there is no evidence.
- [x] Show the median session length and the distribution of start times over 90 days. Filter recommendations by morning, afternoon, evening or night, time available, genre and mood. Show the sample size per game.

### 0.20 · Monthly Wrapped and personal showcase

[Released 0.20.0](https://github.com/daredoole/GameLedger/releases/tag/v0.20.0) and [verified the public demo](https://github.com/daredoole/GameLedger/actions/runs/49174043885) on December 13, 2026.

- [x] Turn the existing Monthly story into a short Wrapped sequence. Use the selected month and its previous month, explain estimates and keep the current goal editor and recap accessible. Include sparse months, touch, keyboard and reduced motion in testing.
- [x] Let the viewer choose a game, an earned achievement and a personal record to feature in a personal showcase. Keep it private by default.

### 0.21 · Sessions

[Released 0.21.0](https://github.com/daredoole/GameLedger/releases/tag/v0.21.0) and [verified the public demo](https://github.com/daredoole/GameLedger/actions/runs/49180745249) on December 13, 2026. That release includes the preview. Saving and undo follow in the next release.

- [x] Add session details with dated unlocks, private notes and a screenshot. Compare games, platforms and date ranges independently in Insights.
- [x] Flag overlaps and possible idle time without editing records. Show the source of dated play and explain the exclusion of undated hours.
- [x] Document the accounting rules for a correction preview. Verify the daily minimum set by platform data and both daylight saving changes with synthetic sessions.
- [x] Build the read-only preview for a closed session. Show the original and proposed duration, affected days, platform evidence and resulting totals.
- [x] Store corrections separately, add undo, and verify totals across consumers before enabling edits.

#### How a correction should work

Start with shortening the end of one closed session. Keep the original start, source, device and game. A flag alone must never change time. Use the selected player's store and Home Assistant time zone. Count elapsed seconds up to each local midnight, even when the clock changes.

Compare daily totals for the same game and platform. Recalculate all sessions on each affected day, then take the larger of the session sum and the independent daily record. Leave estimates and undated lifetime hours separate. For a two-hour session shortened to one hour with no other sessions that day, the preview should show these results.

| Independent daily record | Before | After | Time removed from day |
| --- | --- | --- | --- |
| None | 2 h | 1 h | 1 h |
| 1 h 30 min | 2 h | 1 h 30 min | 30 min |
| 2 h 30 min | 2 h 30 min | 2 h 30 min | 0 min |

If the daily record wins, show why the total differs from the session duration. Never subtract the same overlap from two games. The slider only previews. Saving requires a separate confirmation. Undo restores the original record after a restart or a JSON restore. Reject stale revisions, check player permissions and recheck the source session before applying a change. Test exports, restore, calendar entries, summaries, records, goals and Wrapped against the same effective intervals.

### 0.22 · Achievement hunting

- [x] Pin objectives by platform copy, prioritize a hunting plan and jump to the objective from Home. Hide locked names, descriptions and icons in game details and exclude locked results from search.
- [x] Show completion over time and an artwork gallery of rare unlocks with a 1% filter. Count undated achievements in the ring only. Refresh older pins from the full achievement list when opening a game.

### 0.23 · Home Assistant

- [x] Prototype artwork lighting, audio and display presets in a simulated Game room. Keep the controls temporary and send no device commands.
- [x] Add a wall display following live play or a selected session, a recap with dated unlocks and an energy estimate using editable power and price. Keep dedicated meter readings separate.
- [x] Test dedicated meter reports with simulated Home Assistant events, including direct switches, overlapping starts, invalid units and resets that recover before play ends.
- [x] Exercise lighting snapshots and source-only receiver recovery with the Home Assistant scene engine and simulated hardware. Verify overlapping players, offline devices, unsupported inputs, manual changes, a delayed receiver and unchanged volume. Keep the prototype in the test suite.
- [x] Test delayed acknowledgements in both directions. Keep lighting changes conditional on the current player, lamp and receiver states throughout a handoff. Leave ambiguous cases for manual recovery.
- [ ] Before offering device controls, verify the existing opt-in scene and meter blueprints on test hardware. Check overlapping play, unavailable devices, meter resets and returning the room to its prior state.

### TV mode

- [x] Add a local controller check to Home. Show each controller’s D-pad, A and B buttons, stick position and navigation threshold. Check held inputs, disconnects and returning to TV mode with simulated input in Chromium and Firefox.
- [x] Test the D-pad and left stick with multiple controllers, held directions, stick drift, dialogs and tab switching in browser tests.
- [x] Check TV navigation across the Library grid, compact covers, short rows, list view and an empty platform. Simulate controller input across a loading boundary in a 10,000-game library.
- [x] Check a quick switch away and back between controller polls in Firefox and Chromium. Wait for release before accepting Confirm or Back so the first input cannot open or dismiss a dialog.
- [x] Check buttons already held when entering TV mode. Confirm and Back must wait for release. Verify with simulated input in Firefox and Chromium, including the first fresh press.
- [x] Check the connected controller at rest. The left stick stayed below the navigation threshold throughout a 15-second sample. Firefox did not expose a controller to the page during that check.
- [x] Reproduce a held confirmation opening a game when a second controller connects. Wait for neutral input after connecting or disconnecting a controller. Retest fresh presses and dialog navigation in Firefox and Chromium with simulated input.
- [x] Check TV mode in annual and monthly Wrapped and the screenshot viewer with simulated controller input. Change slides or screenshots without moving keyboard focus and return to the parent dialog with Back.
- [ ] Repeat on a physical controller in the Home Assistant panel. Check long lists, drift at rest, a second connected controller and switching away from the page while holding a button.

### Steam Replay history

- [x] Check the lifetime date and streak fields against public Steam Replay data. Show year-by-year streaks in Insights and first-play dates and best single-year runs on individual Steam games. Keep other copies separate. Cover missing fields, leap days, cached older years, unavailable Replays and local time zone boundaries.
- [x] Verified the [0.23.0 release](https://github.com/daredoole/GameLedger/releases/tag/v0.23.0), [published demo](https://github.com/daredoole/GameLedger/actions/runs/49318996429) and installed panel. The scheduled Steam sync populated the available Replay years and individual game milestones. Sampled sessions, tracked days, play time and records were unchanged. No new record event fired.

### Verify imported sessions

- [x] Speed up overlap checks for large Steam and Playnite imports. Compare against the original full scan with nested sessions, touching boundaries, duplicates and out-of-order rows. Check a synthetic batch of 5,000 sessions against 10,000 existing sessions.
- [x] Preview exact durations and local start times for the first ten eligible Steam or Playnite sessions. Check the total across the whole batch, skip overlaps and confirm that cancelling leaves history alone.
- [x] Test a Playnite stop between PC polls and a delayed stop after switching games. With sample data, verify that GameActivity skips recorded play across time zones, repeated previews agree and importing once leaves nothing new to add.
- [x] Recheck the player and every eligible session when confirming a Steam or Playnite import. Test a library sync after preview, a change outside the first ten rows, a player switch and a failed write halfway through a batch.
- [x] Show Home Assistant’s local date first in Steam and Playnite previews. Check a device across midnight, repeated hours, a missing or unsupported home zone and a 320-pixel screen with synthetic sessions.
- [x] Delay a file read, close Settings and switch players before it finishes. Check that Steam, GameActivity and PC history files never reach a different player’s preview.
- [x] Explain why GameActivity records were skipped on the device. Use the same five-record sample for browser and Home Assistant tests. Cover cancellation, identical previews, one confirmed import, a repeat with nothing new and unchanged lifetime totals.
- [x] Review sessions beyond the first ten before importing Steam or Playnite history. Verify local search, newest first, the full import count, cancellation and changed data outside the first page. Keep the real Windows test open below.
- [ ] On Windows, compare a completed GameActivity session with the game, date, time zone and duration in the preview. Cancel and repeat to verify the same result, then import into a test library. Preview the same file again and check that nothing new is offered.

### Before 1.0

- [x] Verify the published installation page after a separate documentation update. Checked the [Marketplace link update](https://github.com/daredoole/GameLedger/actions/runs/49326976076) alongside the signed 0.23.0 package, public demo and installed Games panel. The [release checklist](../CONTRIBUTING.md#checking-an-intentionally-updated-landing-page) covers this case.
- [ ] Check Windows Playnite and GameActivity, PlayStation and GOG on real accounts. Verify Nintendo reports before using them. Follow up on Marketplace catalog listing and real controller and meter tests.
- [ ] Keep full coverage, keyboard checks, responsive screenshots, translations, release package checks and live demo verification.

## Design direction

The current game's landscape stays the visual anchor. Use its colours for a soft edge light. Keep the platform palette and text contrast independent of cover art. Midnight #08090d, graphite #14161c, elevated #1b1e26, white #f4f5fa, muted #b6bbcb and link blue #84b9f3 are the starting dark theme. Honor the existing theme controls. Use the system sans family with tight, bold titles and tabular numerals for comparable times.

Desktop layout

    [Home   Library   Insights   Achievements   Friends]     [Platform]
    [Current game and primary action                landscape artwork]
    [Weekly play with a seven-day chart] [What changed] [Next target]
    [Recently played                                      covers ...]
    [Recommendations, rediscoveries and friends                     ]

On phones keep the fixed navigation, short captions, one main action per row and bottom sheets. A pile of equal-size status tiles would bury the game. Use a single editorial weekly strip and let the artwork carry the rest. Respect reduced motion, touch, keyboard and screen readers.

## 0.16 · Interaction and performance

- [x] Preserve view positions, animate navigation and selection, add cover depth and art-derived ambient colour.
- [x] Make game transitions cinematic, support horizontal swipes and compact phone sheets. Respect reduced motion.
- [x] Add pinch zoom, animated charts, changing numbers, progress feedback and interactive tooltips.
- [x] Add skeleton loading, progressive images, cache/fallback handling and visible-first rendering.
- [x] Verify phone widths, tablet, desktop, keyboard, controller and a 10,000-game library. Capture regression screenshots.

## 0.17 · Home and game details

- [x] Personalize the hero. Show weekly comparisons, habit insights, quick launch, progress, rediscoveries, near completions and friend activity. Support reordering and hiding sections.
- [x] Expand game pages with artwork, gallery, official trailers and DLC where supplied, store links, ownership and interactive lifetime history.
- [x] Add a dated gaming journal, personal review, related library titles, milestones, achievement targets and friend rankings. Keep existing notes, prices, ratings and cost per hour.

## 0.18 · Library

- [x] Sync personal shelves, pins and preferences across devices per user and player, retain local fallback and support backup and restore.
- [x] Allow explicit separation and grouping of editions without altering source IDs or history.
- [x] Add saved searches and automatic collections, density control, custom covers and a random picker.
- [x] Build a backlog board with drag and drop plus keyboard and touch alternatives.

## 0.19 · Achievements and social

- [x] Browse and search all dated unlocks with pagination. Include rarity, tier styling, unlock celebrations and shareable achievement cards.
- [x] Add a personal showcase, progress towards monthly challenges, optional levels, hunting guidance and friend comparisons.

## 0.20 · Analytics

- [x] Search the full gaming timeline across sessions and achievement history. Keep provenance and distinguish tracked and estimated time.
- [x] Show changes in genres, platform share, playing habits, backlog, value, session patterns, matched year-to-date, gaming milestones and a monthly story.

## 0.21 · Home Assistant

- [x] Add per-game scenes and optional room controls, speaker announcements, phone and Discord reporting examples. Test without sending messages or changing live devices.
- [x] Provide a living-room display and household overview, measured energy and cost per session, and a calendar combining play, known releases and personal goals.

## 1.0 · Readiness

- [x] Show source health, retry and conflict handling, image recovery and data origin. Include personal settings in a portable backup.
- [ ] Verify Playnite on Windows, PlayStation and GOG with actual accounts. Keep preview labels until verified. Validate Marketplace catalog listing and deployment when publishing.
- [x] Keep Python and browser coverage at 100%. Run lint, typing, generated bundle checks, translations, complete suites, responsive screenshots and Firefox review before release.

## 0.16.0 validation

- 636 Python tests and 259 Chromium tests in the final run passed with 100% coverage. Lint, type checking, generated bundle verification, documentation screenshots and site builds passed.
- Firefox review covered Home, Library, the backlog board, Achievements and the monthly story on desktop, tablet and phone layouts. Browser tests include accessibility checks and a 10,000-game library.
- Saved filters act as dynamic collections. Backlog age starts at first sync. Year comparisons use tracked time. The calendar includes unambiguous store release dates. Each level represents 25 dated unlocks.

Two of the browser regression tests cover recovering from failed settings reads and writes. On a failed read, GameLedger keeps changes in the browser and reads the account again before retrying sync.

## 0.17.0 · Monthly goals and keyboard navigation

- [x] [Publish 0.16.0](https://github.com/daredoole/GameLedger/releases/tag/v0.16.0) and [deploy Pages](https://github.com/daredoole/GameLedger/actions/runs/49012092657). Verified signed provenance, all 50 packaged files, both HTML pages, the demo bundle and achievement history. Firefox loaded the public demo at desktop and phone widths.
- [x] Make those comparisons repeatable in the [release checklist](../CONTRIBUTING.md#releasing). Include failure cases for duplicate files, outdated bundles and incomplete history.
- [x] Align the goal date with the selected month in Monthly story. Tested keyboard entry across New Year, narrow layouts down to 320 pixels and English and German views in Firefox. The current month defaults to today and other months start on the first.
- [x] Keep weekly chart tooltips visible when moving keyboard focus immediately after closing game details. Verify both event orders.
- [x] Let people complete and reopen dated goals in Monthly story. Show progress by month, support keyboard controls and keep older goals open until checked. Verified completion after clearing local storage and reloading simulated account settings.
- [ ] Confirm the [Marketplace catalog listing](https://github.com/hacs/default/pull/16129) after maintainer review. Still open on December 14, 2026. Home Assistant validation and the default listing are separate checks.

## 0.18.0 · Insights and account sync

- [x] [Publish 0.17.0](https://github.com/daredoole/GameLedger/releases/tag/v0.17.0) and [deploy the demo](https://github.com/daredoole/GameLedger/actions/runs/49030956134).
- [x] Use the open space beside the Insights date controls for a running total and previous-period comparison. Keep the daily breakdown below. Support single-day and empty selections, keyboard navigation and phone layouts.
- [x] Protect journals, goals and library settings when another device edits the same account. Check versions at save time, retain unsent edits and let the viewer resolve conflicts.

## Local verification after 0.18.0

- Firefox demo review covered Home, Library, Insights, Achievements and Friends at 320, 390, 768, 1440, 1920 and 2560 pixels. All 30 layouts fit the viewport horizontally. Review the same widths before release when changes affect navigation or the shared layout.
- Select bars by mouse, keyboard or touch. Drag at the default scale to combine bars. Zoom to pan. A calendar selection and each play-time selection keep their dates through resizing. Applying dates changes the report.
- A reminder belongs to a specific game and platform. The journal excerpt stays on the game page. Home only displays reminders entered for the copy last played.
- Time-of-day controls appear after three recorded sessions in the last 90 calendar days. The local start time determines the group. A group with only one sample shows its count. The unfiltered time budget still uses all loaded sessions.

## 0.22.0 validation

- [x] Verify the signed release ZIP, published demo and installed panel against the same tag. Check the loaded integration, history and correction previews without saving changes.
- [x] Check the public demo in Firefox and run session, achievement, room, player, showcase and Wrapped browser tests against the served panel with fictional data.

## Verification and limitations

- Local browser tests use fictional player records and simulated Home Assistant messages. Physical controller behaviour, actual account data and real energy meters still need device checks.
- The panel checks the last confirmed revision per player and viewer. Conflicting copies require an explicit choice. Settings are still a single record, so download a backup before replacing either copy. Older open tabs need a refresh to use the new write check.
- The source status view uses the existing sync jobs. Retrying starts the existing sync action and clears failed cover URLs. Edition matching is a local display choice. It never deletes or merges the original session records.
- Energy reports measure a dedicated meter difference with a fixed user-provided rate. The automation requires a matching session end and stops waiting on a restart.
