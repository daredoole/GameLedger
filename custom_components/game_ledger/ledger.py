"""The ledger: runs each source's sync jobs on a schedule and keeps the store current."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .api import ApiError, AuthError, EpicClient, NeedsAction, SteamClient, XboxClient
from .const import DOMAIN, EPIC, STEAM, STEAM_PRIVACY_URL, XBOX
from .store import Store, now

_LOGGER = logging.getLogger(__name__)

STEAM_AWAY_STATES = (3, 4)  # Away, Snooze: Steam saw no input
REPLAY_FIRST_YEAR = 2022
ISSUE_URLS = {
    "steam_private": STEAM_PRIVACY_URL,
    "steam_library_private": STEAM_PRIVACY_URL,
}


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
        idle_minutes: int = 10,
    ) -> None:
        """Clients are None for sources that are not set up."""
        self.hass, self.entry, self.store = hass, entry, store
        self.steam, self.xbox, self.epic = steam, xbox, epic
        self.idle_after = idle_minutes * 60
        self.idle_state: dict[str, Any] = {}
        self.idle_minutes: dict[str, float] = {}
        self.lock = asyncio.Lock()
        self.reauth_requested = False
        self.jobs: dict[str, Job] = {}
        if steam:
            self._add("steam_presence", 60, self.steam_presence)
            self._add("steam_library", 900, self.steam_library)
            self._add("steam_achievements", 300, self.steam_achievements)
            self._add("steam_replay", 86400, self.steam_replay)
        if xbox:
            self._add("xbox_account", 6 * 3600, self.xbox_account)
            self._add("xbox_titles", 1800, self.xbox_titles)
            self._add("xbox_minutes", 3600, self.xbox_minutes)
            self._add("xbox_presence", 240, self.xbox_presence)
            self._add("xbox_achievements", 600, self.xbox_achievements)
        if epic:
            self._add("epic", 3600, self.epic_sync)
        self._add("estimates", 1800, self.estimates)

    def _add(self, name: str, interval: int, run: Callable[[], Awaitable[Any]]) -> None:
        self.jobs[name] = Job(name, interval, run)

    async def db(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Run a store call in the executor."""
        return await self.hass.async_add_executor_job(partial(func, *args, **kwargs))

    @property
    def status(self) -> dict[str, dict[str, Any]]:
        """Per-job status for the panel and diagnostics."""
        return {name: job.status for name, job in self.jobs.items()}

    # ---- scheduling -------------------------------------------------------------
    async def async_tick(self) -> bool:
        """Run every job that is due; returns whether anything ran."""
        if self.lock.locked():
            return False
        async with self.lock:
            ran = False
            for job in list(self.jobs.values()):
                if time.time() >= job.due:
                    await self.run_job(job)
                    ran = True
            return ran

    def request_sync(self) -> None:
        """Make every job due now."""
        for job in self.jobs.values():
            job.due = 0

    async def run_job(self, job: Job) -> None:
        """Run one job and record its outcome; never raises."""
        job.status["last_try"] = now()
        interval = job.interval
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
        if job.name == "xbox_presence":  # poll faster while a game is open
            interval = 120 if job.status.get("result") else interval
        job.due = time.time() + interval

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
                self.idle_minutes[game_id] = self.idle_minutes.get(game_id, 0) + elapsed / 60  # type: ignore[index]
            idle["last"] = ts
        elif away:
            self.idle_state = idle = {"game_id": game_id, "name": name, "since": ts, "last": ts}
        else:
            self.idle_state = idle = {}
        if idle.get("counted"):
            await self.db(self.store.set_meta, "steam_idle", {"game_id": game_id, "name": name, "since": idle["since"]})
            await self.db(self.store.end_session, STEAM, idle["since"])
            return None
        await self.db(self.store.set_meta, "steam_idle", None)
        await self.db(self.store.presence, STEAM, game_id, name, ts, 300)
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
                await self.db(self.store.put_achievements, STEAM, appid, items)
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
        fetched = 0
        for year in range(REPLAY_FIRST_YEAR, this_year + 1):
            if str(year) in have and year < this_year - 1:
                continue
            parsed = await self.steam.replay(year)
            if parsed is not None:
                have[str(year)] = parsed
                fetched += 1
        await self.db(self.store.set_meta, "steam_replay", have)
        return fetched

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
        return account["name"]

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
        title_id, name = await self.xbox.presence(await self._xuid())
        await self.db(self.store.presence, XBOX, title_id, name, now(), 900)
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
                await self.db(self.store.put_achievements, XBOX, row["game_id"], items)
            await self.db(self.store.upsert_game, XBOX, row["game_id"], ach_sig=row["sig"], ach_synced_at=now())
            done += 1
        return done

    # ---- Epic -------------------------------------------------------------------------
    async def epic_sync(self) -> int:
        """Epic library names/art (weekly) and lifetime playtime (every run)."""
        assert self.epic
        library = await self.epic.library()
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

    # ---- estimates --------------------------------------------------------------------
    async def estimates(self) -> int:
        """Rebuild pre-tracking estimates."""
        return await self.db(self.store.rebuild_estimates)
