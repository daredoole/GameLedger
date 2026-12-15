"""The ledger: runs each source's sync jobs on a schedule and keeps the store current."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
import json
import logging
import time
from typing import Any, TypeVar

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util

from . import records
from .api import (
    ApiError,
    AuthError,
    EpicClient,
    GogClient,
    NeedsAction,
    NintendoClient,
    PcClient,
    PsnClient,
    ReplayMismatch,
    RetroClient,
    SteamClient,
    WallhavenClient,
    XboxClient,
)
from .const import (
    ACHIEVEMENT_UNLOCKED,
    DOMAIN,
    EPIC,
    GOAL_REACHED,
    GOG,
    GOG_PRIVACY_URL,
    MAX_UNLOCK_EVENTS,
    NINTENDO,
    NINTENDO_URL,
    PC,
    PSN,
    PSN_PRIVACY_URL,
    RETRO,
    SESSION_ENDED,
    SOURCE_NAMES,
    STEAM,
    STEAM_PRIVACY_URL,
    TIME_ANSWERED,
    TIME_REQUESTED,
    XBOX,
    XBOX_URL,
    event_signal,
)
from .entity import platform_device
from .importers import NINTENDO_HISTORY
from .parsers import steam_device
from .playnite import PLAYNITE_GAP, game_id as playnite_game_id
from .store import Store, now

_LOGGER = logging.getLogger(__name__)
T = TypeVar("T")

STEAM_AWAY_STATES = (3, 4)  # Away, Snooze: Steam saw no input
REPLAY_FIRST_YEAR = 2022
ISSUE_URLS = {
    "steam_private": STEAM_PRIVACY_URL,
    "steam_library_private": STEAM_PRIVACY_URL,
    "steam_friends_private": STEAM_PRIVACY_URL,
    "psn_private": PSN_PRIVACY_URL,
    "gog_private": GOG_PRIVACY_URL,
    "xbox_missing": XBOX_URL,
    "xbox_signed_out": XBOX_URL,
    "nintendo_missing": NINTENDO_URL,
    "nintendo_player": NINTENDO_URL,
}
PC_POLL = 60
RETRO_POLL = 120  # rich presence updates about every two minutes while a game runs
DEVICE_IN_USE = ("on", "playing", "paused")  # device entity states that mean it is being played on
RETRO_LIVE = 300  # a presence update this recent means the game is still being played
NINTENDO_POLL = 300
RECORDS_EVERY = 600  # seconds between looks for new records and milestones
RECORDS_WARM_UP = 86400  # at most this long after the first look, records wait for the first history
NINTENDO_GAP = 900  # no growth for this long ends the session; Nintendo's count can lag a report
DETAILS_TTL = 7 * 86400  # store pages rarely change
NEWS_TTL = 6 * 3600
UNLOCKS_TTL = 3600
BACKGROUND_TTL = 3600  # an equipped background changes rarely
SHOP_TTL = 7 * 86400
WALLPAPER_TTL = 86400
SHOP_GAMES = 30  # the most played Steam games whose Points Shop backgrounds are offered
FRIEND_LIBRARY_AGE = 86400


@dataclass
class Job:
    """One recurring sync."""

    name: str
    interval: int
    run: Callable[[], Awaitable[Any]]
    status: dict[str, Any] = field(default_factory=dict)
    due: float = 0.0


class Ledger:
    """Schedules source syncs and owns idle detection and source state."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        store: Store,
        steam: SteamClient | None = None,
        xbox: XboxClient | None = None,
        epic: EpicClient | None = None,
        psn: PsnClient | None = None,
        nintendo: NintendoClient | None = None,
        gog: GogClient | None = None,
        retro: RetroClient | None = None,
        pc: PcClient | None = None,
        idle_minutes: int = 10,
        friends: bool = True,
        devices: list[str] | None = None,
    ) -> None:
        """Clients are None for sources that are not set up."""
        self.hass, self.entry, self.store = hass, entry, store
        self.steam, self.xbox, self.epic, self.psn, self.nintendo, self.gog = steam, xbox, epic, psn, nintendo, gog
        self.retro = retro
        self.wallhaven: WallhavenClient | None = None  # made on the first wallpaper search
        self.pc = pc
        self.idle_after = idle_minutes * 60
        self.devices = devices or []
        self._pc_lock = asyncio.Lock()
        self.playnite_now: dict[str, Any] | None = None  # the game Playnite last reported as playing
        self.idle_state: dict[str, Any] = {}
        self.idle_minutes: dict[str, float] = {}
        self.lock = asyncio.Lock()
        self.reauth_requested = False
        self.nintendo_playing: dict[str, Any] | None = None
        self._records_at = 0
        self.closed = False
        self.jobs: dict[str, Job] = {}
        if steam:
            self._add("steam_presence", 60, self.steam_presence)
            self._add("steam_library", 900, self.steam_library)
            self._add("steam_achievements", 300, self.steam_achievements)
            self._add("steam_replay", 86400, self.steam_replay)
            if friends:
                self._add("steam_friends", 1800, self.steam_friends)
                self._add("steam_friend_games", 3600, self.steam_friend_games)
        if xbox:
            self._add("xbox_account", 6 * 3600, self.xbox_account)
            self._add("xbox_titles", 1800, self.xbox_titles)
            self._add("xbox_minutes", 3600, self.xbox_minutes)
            self._add("xbox_presence", 240, self.xbox_presence)
            self._add("xbox_achievements", 600, self.xbox_achievements)
            if friends:
                self._add("xbox_friends", 1800, self.xbox_friends)
                self._add("xbox_friend_games", 3600, self.xbox_friend_games)
        if psn:
            self._add("psn_profile", 6 * 3600, self.psn_profile)
            self._add("psn_titles", 1800, self.psn_titles)
            self._add("psn_presence", 120, self.psn_presence)
            self._add("psn_trophies", 900, self.psn_trophies)
            if friends:
                self._add("psn_friends", 1800, self.psn_friends)
                self._add("psn_friend_games", 3600, self.psn_friend_games)
        if epic:
            self._add("epic", 3600, self.epic_sync)
        if nintendo:
            self._add("nintendo", NINTENDO_POLL, self.nintendo_usage)
        if gog:
            self._add("gog", 1800, self.gog_sync)
        if retro:
            self._add("retro_games", 3600, self.retro_games)  # first, so the game being played has a name
            self._add("retro_presence", RETRO_POLL, self.retro_presence)
            self._add("retro_achievements", 900, self.retro_achievements)
        if pc:
            self._add("pc", PC_POLL, self.pc_running)
        self._add("estimates", 1800, self.estimates)
        if steam or xbox or psn or epic:
            self._add("genres", 3600, self.fill_genres)

    def _add(self, name: str, interval: int, run: Callable[[], Awaitable[Any]]) -> None:
        self.jobs[name] = Job(name, interval, run)

    async def db(self, func: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        """Run a store call in the executor."""
        return await self.hass.async_add_executor_job(partial(func, *args, **kwargs))

    @property
    def status(self) -> dict[str, dict[str, Any]]:
        """Per-job status for the panel and diagnostics."""
        return {name: job.status for name, job in self.jobs.items()}

    # ---- scheduling -------------------------------------------------------------
    async def async_tick(self, after: Callable[[], Awaitable[None]] | None = None) -> bool:
        """Run every job that is due, then `after` and the records check; returns whether anything ran."""
        if self.lock.locked() or self.closed:
            return False
        async with self.lock:
            ran = False
            for job in list(self.jobs.values()):
                if self.is_closed():
                    return ran  # unloading: the store is about to close
                if time.time() >= job.due:
                    # A scheduled PC poll and a Playnite report both update the same live session.
                    async with self._pc_lock if job.name == "pc" else nullcontext():
                        await self.run_job(job)
                    ran = True
            if ran:
                if after:
                    await after()
                await self.check_records()
                await self.check_goals()
            return ran

    def is_closed(self) -> bool:
        """Whether the entry is unloading (a method, since it changes while a sync awaits)."""
        return self.closed

    async def async_close(self) -> None:
        """Stop syncing and wait for a sync in progress, so the store can close under no one."""
        self.closed = True
        async with self.lock:
            await self.db(self.store.close)

    def request_sync(self) -> None:
        """Make every job due now."""
        for job in self.jobs.values():
            job.due = 0

    async def run_job(self, job: Job) -> None:
        """Run one job and record its outcome; never raises."""
        job.status["last_try"] = now()
        interval = job.interval
        was_ok = job.status.get("ok")
        try:
            result = await job.run()
        except NeedsAction as err:
            job.status.update(ok=None, error=None, action=err.issue)
            self._raise_issue(err.issue)
            interval = max(interval, 3600)  # a setting the owner must change will not fix itself soon
        except AuthError as err:
            job.status.update(ok=False, error=str(err), action="reauth")
            interval = max(interval, 3600)
            if not self.reauth_requested:
                self.reauth_requested = True
                self.entry.async_start_reauth(self.hass)
        except ApiError as err:
            job.status.update(ok=False, error=str(err), action=None)
            _LOGGER.debug("%s: %s", job.name, err)
        except Exception:  # keep the schedule alive
            job.status.update(ok=False, error="unexpected error", action=None)
            _LOGGER.exception("GameLedger %s failed", job.name)
        else:
            job.status.update(ok=True, last_ok=now(), error=None, action=None, result=result)
        if was_ok is not False and job.status["ok"] is False:
            _LOGGER.info("GameLedger %s is unavailable: %s", job.name, job.status["error"])
        elif was_ok is False and job.status["ok"] is True:
            _LOGGER.info("GameLedger %s is back", job.name)
        if job.name == "xbox_presence":  # poll faster while a game is open
            interval = 120 if job.status.get("result") else interval
        job.due = time.time() + interval

    # ---- events -----------------------------------------------------------------------
    def _fire(self, kind: str, platform: str | None, data: dict[str, Any]) -> None:
        """Fire game_ledger_<kind> with the platform's device (None: the overall one) for device triggers."""
        device = platform_device(self.hass, self.entry.entry_id, platform)
        payload: dict[str, Any] = {"entry_id": self.entry.entry_id}
        if platform:
            payload |= {"platform": platform, "platform_name": SOURCE_NAMES[platform]}
        payload |= data
        if device:
            payload["device_id"] = device.id
        self.hass.bus.async_fire(f"{DOMAIN}_{kind}", payload)
        async_dispatcher_send(self.hass, event_signal(self.entry.entry_id), kind, payload)

    async def request_time(self, minutes: int) -> dict[str, Any]:
        """Ask for more time today; fires time_requested for a new request. The answer has no id in it."""
        request = await self.db(self.store.request_time, minutes)
        if request.pop("new"):
            status = await self.db(self.store.screen_time_status)
            self._fire(
                TIME_REQUESTED,
                None,
                {
                    "request_id": request["id"],
                    "player": self.entry.title,
                    "minutes": minutes,
                    "today": status["today"],
                    "today_limit": status["today_limit"],
                },
            )
        return {k: request[k] for k in ("minutes", "at", "status")}

    async def answer_time(self, request_id: str, approve: bool, minutes: int | None = None) -> dict[str, Any] | None:
        """Approve or decline the pending request; fires time_answered."""
        answer = await self.db(self.store.answer_time, request_id, approve, minutes)
        if answer:
            self._fire(
                TIME_ANSWERED,
                None,
                {"player": self.entry.title, "approved": approve, "minutes": answer["minutes"] if approve else 0},
            )
        return answer

    async def check_records(self) -> int:
        """Fire record_broken and milestone_reached for what changed since the last check; returns events fired.

        The first check only remembers where things stand, so years of history do not arrive as events.
        """
        ts = now()
        if ts - self._records_at < RECORDS_EVERY:
            return 0
        self._records_at = ts
        found = await self.db(records.compute, self.store)
        seen = await self.db(self.store.meta, "records")
        # Rebaseline legacy bests quietly once. Retain lifetime milestone high-water marks.
        if seen and not seen.get("measured_only"):
            seen = {**seen, "records": found["records"]}
        events = records.changes(seen, found) if seen and await self._settled(seen, ts) else []
        for kind, data in events:
            self._fire(kind, None, data)
        merged = records.merge(seen, found) if seen else found
        await self.db(
            self.store.set_meta, "records", {**merged, "measured_only": True, "since": (seen or {}).get("since", ts)}
        )
        return len(events)

    async def check_goals(self) -> int:
        """Fire goal_reached once per goal and period (week or year) when its target is met."""
        status = await self.db(self.store.current_goals)
        reached: dict[str, str] = await self.db(self.store.meta, "goals_reached", {}) or {}
        fired = 0
        for key, goal in status.items():
            if goal["progress"] != 100 or reached.get(key) == goal["period"]:
                continue
            reached[key] = goal["period"]
            self._fire(GOAL_REACHED, None, {"goal": key, **{k: goal[k] for k in ("target", "current", "period")}})
            fired += 1
        if fired:
            await self.db(self.store.set_meta, "goals_reached", reached)
        return fired

    async def _settled(self, seen: dict[str, Any], ts: int) -> bool:
        """Whether the first history has arrived: until then, records and levels only move the baseline.

        Every job has succeeded once (or waits on the user) and no played game awaits its first
        achievement load; after RECORDS_WARM_UP, a source that keeps failing no longer holds events back.
        """
        if ts - seen.get("since", ts) >= RECORDS_WARM_UP:
            return True
        if any(not (job.status.get("last_ok") or job.status.get("action")) for job in self.jobs.values()):
            return False
        return not await self.db(self.store.pending_achievement_loads)

    def _fire_sessions(self, changes: list[tuple[str, dict[str, Any]]]) -> None:
        for index, (kind, row) in enumerate(changes):
            data = {
                "game_id": row["game_id"],
                "game": row["name"],
                "started_at": _iso(row["start"]),
                "played_on": row.get("device"),
            }
            if kind == SESSION_ENDED:
                data |= {"ended_at": _iso(row["end"]), "minutes": round((row["end"] - row["start"]) / 60)}
            elif index:
                # A single presence poll can end one game and start another before
                # automations have finished processing the first event.
                data["previous_started_at"] = _iso(changes[index - 1][1]["start"])
            self._fire(kind, row["platform"], data)

    def device_in_use(self) -> str | None:
        """The name of the first chosen device entity that is in use (a Steam Deck, a streaming client)."""
        for entity_id in self.devices:
            state = self.hass.states.get(entity_id)
            if state and state.state in DEVICE_IN_USE:
                return state.name
        return None

    async def _presence(
        self,
        platform: str,
        game_id: str | None,
        name: str | None,
        ts: int,
        max_gap: int,
        device: str | None = None,
    ) -> None:
        """Session bookkeeping; a device entity in use names the device before what the platform reports."""
        device = (self.device_in_use() or device) if game_id else None
        self._fire_sessions(await self.db(self.store.presence, platform, game_id, name, ts, max_gap, device))

    async def _put_achievements(self, platform: str, game_id: str, items: list[dict[str, Any]]) -> None:
        for item in (await self.db(self.store.put_achievements, platform, game_id, items))[:MAX_UNLOCK_EVENTS]:
            data = {
                "game_id": game_id,
                "game": item["game"],
                "achievement": item.get("name"),
                "description": item.get("description"),
                "icon": item.get("icon"),
                "rarity": item.get("rarity"),
                "score": item.get("score"),
                "tier": item.get("tier"),
                "unlocked_at": _iso(item["unlocked_at"]) if item.get("unlocked_at") else None,
            }
            self._fire(ACHIEVEMENT_UNLOCKED, platform, data)

    def _raise_issue(self, issue: str) -> None:
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=issue,
            learn_more_url=ISSUE_URLS.get(issue),
        )

    def _clear_issue(self, issue: str) -> None:
        ir.async_delete_issue(self.hass, DOMAIN, issue)

    # ---- Steam --------------------------------------------------------------------
    async def steam_presence(self) -> str | None:
        """Steam presence; time Away/Snooze while "in game" is idle, not play.

        A crashed game whose launcher or Proton helpers linger keeps Steam (and its
        playtime counter) running for hours with no input; that is not counted.
        """
        assert self.steam
        player = await self.steam.player()
        await self.db(self.store.set_profile, STEAM, player.get("personaname"), player.get("avatarfull"))
        game_id = str(player.get("gameid") or "") or None
        name = player.get("gameextrainfo")
        ts = now()
        away = bool(game_id) and player.get("personastate") in STEAM_AWAY_STATES
        idle = self.idle_state
        if away and idle.get("game_id") == game_id:
            if ts - idle["since"] >= self.idle_after:
                elapsed = ts - (idle["since"] if not idle.get("counted") else idle["last"])
                idle["counted"] = True
                assert game_id  # away only counts while a game is running
                self.idle_minutes[game_id] = self.idle_minutes.get(game_id, 0) + elapsed / 60
            idle["last"] = ts
        elif away:
            self.idle_state = idle = {"game_id": game_id, "name": name, "since": ts, "last": ts}
        else:
            self.idle_state = idle = {}
        if idle.get("counted"):
            await self.db(self.store.set_meta, "steam_idle", {"game_id": game_id, "name": name, "since": idle["since"]})
            self._fire_sessions(await self.db(self.store.end_session, STEAM, idle["since"]))
            return None
        await self.db(self.store.set_meta, "steam_idle", None)
        await self._presence(STEAM, game_id, name, ts, 300, steam_device(player.get("personastateflags")))
        return name

    async def steam_library(self) -> int:
        """Owned games, lifetime totals and current store art."""
        assert self.steam
        games = await self.steam.owned()
        self._clear_issue("steam_library_private")
        assets: dict[str, dict[str, str]] = await self.db(self.store.meta, "steam_assets", {})
        stale = time.time() - (await self.db(self.store.meta, "steam_assets_at", 0)) > 86400
        if stale or any(g["game_id"] not in assets for g in games):
            try:
                assets = await self.steam.assets([g["game_id"] for g in games])
            except ApiError as err:
                _LOGGER.debug("Steam art: %s", err)
            else:
                await self.db(self.store.set_meta, "steam_assets", assets)
                await self.db(self.store.set_meta, "steam_assets_at", int(time.time()))
        self.idle_minutes = await self.db(self.store.apply_steam_owned, games, assets, now(), self.idle_minutes)
        return len(games)

    async def steam_achievements(self, limit: int = 30) -> int:
        """Achievements for played games whose playtime changed (or weekly)."""
        assert self.steam
        done = 0
        for row in await self.db(self.store.steam_achievement_queue, limit):
            appid = row["game_id"]
            try:
                items = await self.steam.achievements(appid)
            except (NeedsAction, AuthError):
                raise
            except ApiError as err:  # one title failing: try it again next week
                _LOGGER.debug("Steam achievements %s: %s", appid, err)
                items = []
            if items:
                await self._put_achievements(STEAM, appid, items)
            else:
                await self.db(self.store.upsert_game, STEAM, appid, ach_synced_at=now(), ach_total=0, ach_unlocked=0)
            await self.db(self.store.upsert_game, STEAM, appid, ach_sig=str(row["minutes_total"]))
            done += 1
        self._clear_issue("steam_private")
        return done

    async def steam_replay(self) -> int:
        """Steam Replay years: finished years once, the latest two refresh daily."""
        assert self.steam
        have = await self.db(self.store.meta, "steam_replay", {})
        this_year = datetime.now(self.store.tz).year
        mismatch = None
        fetched = 0
        for year in range(REPLAY_FIRST_YEAR, this_year + 1):
            cached = have.get(str(year))
            # Recheck legacy years against the connected account before using
            # monthly seconds. A private year can retain its older estimates.
            if cached and cached.get("verified") and year < this_year - 1:
                continue
            try:
                parsed = await self.steam.replay(year)
            except ReplayMismatch as err:
                # Quarantine this reply without blocking other years. Keep the
                # last good response for this owner and report the sync error.
                mismatch = err
                continue
            if parsed is not None:
                have[str(year)] = {**parsed, "verified": True}
                fetched += 1
        await self.db(self.store.save_steam_replay, have)
        if mismatch:
            raise mismatch
        return fetched

    async def steam_friends(self) -> int:
        """Friends with status and the game each is in."""
        assert self.steam
        friends = await self.steam.friends()
        self._clear_issue("steam_friends_private")
        return await self.db(self.store.apply_friends, STEAM, friends, now())

    async def steam_friend_games(self, limit: int = 20) -> int:
        """Friends' libraries, oldest first, refreshed daily."""
        assert self.steam
        done = 0
        for friend_id in await self.db(self.store.friend_games_queue, STEAM, limit, FRIEND_LIBRARY_AGE):
            try:
                games = await self.steam.owned_by(friend_id)
            except AuthError:
                raise
            except ApiError as err:  # one friend failing: try again next run
                _LOGGER.debug("Steam friend library: %s", err)
                continue
            await self.db(self.store.put_friend_games, STEAM, friend_id, games, now())
            done += 1
        return done

    # ---- Xbox -----------------------------------------------------------------------
    async def _xuid(self) -> str:
        xuid = await self.db(self.store.meta, "xbox_xuid")
        if not xuid or not self.xbox or not self.xbox.base:
            await self.xbox_account()
            xuid = await self.db(self.store.meta, "xbox_xuid")
        return str(xuid)

    async def xbox_account(self) -> str:
        """Gamertag, gamerpic and gamerscore."""
        assert self.xbox
        account = await self.xbox.account()
        await self.db(self.store.set_meta, "xbox_xuid", account["xuid"])
        await self.db(self.store.set_profile, XBOX, account["name"], account["avatar"], account["score"])
        return str(account["name"])

    async def xbox_titles(self) -> int:
        """Title history."""
        assert self.xbox
        await self._xuid()
        titles = await self.xbox.titles()
        await self.db(self.store.apply_xbox_titles, titles)
        return len(titles)

    async def xbox_minutes(self) -> int:
        """Lifetime MinutesPlayed: every title once, then titles played in the last 45 days."""
        assert self.xbox
        xuid = await self._xuid()
        full = await self.db(self.store.meta, "xbox_minutes_backfilled") is None
        ids = await self.db(self.store.xbox_minute_ids, 0 if full else now() - 45 * 86400)
        ts, stored = now(), 0
        for i in range(0, len(ids), 50):
            totals = await self.xbox.minutes(xuid, ids[i : i + 50])
            stored += await self.db(self.store.apply_totals, XBOX, totals, ts)
        if full:
            await self.db(self.store.set_meta, "xbox_minutes_backfilled", ts)
        return stored

    async def xbox_presence(self) -> str | None:
        """Foreground title."""
        assert self.xbox
        title_id, name, device = await self.xbox.presence(await self._xuid())
        await self._presence(XBOX, title_id, name, now(), 900, device)
        return name

    async def xbox_achievements(self, limit: int = 12) -> int:
        """Achievements for titles whose unlocked count or gamerscore changed."""
        assert self.xbox
        xuid = await self._xuid()
        done = 0
        for row in await self.db(self.store.xbox_achievement_queue, limit):
            if self.xbox.budget_left() < 20:  # keep room for presence polling
                break
            items = await self.xbox.achievements(xuid, row["game_id"], row["x360"])
            if items:
                await self._put_achievements(XBOX, row["game_id"], items)
            await self.db(self.store.upsert_game, XBOX, row["game_id"], ach_sig=row["sig"], ach_synced_at=now())
            done += 1
        return done

    async def xbox_friends(self) -> int:
        """Friends with presence and gamerscore."""
        assert self.xbox
        return await self.db(self.store.apply_friends, XBOX, await self.xbox.friends(), now())

    async def xbox_friend_games(self, limit: int | None = None) -> int:
        """Friends' title histories, a few per hour to stay inside the hourly budget."""
        assert self.xbox
        done = 0
        batch = limit or self.xbox.friend_batch
        for friend_id in await self.db(self.store.friend_games_queue, XBOX, batch, FRIEND_LIBRARY_AGE):
            if self.xbox.budget_left() < 40:  # presence and the owner's own syncs come first
                break
            await self.db(self.store.put_friend_games, XBOX, friend_id, await self.xbox.titles_of(friend_id), now())
            done += 1
        return done

    # ---- Epic -------------------------------------------------------------------------
    async def epic_sync(self) -> int:
        """Epic library names/art (weekly) and lifetime playtime (every run)."""
        assert self.epic
        library = await self.epic.library()
        await self.db(self.store.set_meta, "epic_catalog_ids", {app: list(ids) for app, ids in library.items()})
        playtime = await self.epic.playtime()
        named = await self.db(self.store.epic_named)
        refresh = time.time() - (await self.db(self.store.meta, "epic_catalog_at", 0)) > 7 * 86400
        skip = set(await self.db(self.store.meta, "epic_not_games", []))
        for app, (namespace, catalog_id) in library.items():
            if not refresh and app in named:
                continue
            try:
                item = await self.epic.catalog(namespace, catalog_id)
            except AuthError:
                raise
            except ApiError as err:
                _LOGGER.debug("Epic catalog %s: %s", app, err)
                continue
            if item is None:
                continue
            title, cover, hero, base = item
            if not base:  # DLC and add-ons repeat their base game's playtime
                skip.add(app)
                continue
            skip.discard(app)
            await self.db(
                self.store.upsert_game, EPIC, app, name=title, cover_urls=cover, hero_urls=hero, devices=["PC"]
            )
        await self.db(self.store.set_meta, "epic_not_games", sorted(skip))
        await self.db(self.store.forget_games, EPIC, sorted(skip))
        if refresh:
            await self.db(self.store.set_meta, "epic_catalog_at", int(time.time()))
        totals = {app: seconds // 60 for app, seconds in playtime.items() if app not in skip}
        for app in totals:
            await self.db(self.store.upsert_game, EPIC, app)
        await self.db(self.store.apply_totals, EPIC, totals, now())
        await self.db(self.store.set_profile, EPIC, self.epic.display_name or "Epic Games")
        return len(totals)

    # ---- PlayStation --------------------------------------------------------------------
    async def psn_profile(self) -> str | None:
        """Online ID, avatar and trophy level."""
        assert self.psn
        info = await self.psn.profile()
        await self.db(self.store.set_profile, PSN, info["name"], info["avatar"], info["level"])
        name: str | None = info["name"]
        return name

    # ---- PC games -----------------------------------------------------------------------
    async def pc_running(self) -> str | None:
        """Count play for every game whose entity is on; the first one is now playing."""
        assert self.pc
        games, ts = self.pc.running(), now()
        await self.db(self.store.apply_running, PC, games, ts, 3 * PC_POLL)
        game_id, name = (games[0]["id"], games[0]["name"]) if games else (None, None)
        playnite = self.playnite_now
        if game_id is None and playnite and ts - playnite["at"] < PLAYNITE_GAP:
            game_id, name = playnite_game_id(playnite["id"]), playnite["name"]
        await self._presence(PC, game_id, name, ts, max(3 * PC_POLL, PLAYNITE_GAP if playnite else 0))
        return name

    async def playnite_report(self, payload: dict[str, Any]) -> int:
        """A report from the Playnite add-on: play times, and the game started or stopped."""
        ts = now()
        async with self._pc_lock:
            if payload["event"] == "library":
                return await self.db(self.store.apply_playnite, payload["games"], ts)

            game = payload["game"]
            stopped_id = None
            if payload["event"] == "stopped":
                current = self.playnite_now
                game_id = playnite_game_id(game["id"])
                if not current or playnite_game_id(current["id"]) != game_id:
                    # A delayed stop can still carry new lifetime minutes.
                    return await self.db(self.store.apply_playnite, [game], ts)
                if 0 <= ts - current["at"] < PLAYNITE_GAP:
                    stopped_id = game_id

            stored = await self.db(self.store.apply_playnite, [game], ts, stopped_id)
            self.playnite_now = {**game, "at": ts} if payload["event"] == "playing" else None
            await self.run_job(self.jobs["pc"])  # the webhook exists only with the PC games account
            return stored

    # ---- GOG ----------------------------------------------------------------------------
    async def gog_sync(self) -> int:
        """Every GOG game with its lifetime play time, last session and unlocked achievements."""
        assert self.gog
        titles = await self.gog.games()
        self._clear_issue("gog_private")
        stored = await self.db(self.store.apply_titles, GOG, titles, now())
        token = self.gog.token
        await self.db(self.store.set_profile, GOG, token.get("username") or "GOG", token.get("avatar"))
        return stored

    # ---- RetroAchievements -------------------------------------------------------------
    async def retro_presence(self) -> str | None:
        """Profile and points; a rich presence update in the last few minutes means that game is being played."""
        assert self.retro
        profile = await self.retro.profile()
        await self.db(self.store.set_profile, RETRO, profile["name"], profile["avatar"], profile["points"])
        ts = now()
        live = profile["game_id"] and profile["presence_at"] and ts - profile["presence_at"] < RETRO_LIVE
        game_id = profile["game_id"] if live else None
        name = (await self.db(self.store.game_name, RETRO, game_id) or f"Game {game_id}") if game_id else None
        games = [{"id": game_id, "name": name}] if game_id else []
        await self.db(self.store.apply_running, RETRO, games, ts, 3 * RETRO_POLL, None)
        await self._presence(RETRO, game_id, name, ts, RETRO_LIVE)
        return name

    async def retro_games(self) -> int:
        """Every game with achievements earned, then the recently played ones with when each was last played."""
        assert self.retro
        titles = await self.retro.games()
        titles += await self.retro.recent()
        return await self.db(self.store.apply_retro_titles, titles)

    async def retro_achievements(self, limit: int = 10) -> int:
        """Achievements for games played since their last check."""
        assert self.retro
        done = 0
        for row in await self.db(self.store.psn_achievement_queue, limit, RETRO):
            items = await self.retro.achievements(row["game_id"])
            if items:
                await self._put_achievements(RETRO, row["game_id"], items)
            await self.db(self.store.upsert_game, RETRO, row["game_id"], ach_sig=row["sig"], ach_synced_at=now())
            done += 1
        return done

    # ---- Nintendo Switch ----------------------------------------------------------------
    async def nintendo_usage(self) -> str | None:
        """Today's play per game; growth since the last report means that game is being played."""
        assert self.nintendo
        games = await self.nintendo.usage()
        if games is None:
            raise NeedsAction("nintendo_player")
        self._clear_issue("nintendo_player")
        self._clear_issue("nintendo_missing")
        ts = now()
        await self._nintendo_history(ts)
        playing, grew_at = await self.db(self.store.apply_usage, NINTENDO, games, ts, "Switch")
        if playing:
            self.nintendo_playing = playing
        elif ts - grew_at > NINTENDO_GAP:
            self.nintendo_playing = None  # quiet for too long: the session is over
        game = self.nintendo_playing
        game_id, name = (game["id"], game["name"]) if game else (None, None)
        await self._presence(NINTENDO, game_id, name, ts, NINTENDO_GAP)
        return name

    async def _nintendo_history(self, ts: int) -> None:
        """Once: the days before tracking began that Nintendo still has (about a month)."""
        assert self.nintendo
        if await self.db(self.store.meta, "nintendo_history"):
            return
        games = self.nintendo.history()
        if games is None:
            return  # not available yet: try again at the next update
        minutes = await self.db(self.store.import_daily_history, NINTENDO, games, "Switch", ts, NINTENDO_HISTORY)
        await self.db(self.store.set_meta, "nintendo_history", {"at": ts, "minutes": minutes})

    async def psn_titles(self) -> int:
        """Every PS4 and PS5 game with its lifetime play time."""
        assert self.psn
        titles = await self.psn.titles()
        if titles is None:
            raise NeedsAction("psn_private")
        self._clear_issue("psn_private")
        return await self.db(self.store.apply_psn_titles, titles, now())

    async def psn_presence(self) -> str | None:
        """The game being played, if any."""
        assert self.psn
        title_id, name, _online, device = await self.psn.presence()
        await self._presence(PSN, title_id, name, now(), 300, device)
        return name

    async def psn_trophies(self, limit: int = 10) -> int:
        """Trophies for games played since their last check."""
        assert self.psn
        queue = await self.db(self.store.psn_achievement_queue, limit)
        sets: dict[str, list[str]] = await self.db(self.store.meta, "psn_trophy_sets", {})
        missing = [row["game_id"] for row in queue if row["game_id"] not in sets]
        if missing:
            found = await self.psn.trophy_sets(missing)
            sets.update({game_id: list(found.get(game_id) or []) for game_id in missing})
            await self.db(self.store.set_meta, "psn_trophy_sets", sets)
        done = 0
        for row in queue:
            if self.psn.budget_left() < 40:  # presence comes first
                break
            trophy_set = sets.get(row["game_id"]) or []
            if trophy_set:
                items = await self.psn.trophies(*trophy_set)
                if items:
                    await self._put_achievements(PSN, row["game_id"], items)
            await self.db(self.store.upsert_game, PSN, row["game_id"], ach_sig=row["sig"], ach_synced_at=now())
            done += 1
        return done

    async def psn_friends(self) -> int:
        """Friends with status and the game each is in."""
        assert self.psn
        return await self.db(self.store.apply_friends, PSN, await self.psn.friends(), now())

    async def psn_friend_games(self, limit: int = 15) -> int:
        """Friends' game lists with play time, refreshed daily."""
        assert self.psn
        done = 0
        for friend_id in await self.db(self.store.friend_games_queue, PSN, limit, FRIEND_LIBRARY_AGE):
            if self.psn.budget_left() < 60:
                break
            await self.db(self.store.put_friend_games, PSN, friend_id, await self.psn.titles(friend_id), now())
            done += 1
        return done

    # ---- on demand (the panel's game and friend views) --------------------------------
    async def _cached(self, key: str, ttl: int, fetch: Callable[[], Awaitable[Any]]) -> Any:
        """A cached lookup; on failure the stale value (or None) and a retry next time."""
        fresh, value = await self.db(self.store.cached, key, ttl)
        if fresh:
            return value
        try:
            value = await fetch()
        except ApiError as err:
            _LOGGER.debug("%s: %s", key.split(":")[0], err)
            return value
        await self.db(self.store.cache, key, value)
        return value

    async def details(self, platform: str, game_id: str) -> dict[str, Any]:
        """Store facts (release date, studios, genres, screenshots) and news; None where a source has none."""
        news = None
        details = await self.store_details(platform, game_id)
        if platform == STEAM and self.steam:
            steam = self.steam
            news = await self._cached(f"news:{platform}:{game_id}", NEWS_TTL, lambda: steam.news(game_id))
        return {"details": details, "news": news}

    async def store_details(self, platform: str, game_id: str) -> dict[str, Any] | None:
        """Store facts for one game, cached; None where its source has none."""
        details = None
        key = f"{platform}:{game_id}"
        if platform == STEAM and self.steam:
            steam = self.steam
            details = await self._cached("details:" + key, DETAILS_TTL, lambda: steam.details(game_id))
        elif platform == XBOX and self.xbox:
            xbox = self.xbox
            details = await self._cached("details:" + key, DETAILS_TTL, lambda: xbox.details(game_id))
        elif platform == PSN and self.psn:
            psn = self.psn
            details = await self._cached("details:" + key, DETAILS_TTL, lambda: psn.details(game_id))
        elif platform == EPIC and self.epic:
            epic = self.epic
            ids = (await self.db(self.store.meta, "epic_catalog_ids", {})).get(game_id)
            if ids:
                details = await self._cached("details:" + key, DETAILS_TTL, lambda: epic.details(*ids))
        return details

    async def fill_genres(self, limit: int = 5) -> int:
        """Store details (for their genres) of the most played games not looked up yet, a few each hour."""
        platforms = tuple(p for p in (STEAM, XBOX, PSN, EPIC) if getattr(self, p))
        done = 0
        for row in await self.db(self.store.genre_queue, platforms, limit, now() - DETAILS_TTL):
            await self.store_details(row["platform"], row["game_id"])
            await self.db(self.store.cache, f"tried:{row['platform']}:{row['game_id']}", True)
            done += 1
        return done

    async def backgrounds(self, source: str, query: str = "", page: int = 1) -> dict[str, Any]:
        """Backgrounds for the panel: the Steam profile's and its games' Points Shop, or a wallpaper search."""
        if source == "wallhaven":
            if self.wallhaven is None:
                self.wallhaven = WallhavenClient(async_get_clientsession(self.hass))
            wallhaven = self.wallhaven
            key = f"wallhaven:{query.strip().lower()}:{page}"
            found = await self._cached(key, WALLPAPER_TTL, lambda: wallhaven.search(query.strip(), page))
            return found or {"items": [], "pages": 0}
        if not self.steam:
            return {"equipped": None, "shop": []}
        steam = self.steam
        equipped = await self._cached("background:steam", BACKGROUND_TTL, steam.profile_background)
        rows = await self.db(
            self.store.q,
            "SELECT game_id FROM games WHERE platform=? ORDER BY minutes_total DESC LIMIT ?",
            STEAM,
            SHOP_GAMES,
        )
        appids = [r["game_id"] for r in rows if str(r["game_id"]).isdigit()]
        shop = await self._cached(
            "background:shop:" + ",".join(appids), SHOP_TTL, lambda: steam.shop_backgrounds(appids)
        )
        return {"equipped": equipped, "shop": shop or []}

    async def unlocks(self, platform: str, game_id: str, friend_id: str) -> dict[str, int] | None:
        """A friend's unlocks for a game (achievement id to time, 0 when locked); None when hidden or unknown."""
        found: dict[str, int] | None = await self._unlocks(platform, game_id, friend_id)
        return found

    async def _unlocks(self, platform: str, game_id: str, friend_id: str) -> Any:
        key = f"unlocks:{platform}:{friend_id}:{game_id}"
        if platform == STEAM and self.steam:
            steam = self.steam
            return await self._cached(key, UNLOCKS_TTL, lambda: steam.unlocks(friend_id, game_id))
        if platform == XBOX and self.xbox:
            xbox = self.xbox
            row = await self.db(
                self.store.one, "SELECT devices FROM games WHERE platform=? AND game_id=?", XBOX, game_id
            )
            devices = json.loads((row or {}).get("devices") or "[]")
            x360 = bool(devices) and all(d.lower() == "xbox360" for d in devices)
            return await self._cached(key, UNLOCKS_TTL, lambda: xbox.unlocks(friend_id, game_id, x360))
        if platform == PSN and self.psn:
            psn = self.psn
            trophy_set = (await self.db(self.store.meta, "psn_trophy_sets", {})).get(game_id)
            if trophy_set:
                return await self._cached(key, UNLOCKS_TTL, lambda: psn.unlocks(friend_id, *trophy_set))
        return None

    # ---- estimates --------------------------------------------------------------------
    async def estimates(self) -> int:
        """Rebuild pre-tracking estimates."""
        return await self.db(self.store.rebuild_estimates)


def _iso(ts: int) -> str:
    """A UTC timestamp as ISO 8601, for event data that templates can parse."""
    return dt_util.utc_from_timestamp(ts).isoformat()
