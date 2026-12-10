"""The play sessions calendar."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.game_ledger.const import STEAM, XBOX

from .conftest import setup


def calendar_id(hass, entry) -> str:
    entity_id = er.async_get(hass).async_get_entity_id("calendar", "game_ledger", f"{entry.entry_id}_sessions")
    assert entity_id
    return entity_id


async def events(hass, entity_id, start, end):
    result = await hass.services.async_call(
        "calendar",
        "get_events",
        {"entity_id": entity_id, "start_date_time": start, "end_date_time": end},
        blocking=True,
        return_response=True,
    )
    return result[entity_id]["events"]


def add(store, platform, game_id, name, start, minutes):
    store.run(
        "INSERT INTO sessions(platform, game_id, name, start, end, open) VALUES(?,?,?,?,?,0)",
        platform,
        game_id,
        name,
        int(start),
        int(start + minutes * 60),
    )


async def test_sessions_are_events_in_the_window(hass, deps, clients):
    entry = await setup(hass)
    store = entry.runtime_data.store
    now = dt_util.utcnow().timestamp()
    await hass.async_add_executor_job(store.run, "DELETE FROM sessions")
    await hass.async_add_executor_job(add, store, STEAM, "10", "Starfall", now - 3 * 86400, 95)
    await hass.async_add_executor_job(add, store, XBOX, "X1", None, now - 86400, 20)
    await hass.async_add_executor_job(add, store, STEAM, "10", "Starfall", now - 40 * 86400, 30)  # outside
    await hass.async_add_executor_job(
        store.run,
        "INSERT INTO sessions(platform, game_id, name, start, end) VALUES(?,?,?,?,?)",
        STEAM,
        "1",
        "Zero",
        5,
        5,
    )
    entity_id = calendar_id(hass, entry)
    found = await events(hass, entity_id, dt_util.utcnow() - timedelta(days=7), dt_util.utcnow())
    assert [e["summary"] for e in found] == ["Starfall", "Unknown game"]
    assert found[0]["description"] == "Steam · 1 h 35 min" and found[0]["location"] == "Steam"
    assert found[1]["description"] == "Xbox · 20 min"
    # A session that spans the window's start is in it.
    later = await events(hass, entity_id, dt_util.utcnow() - timedelta(days=3, minutes=-30), dt_util.utcnow())
    assert [e["summary"] for e in later] == ["Starfall", "Unknown game"]


async def test_the_calendar_is_on_while_a_game_is_played(hass, deps, clients):
    entry = await setup(hass)
    coordinator = entry.runtime_data.coordinator
    entity_id = calendar_id(hass, entry)
    started = dt_util.utcnow().timestamp() - 1800
    snapshot = {
        "platforms": {
            STEAM: {"playing": "Starfall", "since": started},
            XBOX: {"playing": "Velocity", "since": started + 600},
            "epic": {"playing": None, "since": None},
        }
    }
    coordinator.async_set_updated_data(snapshot)
    await hass.async_block_till_done()
    state = hass.states.get(entity_id)
    assert state.state == "on"
    assert state.attributes["message"] == "Starfall"  # the one started first
    assert state.attributes["description"] == "Steam · 30 min"

    # Just started: the event still lasts at least a minute.
    coordinator.async_set_updated_data(
        {"platforms": {STEAM: {"playing": "Starfall", "since": dt_util.utcnow().timestamp()}}}
    )
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).attributes["description"] == "Steam · 1 min"

    coordinator.async_set_updated_data({"platforms": {}})
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "off"
