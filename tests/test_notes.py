"""A player's own status, rating, notes and price paid for their games."""

from __future__ import annotations

import pytest

from custom_components.game_ledger.const import CONF_IDLE_MINUTES, CONF_PERSON, CONF_SHOW_PANEL, NOTES_MAX, STEAM, XBOX

from .conftest import setup

OPTIONS = {CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10}


def add_game(store, platform: str = STEAM, game_id: str = "10") -> None:
    store.run(
        "INSERT OR IGNORE INTO games(platform, game_id, name, minutes_total) VALUES(?,?,?,?)",
        platform,
        game_id,
        "Game",
        60,
    )


def test_notes_are_saved_replaced_and_removed_when_empty(store, clock):
    add_game(store)
    add_game(store, XBOX, "X1")
    assert store.notes(STEAM, "10") is None
    saved = store.set_notes(STEAM, "10", "playing", 4, "Great co-op", 19.99)
    assert saved == {
        "status": "playing",
        "rating": 4,
        "notes": "Great co-op",
        "price": 19.99,
        "currency": None,
        "updated": saved["updated"],
    }
    assert store.set_notes(STEAM, "10", "beaten", None, "", None)["status"] == "beaten"
    assert store.notes(STEAM, "10")["rating"] is None
    assert {(g["id"], g["status"]) for g in store.games()} == {("10", "beaten"), ("X1", None)}
    assert store.game_detail(STEAM, "10")["notes"]["status"] == "beaten"
    assert store.set_notes(STEAM, "10", None, None, "", None) is None
    assert store.notes(STEAM, "10") is None
    assert store.game_detail(STEAM, "10")["notes"] is None


async def call(client, **msg):
    await client.send_json_auto_id({"type": "game_ledger/set_notes", "platform": STEAM, "game_id": "10", **msg})
    return await client.receive_json()


async def test_saving_notes_from_the_panel(hass, deps, clients, hass_ws_client):
    entry = await setup(hass)
    await hass.async_add_executor_job(add_game, entry.runtime_data.store)
    ws = await hass_ws_client(hass)
    res = await call(ws, status="completed", rating=5, notes="  100% at last  ", price="29.5", currency="EUR")
    assert res["success"] and res["result"]["notes"]["notes"] == "100% at last"
    assert res["result"]["notes"]["price"] == 29.5
    assert res["result"]["notes"]["currency"] == "EUR"
    await ws.send_json_auto_id({"type": "game_ledger/game", "platform": STEAM, "game_id": "10"})
    assert (await ws.receive_json())["result"]["notes"]["status"] == "completed"
    await ws.send_json_auto_id({"type": "game_ledger/games"})
    assert (await ws.receive_json())["result"][0]["status"] == "completed"
    changed = await call(ws, status="backlog", status_only=True)
    assert changed["result"]["notes"] == {
        **res["result"]["notes"],
        "status": "backlog",
        "updated": changed["result"]["notes"]["updated"],
    }
    cleared = await call(ws)  # everything left out: the notes go
    assert cleared["success"] and cleared["result"] == {"notes": None}
    missing = await call(ws, game_id="nope", status="playing")
    assert missing["error"]["code"] == "not_found"


@pytest.mark.parametrize(
    "bad",
    [
        {"status": "finished"},
        {"rating": 0},
        {"rating": 6},
        {"rating": "5"},
        {"notes": "x" * (NOTES_MAX + 1)},
        {"notes": 7},
        {"price": -1},
        {"price": "nan"},
        {"price": "inf"},
        {"price": "free"},
        {"currency": "US"},
        {"currency": "EUR\n"},
        {"platform": "atari"},
        {"game_id": ""},
    ],
)
async def test_notes_are_checked(hass, deps, clients, hass_ws_client, bad):
    entry = await setup(hass)
    await hass.async_add_executor_job(add_game, entry.runtime_data.store)
    ws = await hass_ws_client(hass)
    res = await call(ws, **bad)
    assert res["error"]["code"] == "invalid_format"
    assert await hass.async_add_executor_job(entry.runtime_data.store.notes, STEAM, "10") is None


async def test_only_the_player_or_an_admin_changes_a_linked_players_notes(
    hass, deps, clients, hass_ws_client, hass_read_only_user, hass_read_only_access_token, hass_admin_user
):
    entry = await setup(hass, options={**OPTIONS, CONF_PERSON: "person.alex"})
    await hass.async_add_executor_job(add_game, entry.runtime_data.store)
    member = await hass_ws_client(hass, hass_read_only_access_token)
    admin = await hass_ws_client(hass)

    hass.states.async_set("person.alex", "home", {"user_id": hass_admin_user.id})  # Alex is someone else
    assert (await call(member, status="playing"))["error"]["code"] == "unauthorized"
    assert (await call(admin, status="playing"))["success"]

    hass.states.async_set("person.alex", "home", {"user_id": hass_read_only_user.id})  # Alex is this member
    assert (await call(member, status="beaten"))["success"]

    hass.states.async_set("person.alex", "home", {})  # a person with no user: the household's
    assert (await call(member, status="dropped"))["success"]


async def test_an_unlinked_player_is_the_households(hass, deps, clients, hass_ws_client, hass_read_only_access_token):
    entry = await setup(hass)
    await hass.async_add_executor_job(add_game, entry.runtime_data.store)
    member = await hass_ws_client(hass, hass_read_only_access_token)
    assert (await call(member, status="wishlist"))["result"]["notes"]["status"] == "wishlist"


def test_currency_stays_with_the_copy_on_export_and_partial_updates(store):
    add_game(store)
    store.set_notes(STEAM, "10", "playing", None, "", 0, "CAD")
    store.update_notes(STEAM, "10", status="completed")
    assert store.games()[0]["currency"] == "CAD"
    rows = store.export()["notes"]
    store.set_notes(STEAM, "10", None, None, "", None)
    assert store.import_history({"notes": rows})["notes"] == 1
    assert store.notes(STEAM, "10")["currency"] == "CAD"
    store.update_notes(STEAM, "10", price=None)
    assert store.notes(STEAM, "10")["currency"] is None
