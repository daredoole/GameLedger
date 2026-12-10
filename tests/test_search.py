"""Search everywhere: achievements by name or description."""

from __future__ import annotations

import pytest

from custom_components.game_ledger.const import STEAM, XBOX

from .conftest import setup


def seed(store) -> None:
    for platform, gid, name in ((STEAM, "10", "Starfall"), (XBOX, "X1", "Velocity")):
        store.run(
            "INSERT OR IGNORE INTO games(platform, game_id, name, minutes_total) VALUES(?,?,?,?)",
            platform,
            gid,
            name,
            1,
        )
    rows = [
        (STEAM, "10", "a", "First Flight", "Launch a ship", 1, 1700000000, 50.0),
        (STEAM, "10", "b", "Deep Flight", "Fly far", 0, None, 2.0),
        (STEAM, "10", "c", "Rare Flight", "Fly 100% of the way", 0, None, None),
        (XBOX, "X1", "d", "Pit_Stop", "Change tyres", 1, 1700000100, 5.0),
        (STEAM, "99", "e", "Orphan Flight", "No game row", 1, 1700000200, 1.0),
    ]
    for r in rows:
        store.run(
            "INSERT INTO achievements(platform, game_id, ach_id, name, description, unlocked, unlocked_at, rarity) "
            "VALUES(?,?,?,?,?,?,?,?)",
            *r,
        )


def test_search_finds_names_and_descriptions_unlocked_first_then_rarest(store):
    seed(store)
    found = store.search_achievements("flight")
    assert [a["name"] for a in found] == ["First Flight", "Deep Flight", "Rare Flight"]  # the orphan has no game
    assert found[0]["game"] == "Starfall" and found[0]["platform"] == STEAM
    assert [a["name"] for a in store.search_achievements("TYRES")] == ["Pit_Stop"]
    assert store.search_achievements("flight", limit=1)[0]["name"] == "First Flight"


def test_search_wildcards_are_literal(store):
    seed(store)
    assert [a["name"] for a in store.search_achievements("100%")] == ["Rare Flight"]
    assert [a["name"] for a in store.search_achievements("t_s")] == ["Pit_Stop"]  # "_" matches only "_"
    assert [a["name"] for a in store.search_achievements("%")] == ["Rare Flight"]  # a real "%"
    assert store.search_achievements("%%") == []
    assert store.search_achievements("\\") == []


async def call(client, **msg):
    await client.send_json_auto_id({"type": "game_ledger/search", **msg})
    return await client.receive_json()


async def test_search_from_the_panel(hass, deps, clients, hass_ws_client):
    entry = await setup(hass)
    await hass.async_add_executor_job(seed, entry.runtime_data.store)
    ws = await hass_ws_client(hass)
    res = await call(ws, query="  pit  ")
    assert res["success"] and [a["name"] for a in res["result"]["achievements"]] == ["Pit_Stop"]


@pytest.mark.parametrize("query", ["", " a ", "x" * 101, 5])
async def test_search_queries_are_checked(hass, deps, clients, hass_ws_client, query):
    await setup(hass)
    ws = await hass_ws_client(hass)
    assert (await call(ws, query=query))["error"]["code"] == "invalid_format"
