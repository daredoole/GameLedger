"""Ledger scheduling, error handling and per-source sync logic."""

from __future__ import annotations

import time
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.game_ledger.api import ApiError, AuthError, NeedsAction, ReplayMismatch
from custom_components.game_ledger.const import DOMAIN, EPIC, STEAM, XBOX
from custom_components.game_ledger.ledger import Job, Ledger

from .conftest import stub_epic, stub_steam, stub_xbox


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    return entry


def make(hass, entry, store, **clients) -> Ledger:
    return Ledger(hass, entry, store, idle_minutes=10, **clients)


async def test_jobs_follow_configured_sources(hass, entry, store):
    assert list(make(hass, entry, store).jobs) == ["estimates"]
    ledger = make(hass, entry, store, steam=stub_steam(), xbox=stub_xbox(), epic=stub_epic())
    assert {"steam_presence", "xbox_titles", "epic", "estimates"} <= set(ledger.jobs)
    assert set(ledger.status) == set(ledger.jobs)


async def test_tick_runs_due_jobs(hass, entry, store, clock):
    ledger = make(hass, entry, store, epic=stub_epic())
    assert await ledger.async_tick() is True
    assert ledger.status["epic"]["ok"] is True and ledger.status["epic"]["result"] == 1
    assert await ledger.async_tick() is False  # nothing due yet
    clock.tick(1801)
    assert await ledger.async_tick() is True  # estimates every 30 minutes
    ledger.request_sync()
    async with ledger.lock:
        assert await ledger.async_tick() is False  # a sync is already running


async def test_run_job_outcomes(hass, entry, store, caplog):
    ledger = make(hass, entry, store)
    issues = ir.async_get(hass)

    job = Job("steam_library", 900, AsyncMock(side_effect=NeedsAction("steam_library_private")))
    await ledger.run_job(job)
    assert job.status["action"] == "steam_library_private" and job.status["ok"] is None
    assert job.due >= time.time() + 3600
    assert issues.async_get_issue(DOMAIN, "steam_library_private") is not None

    with patch.object(ConfigEntry, "async_start_reauth") as reauth:
        job = Job("xbox_titles", 1800, AsyncMock(side_effect=AuthError("rejected")))
        await ledger.run_job(job)
        await ledger.run_job(job)
    reauth.assert_called_once()
    assert job.status == {**job.status, "ok": False, "error": "rejected", "action": "reauth"}

    job = Job("epic", 3600, AsyncMock(side_effect=ApiError("HTTP 500")))
    await ledger.run_job(job)
    assert job.status["error"] == "HTTP 500"

    job = Job("estimates", 1800, AsyncMock(side_effect=RuntimeError("boom")))
    await ledger.run_job(job)
    assert job.status["error"] == "unexpected error" and "GameLedger estimates failed" in caplog.text

    job = Job("xbox_presence", 240, AsyncMock(return_value="Halo"))
    await ledger.run_job(job)
    assert job.due == pytest.approx(time.time() + 120, abs=2)
    job.run = AsyncMock(return_value=None)
    await ledger.run_job(job)
    assert job.due == pytest.approx(time.time() + 240, abs=2)


# ---- Steam -----------------------------------------------------------------------------


async def test_steam_presence_and_idle(hass, entry, store, clock):
    steam = stub_steam()
    ledger = make(hass, entry, store, steam=steam)

    def player(state: int, game: str | None = "10") -> dict:
        return {"personaname": "Darr", "personastate": state, "gameid": game, "gameextrainfo": "CS" if game else None}

    steam.player.return_value = player(1)
    assert await ledger.steam_presence() == "CS"
    start = int(time.time())
    clock.tick(60)
    steam.player.return_value = player(3)  # away with the game open
    assert await ledger.steam_presence() == "CS"  # not idle long enough yet
    clock.tick(300)
    assert await ledger.steam_presence() == "CS"
    clock.tick(300)
    assert await ledger.steam_presence() is None  # idle 10 minutes: not play
    assert store.meta("steam_idle")["since"] == start + 60
    assert store.one("SELECT start, end, open FROM sessions") == {"start": start, "end": start + 60, "open": 0}
    assert ledger.idle_minutes == {"10": 10}
    clock.tick(60)
    assert await ledger.steam_presence() is None
    assert ledger.idle_minutes == {"10": 11}
    steam.player.return_value = player(3, "20")  # a different game while away
    assert await ledger.steam_presence() == "CS"
    steam.player.return_value = player(1, None)
    assert await ledger.steam_presence() is None
    assert ledger.idle_state == {} and store.meta("steam_idle") is None
    assert store.summary()["profiles"][STEAM]["avatar_url"] is None


async def test_steam_library(hass, entry, store, clock):
    steam = stub_steam()
    ledger = make(hass, entry, store, steam=steam)
    ir.async_create_issue(
        hass,
        DOMAIN,
        "steam_library_private",
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="steam_library_private",
    )
    ledger.idle_minutes = {"10": 5}
    assert await ledger.steam_library() == 1
    assert ir.async_get(hass).async_get_issue(DOMAIN, "steam_library_private") is None
    assert "https://cdn/10.jpg" in store.games()[0]["cover"]
    assert ledger.idle_minutes == {"10": 5}  # baseline reading: nothing to discount yet
    steam.assets.assert_awaited_once()

    await ledger.steam_library()
    steam.assets.assert_awaited_once()  # art is fresh and complete

    clock.tick(86401)
    steam.assets.side_effect = ApiError("down")
    steam.owned.return_value = [{"game_id": "10", "name": "CS", "minutes": 603, "recent": 0, "last_played": None}]
    await ledger.steam_library()
    assert ledger.idle_minutes == {"10": 2}
    assert store.games()[0]["minutes"] == 603


async def test_steam_achievements(hass, entry, store, monkeypatch):
    # Executor threads can see real time while the event loop uses the frozen test date.
    timestamp = int(time.time())
    monkeypatch.setattr("custom_components.game_ledger.store.now", lambda: timestamp)
    steam = stub_steam()
    ledger = make(hass, entry, store, steam=steam)
    store.apply_steam_owned(
        [
            {"game_id": "10", "name": "A", "minutes": 60, "recent": 0, "last_played": 3},
            {"game_id": "20", "name": "B", "minutes": 60, "recent": 0, "last_played": 2},
            {"game_id": "30", "name": "C", "minutes": 60, "recent": 0, "last_played": 1},
        ],
        {},
        int(time.time()),
        {},
    )
    ir.async_create_issue(
        hass,
        DOMAIN,
        "steam_private",
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="steam_private",
    )
    answers = {"10": [{"id": "a", "unlocked": True, "unlocked_at": 1700000000}], "20": ApiError("HTTP 500"), "30": []}

    async def achievements(appid):
        answer = answers[appid]
        if isinstance(answer, Exception):
            raise answer
        return answer

    steam.achievements.side_effect = achievements
    assert await ledger.steam_achievements() == 3
    games = {g["id"]: g for g in store.games()}
    assert (games["10"]["ach_unlocked"], games["10"]["ach_total"]) == (1, 1)
    assert games["20"]["ach_total"] == 0 and games["30"]["ach_total"] == 0
    assert ir.async_get(hass).async_get_issue(DOMAIN, "steam_private") is None
    assert await ledger.steam_achievements() == 0  # nothing changed

    for error in (NeedsAction("steam_private"), AuthError("key")):
        store.run("UPDATE games SET ach_sig=NULL")
        steam.achievements.side_effect = error
        with pytest.raises(type(error)):
            await ledger.steam_achievements()


async def test_steam_replay(hass, entry, store, clock):
    steam = stub_steam()
    ledger = make(hass, entry, store, steam=steam)
    store.set_meta("steam_replay", {"2022": {"months": {}, "year": {"10": 100}}})
    steam.replay.side_effect = lambda year: {"months": {}, "year": {"10": year}, "first": {}} if year >= 2024 else None
    assert await ledger.steam_replay() == 3
    assert [c.args[0] for c in steam.replay.await_args_list] == [2022, 2023, 2024, 2025, 2026]
    assert store.meta("steam_replay")["2022"]["year"] == {"10": 100}
    steam.replay.reset_mock()
    assert await ledger.steam_replay() == 2
    assert [c.args[0] for c in steam.replay.await_args_list] == [2022, 2023, 2025, 2026]
    assert sorted(store.meta("steam_replay")) == ["2022", "2024", "2025", "2026"]


async def test_replay_rejects_wrong_account_without_losing_other_years(hass, entry, store, clock):
    steam = stub_steam()
    ledger = make(hass, entry, store, steam=steam)
    legacy = {"months": {"1": {"2022-01": [600, 2]}}}
    store.set_meta("steam_replay", {"2022": legacy})
    valid = {"months": {"1": {"2026-03": [90, 1]}}}
    steam.replay.side_effect = [ReplayMismatch("wrong account"), None, None, None, valid]
    with pytest.raises(ReplayMismatch):
        await ledger.steam_replay()
    assert store.meta("steam_replay") == {"2022": legacy, "2026": {**valid, "verified": True}}


# ---- Xbox --------------------------------------------------------------------------------


async def test_xbox_sync(hass, entry, store, clock):
    xbox = stub_xbox()
    xbox.base = None
    ledger = make(hass, entry, store, xbox=xbox)
    assert await ledger.xbox_titles() == 1  # finds the account first
    xbox.account.assert_awaited_once()
    xbox.base = "https://xbl.io/api/v2"
    assert await ledger.xbox_account() == "Gamer"
    assert store.summary()["profiles"][XBOX]["score"] == 12000

    assert await ledger.xbox_minutes() == 1
    xbox.minutes.assert_awaited_with("2535", ["1234"])
    assert store.meta("xbox_minutes_backfilled") == int(time.time())
    xbox.minutes.reset_mock()
    assert await ledger.xbox_minutes() == 0  # only titles played in the last 45 days now
    xbox.minutes.assert_not_awaited()

    xbox.presence.return_value = ("1234", "Forza", None)
    assert await ledger.xbox_presence() == "Forza"
    assert store.live()[0]["game_id"] == "1234"

    xbox.achievements.return_value = []
    xbox.budget_left.return_value = 10
    assert await ledger.xbox_achievements() == 0  # keeps calls for presence
    xbox.budget_left.return_value = 100
    assert await ledger.xbox_achievements() == 1
    xbox.achievements.assert_awaited_with("2535", "1234", False)
    assert await ledger.xbox_achievements() == 0  # signature recorded
    store.upsert_game(XBOX, "1234", ach_unlocked=2)
    xbox.achievements.return_value = [{"id": "a", "unlocked": True, "unlocked_at": 1700000000, "score": 10}]
    assert await ledger.xbox_achievements() == 1
    assert store.games()[0]["score_unlocked"] == 10


# ---- Epic ----------------------------------------------------------------------------------


async def test_epic_sync(hass, entry, store, clock):
    epic = stub_epic()
    ledger = make(hass, entry, store, epic=epic)
    epic.library.return_value = {
        "Sugar": ("ns", "base"),
        "Pack": ("ns", "dlc"),
        "Gone": ("ns", "missing"),
        "Flaky": ("ns", "flaky"),
    }
    epic.playtime.return_value = {"Sugar": 7200, "Pack": 7200, "Unlisted": 60}

    async def catalog(namespace, catalog_id):
        if catalog_id == "flaky":
            raise ApiError("HTTP 500")
        return {"base": ("Rocket League", ["c"], ["h"], True), "dlc": ("4K Pack", [], [], False)}.get(catalog_id)

    epic.catalog.side_effect = catalog
    store.upsert_game(EPIC, "Pack", name="4K Pack")
    store.record_total(EPIC, "Pack", 120, int(time.time()))
    assert await ledger.epic_sync() == 2
    games = {g["id"]: g for g in store.games()}
    assert set(games) == {"Sugar", "Unlisted"}  # the add-on is forgotten
    assert games["Sugar"]["name"] == "Rocket League" and games["Sugar"]["minutes"] == 120
    assert store.meta("epic_not_games") == ["Pack"]
    assert store.summary()["profiles"][EPIC]["name"] == "Epic Person"
    assert epic.catalog.await_count == 4

    epic.catalog.reset_mock()
    epic.display_name = None
    await ledger.epic_sync()
    assert [c.args[1] for c in epic.catalog.await_args_list] == ["dlc", "missing", "flaky"]  # named games skipped
    assert store.summary()["profiles"][EPIC]["name"] == "Epic Games"

    clock.tick(7 * 86400 + 1)
    epic.catalog.side_effect = AuthError("expired")
    with pytest.raises(AuthError):
        await ledger.epic_sync()


async def test_epic_dlc_that_becomes_a_game(hass, entry, store):
    epic = stub_epic()
    ledger = make(hass, entry, store, epic=epic)
    store.set_meta("epic_not_games", ["Sugar"])
    await ledger.epic_sync()
    assert store.meta("epic_not_games") == []


async def test_estimates_job(hass, entry, store):
    ledger = make(hass, entry, store)
    assert await ledger.estimates() == 0
