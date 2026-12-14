"""Events: sessions and unlocks on the bus, their logbook lines and device triggers."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

from homeassistant.components import automation
from homeassistant.components.device_automation import DeviceAutomationType
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_get_device_automations,
)

from custom_components.game_ledger import logbook
from custom_components.game_ledger.const import DOMAIN, MAX_UNLOCK_EVENTS, PSN, STEAM, XBOX
from custom_components.game_ledger.entity import platform_device
from custom_components.game_ledger.ledger import Ledger
from custom_components.game_ledger.store import Store

from .conftest import PSN_TROPHIES, setup, stub_psn, stub_steam, stub_xbox

STARTED, ENDED, UNLOCKED = (f"{DOMAIN}_{k}" for k in ("session_started", "session_ended", "achievement_unlocked"))


def capture(hass: HomeAssistant) -> dict[str, list[Any]]:
    return {kind: async_capture_events(hass, kind) for kind in (STARTED, ENDED, UNLOCKED)}


# ---- the store reports what changed ---------------------------------------------------------


def test_presence_reports_sessions_that_start_and_end(store: Store):
    assert store.presence(STEAM, "10", "Alpha", 1000, 300) == [
        (
            "session_started",
            {"platform": STEAM, "game_id": "10", "name": "Alpha", "start": 1000, "end": 1000, "device": None},
        )
    ]
    assert store.presence(STEAM, "10", "Alpha", 1060, 300) == []  # still playing
    (ended, started) = store.presence(STEAM, "20", "Beta", 1120, 300)  # switched game
    assert ended[0] == "session_ended" and ended[1]["game_id"] == "10" and ended[1]["end"] == 1060
    assert started[0] == "session_started" and started[1]["game_id"] == "20"
    (gap,) = store.presence(STEAM, None, None, 2000, 300)
    assert gap[0] == "session_ended" and gap[1]["game_id"] == "20"
    assert store.presence(STEAM, None, None, 2060, 300) == []
    assert [k for k, _ in store.presence(STEAM, "10", "Alpha", 3000, 300)] == ["session_started"]
    (later,) = [k for k, _ in store.presence(STEAM, "10", "Alpha", 9000, 300)][:1]
    assert later == "session_ended"  # a gap longer than max_gap closes the old one and opens a new one


def test_end_session_reports_the_clamped_end(store: Store):
    store.presence(STEAM, "10", "Alpha", 1000, 300)
    store.presence(STEAM, "10", "Alpha", 1200, 300)
    ((kind, row),) = store.end_session(STEAM, 1100)
    assert kind == "session_ended" and row["end"] == 1100 and row["start"] == 1000
    assert store.end_session(STEAM, 1300) == []
    store.presence(XBOX, "x", "Gamma", 5000, 900)
    ((_, row),) = store.end_session(XBOX, 10)  # never before it started
    assert row["end"] == 5000


def test_only_unlocks_of_known_locked_achievements_are_new(store: Store):
    store.upsert_game(PSN, "PPSA00001", name="Astro Trail")
    first = [dict(t) for t in PSN_TROPHIES]
    assert store.put_achievements(PSN, "PPSA00001", first) == []  # history is not news
    again = [dict(t) for t in PSN_TROPHIES]
    again[1] |= {"unlocked": True, "unlocked_at": 1_800_000_000}
    again.append({"id": "9", "name": "Hidden", "unlocked": True})  # new to the list, so not reported
    (fresh,) = store.put_achievements(PSN, "PPSA00001", again)
    assert fresh["name"] == "Star Map" and fresh["game"] == "Astro Trail" and fresh["game_id"] == "PPSA00001"
    assert store.put_achievements(PSN, "PPSA00001", again) == []


# ---- the ledger fires them -----------------------------------------------------------------


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    return entry


def device(hass: HomeAssistant, entry: MockConfigEntry, platform: str | None) -> dr.DeviceEntry:
    ident = f"{entry.entry_id}_{platform}" if platform else entry.entry_id
    return dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={(DOMAIN, ident)})


async def test_sessions_fire_with_the_platform_device(hass, entry, store: Store, clock):
    psn_device = device(hass, entry, PSN)
    events = capture(hass)
    psn = stub_psn()
    ledger = Ledger(hass, entry, store, psn=psn, idle_minutes=10)
    await ledger.psn_presence()
    await hass.async_block_till_done()
    (started,) = events[STARTED]
    assert started.data == {
        "entry_id": entry.entry_id,
        "platform": PSN,
        "platform_name": "PlayStation",
        "game_id": "PPSA00001",
        "game": "Astro Trail",
        "started_at": started.data["started_at"],
        "played_on": None,
        "device_id": psn_device.id,
    }
    assert started.data["started_at"].endswith("+00:00")
    clock.tick(4000)
    psn.presence.return_value = (None, None, True, None)
    await ledger.psn_presence()
    await hass.async_block_till_done()
    (ended,) = events[ENDED]
    assert ended.data["minutes"] == 0 and ended.data["game"] == "Astro Trail" and "ended_at" in ended.data

    xbox = stub_xbox()
    xbox.presence.return_value = ("1A2B3C4D", "Gamma", "Xbox Series X|S")
    await Ledger(hass, entry, store, xbox=xbox, idle_minutes=10).xbox_presence()
    await hass.async_block_till_done()
    assert events[STARTED][-1].data["game"] == "Gamma"
    assert events[STARTED][-1].data["played_on"] == "Xbox Series X|S"
    assert "device_id" not in events[STARTED][-1].data  # no Xbox device: still fired, just unmatched


async def test_steam_idle_ends_the_session_with_an_event(hass, entry, store: Store, clock):
    events = capture(hass)
    steam = stub_steam()
    steam.player.return_value = {"personaname": "P", "gameid": "10", "gameextrainfo": "Alpha", "personastate": 1}
    ledger = Ledger(hass, entry, store, steam=steam, idle_minutes=10)
    await ledger.steam_presence()
    clock.tick(120)
    await ledger.steam_presence()
    steam.player.return_value = {**steam.player.return_value, "personastate": 3}  # away
    await ledger.steam_presence()
    clock.tick(700)
    await ledger.steam_presence()
    await hass.async_block_till_done()
    assert len(events[STARTED]) == 1
    (ended,) = events[ENDED]
    assert ended.data["minutes"] == 2 and ended.data["platform"] == STEAM


async def test_unlocks_fire_once_each_and_are_capped(hass, entry, store: Store):
    events = capture(hass)
    psn = stub_psn()
    ledger = Ledger(hass, entry, store, psn=psn, idle_minutes=10)
    await ledger.psn_titles()
    await ledger.psn_trophies()
    assert events[UNLOCKED] == []
    psn.trophies.return_value = [{**t, "unlocked": True, "unlocked_at": 1_800_000_000} for t in PSN_TROPHIES]
    store.run("UPDATE games SET ach_sig=NULL")
    await ledger.psn_trophies()
    await hass.async_block_till_done()
    (unlock,) = events[UNLOCKED]
    assert unlock.data["achievement"] == "Star Map" and unlock.data["tier"] == "platinum"
    assert unlock.data["score"] == 300 and unlock.data["rarity"] == 2.5 and unlock.data["game"] == "Astro Trail"
    assert unlock.data["unlocked_at"].startswith("2027-01-15")

    many = [{"id": str(i), "name": f"A{i}", "unlocked": False} for i in range(40)]
    store.upsert_game(XBOX, "x", name="Gamma")
    await ledger._put_achievements(XBOX, "x", many)
    await ledger._put_achievements(XBOX, "x", [{**a, "unlocked": True} for a in many])
    await hass.async_block_till_done()
    xbox_unlocks = [e for e in events[UNLOCKED] if e.data["platform"] == XBOX]
    assert len(xbox_unlocks) == MAX_UNLOCK_EVENTS and xbox_unlocks[0].data["unlocked_at"] is None


# ---- logbook ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "data", "message"),
    [
        ("session_started", {"platform_name": "Steam", "game": "Alpha"}, "started playing Alpha"),
        ("session_started", {}, "started playing a game"),
        (
            "session_ended",
            {"platform_name": "Xbox", "game": "Beta", "minutes": 45},
            "stopped playing Beta after 45 min",
        ),
        ("session_ended", {"game": "Beta", "minutes": 120}, "stopped playing Beta after 2 h"),
        ("session_ended", {"game": "Beta", "minutes": 80}, "stopped playing Beta after 1 h 20 min"),
        ("session_ended", {"game": "Beta", "minutes": None}, "stopped playing Beta after 0 min"),
        (
            "achievement_unlocked",
            {"game": "Gamma", "achievement": "First"},
            "unlocked the achievement “First” in Gamma",
        ),
        (
            "achievement_unlocked",
            {"game": "Gamma", "achievement": "Gold", "tier": "gold"},
            "unlocked the gold trophy “Gold” in Gamma",
        ),
        ("achievement_unlocked", {}, "unlocked the achievement “an achievement” in a game"),
        (
            "record_broken",
            {"record": "longest_session", "value": 245, "unit": "min", "previous": 200, "game": "Ember Vale"},
            "new record, longest session: 4 h 5 min in Ember Vale (was 3 h 20 min)",
        ),
        (
            "record_broken",
            {"record": "longest_streak", "value": 12, "unit": "days", "previous": 1},
            "new record, longest streak: 12 days (was 1 day)",
        ),
        (
            "record_broken",
            {"record": "best_unlock_day", "value": 1200, "unit": "achievements", "previous": 1},
            "new record, most achievements in a day: 1,200 achievements (was 1 achievement)",
        ),
        ("record_broken", {}, "new record, a record: 0 achievements (was 0 achievements)"),
        ("milestone_reached", {"milestone": "total_hours", "value": 1000}, "reached 1,000 hours played"),
        (
            "milestone_reached",
            {"milestone": "game_hours", "value": 100, "game": "Starfall"},
            "reached 100 hours in Starfall",
        ),
        ("milestone_reached", {"milestone": "game_hours", "value": 10}, "reached 10 hours in a game"),
        ("milestone_reached", {"milestone": "achievements", "value": 500}, "reached 500 achievements unlocked"),
        ("milestone_reached", {"milestone": "completed_games", "value": 1}, "completed 1 game"),
        ("milestone_reached", {"milestone": "completed_games", "value": 5}, "completed 5 games"),
        ("goal_reached", {"goal": "weekly_hours", "target": 10}, "weekly goal reached: 10 h of play"),
        ("time_requested", {"minutes": 30}, "asked for 30 min more"),
        ("time_answered", {"minutes": 45, "approved": True}, "got 45 min more"),
        ("time_answered", {"minutes": 0, "approved": False}, "was not given more time"),
        ("goal_reached", {"goal": "yearly_finished", "target": 1}, "yearly goal reached: 1 game finished"),
        ("goal_reached", {"goal": "yearly_finished", "target": 12}, "yearly goal reached: 12 games finished"),
    ],
)
def test_logbook_lines(kind, data, message):
    event = MagicMock(event_type=f"{DOMAIN}_{kind}", data=data)
    line = logbook.describe(event)
    assert line["message"] == message
    assert line["name"] == data.get("platform_name", "GameLedger")


async def test_logbook_shows_events(hass: HomeAssistant):
    described: dict[str, Any] = {}
    logbook.async_describe_events(hass, lambda domain, kind, fn: described.setdefault(kind, (domain, fn)))
    assert set(described) == {
        STARTED,
        ENDED,
        UNLOCKED,
        f"{DOMAIN}_weekly_report",
        f"{DOMAIN}_monthly_report",
        f"{DOMAIN}_record_broken",
        f"{DOMAIN}_milestone_reached",
        f"{DOMAIN}_goal_reached",
        f"{DOMAIN}_time_requested",
        f"{DOMAIN}_time_answered",
        f"{DOMAIN}_household_report",
    }
    assert all(domain == DOMAIN and fn is logbook.describe for domain, fn in described.values())


# ---- device triggers ----------------------------------------------------------------------------


async def test_each_platform_device_offers_its_triggers(hass, deps, clients):
    entry = await setup(hass)
    registry = dr.async_get(hass)
    steam = platform_device(hass, entry.entry_id, STEAM)
    (overall,) = [d for d in dr.async_entries_for_config_entry(registry, entry.entry_id) if not d.model]
    triggers = [
        t
        for t in await async_get_device_automations(hass, DeviceAutomationType.TRIGGER, steam.id)
        if t["domain"] == DOMAIN
    ]
    assert {t["type"] for t in triggers} == {"session_started", "session_ended", "achievement_unlocked"}
    assert all(t["device_id"] == steam.id and t["domain"] == DOMAIN for t in triggers)
    assert [  # the overall device offers the weekly report, records and milestones instead
        t["type"]
        for t in await async_get_device_automations(hass, DeviceAutomationType.TRIGGER, overall.id)
        if t["domain"] == DOMAIN
    ] == [
        "weekly_report",
        "monthly_report",
        "record_broken",
        "milestone_reached",
        "goal_reached",
        "time_requested",
        "time_answered",
    ]

    from custom_components.game_ledger.device_trigger import async_get_triggers

    other = MockConfigEntry(domain="other")
    other.add_to_hass(hass)
    foreign = registry.async_get_or_create(config_entry_id=other.entry_id, identifiers={("other", "x_steam")})
    assert await async_get_triggers(hass, foreign.id) == []
    assert await async_get_triggers(hass, "missing") == []


async def test_a_device_trigger_runs_an_automation(hass, deps, clients):
    entry = await setup(hass)
    steam = platform_device(hass, entry.entry_id, STEAM)
    xbox = platform_device(hass, entry.entry_id, XBOX)
    runs = async_capture_events(hass, "test_ran")
    assert await async_setup_component(
        hass,
        automation.DOMAIN,
        {
            automation.DOMAIN: {
                "trigger": {"platform": "device", "domain": DOMAIN, "device_id": steam.id, "type": "session_started"},
                "action": {"event": "test_ran", "event_data": {"game": "{{ trigger.event.data.game }}"}},
            }
        },
    )
    hass.bus.async_fire(STARTED, {"device_id": xbox.id, "game": "Other"})
    hass.bus.async_fire(ENDED, {"device_id": steam.id, "game": "Other"})
    hass.bus.async_fire(STARTED, {"device_id": steam.id, "game": "Alpha"})
    await hass.async_block_till_done()
    assert [r.data["game"] for r in runs] == ["Alpha"]


def test_platform_device_works_with_either_registry():
    from unittest.mock import patch

    old = MagicMock(spec=["async_get_device"])
    with patch("custom_components.game_ledger.entity.dr.async_get", return_value=old):
        platform_device(MagicMock(), "e1", STEAM)
    old.async_get_device.assert_called_once_with(identifiers={(DOMAIN, f"e1_{STEAM}")})
    new = MagicMock(spec=["async_get_device_by_identifier"])
    with patch("custom_components.game_ledger.entity.dr.async_get", return_value=new):
        platform_device(MagicMock(), "e1", STEAM)
    new.async_get_device_by_identifier.assert_called_once_with((DOMAIN, f"e1_{STEAM}"), "e1")


async def test_game_switch_identifies_the_previous_session(hass, entry, store):
    events = capture(hass)
    ledger = Ledger(hass, entry, store, idle_minutes=10)
    await ledger._presence(STEAM, "10", "First", 1000, 300)
    await ledger._presence(STEAM, "11", "Second", 1120, 300)
    await hass.async_block_till_done()
    first, second = events[STARTED]
    assert "previous_started_at" not in first.data
    assert second.data["previous_started_at"] == first.data["started_at"] == events[ENDED][0].data["started_at"]
