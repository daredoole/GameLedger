"""The backlog to-do list."""

from __future__ import annotations

import sqlite3

from homeassistant.components.todo import TodoItem
from homeassistant.core import Context
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.game_ledger.access import may_change_notes
from custom_components.game_ledger.const import CONF_IDLE_MINUTES, CONF_PERSON, CONF_SHOW_PANEL, STEAM, XBOX
from custom_components.game_ledger.store import Store

from .conftest import TZ, setup

GAMES = (
    (STEAM, "10", "Ember Vale", 600),
    (XBOX, "E1", "Ember Vale", 30),
    (STEAM, "11", "Ember Vale II", 5),
    (STEAM, "12", "Quiet Harbor", 0),
    (STEAM, "13", "100%_Orange", 0),
    (STEAM, "14", None, 0),
    (STEAM, "15", "Élan Drift", 0),
)


def seed(store, games=GAMES):
    for platform, gid, name, minutes in games:
        store.run(
            "INSERT OR REPLACE INTO games(platform, game_id, name, minutes_total) VALUES(?,?,?,?)",
            platform,
            gid,
            name,
            minutes,
        )


async def backlog_setup(hass, options=None):
    entry = await setup(hass, options=options)
    store = entry.runtime_data.store

    def fill():
        seed(store)
        store.set_notes(STEAM, "12", "beaten", 5, "Calm seas", None)
        store.set_notes(STEAM, "14", "backlog", None, "", None)

    await hass.async_add_executor_job(fill)
    await entry.runtime_data.coordinator.async_refresh()
    entity_id = er.async_get(hass).async_get_entity_id("todo", "game_ledger", f"{entry.entry_id}_backlog")
    return entry, entity_id


async def items(hass, entity_id):
    result = await hass.services.async_call(
        "todo", "get_items", {"entity_id": entity_id}, blocking=True, return_response=True
    )
    return [(i["summary"], i["status"], i.get("description")) for i in result[entity_id]["items"]]


async def call(hass, service, entity_id, context=None, **data):
    await hass.services.async_call("todo", service, {"entity_id": entity_id, **data}, blocking=True, context=context)


async def test_the_backlog_lists_games_to_play_and_those_finished(hass, deps, clients):
    entry, entity_id = await backlog_setup(hass)
    assert await items(hass, entity_id) == [("14", "needs_action", None), ("Quiet Harbor", "completed", "Calm seas")]
    assert hass.states.get(entity_id).state == "1"

    # Adding by name: the exact name wins, and the most-played platform of a game on two.
    await call(hass, "add_item", entity_id, item="ember vale", description=" Try the bow ")
    store = entry.runtime_data.store
    notes = await hass.async_add_executor_job(store.notes, STEAM, "10")
    assert notes["status"] == "backlog" and notes["notes"] == "Try the bow"
    assert ("Ember Vale", "needs_action", "Try the bow") in await items(hass, entity_id)
    await call(hass, "add_item", entity_id, item="100%")  # wildcards are plain text
    assert (await hass.async_add_executor_job(store.notes, STEAM, "13"))["status"] == "backlog"
    await call(hass, "add_item", entity_id, item="élan drift")  # case-folding beyond ASCII
    assert (await hass.async_add_executor_job(store.notes, STEAM, "15"))["status"] == "backlog"

    # Checked off: beaten; unchecked: back in the backlog; a completed game stays completed.
    await call(hass, "update_item", entity_id, item="Ember Vale", status="completed")
    assert (await hass.async_add_executor_job(store.notes, STEAM, "10"))["status"] == "beaten"
    await call(hass, "update_item", entity_id, item="Ember Vale", status="needs_action", description="Again")
    notes = await hass.async_add_executor_job(store.notes, STEAM, "10")
    assert notes["status"] == "backlog" and notes["notes"] == "Again"
    await hass.async_add_executor_job(lambda: store.update_notes(STEAM, "12", status="completed"))
    await entry.runtime_data.coordinator.async_refresh()
    await call(hass, "update_item", entity_id, item="Quiet Harbor", status="completed", description="")
    notes = await hass.async_add_executor_job(store.notes, STEAM, "12")
    assert notes["status"] == "completed" and notes["notes"] == "" and notes["rating"] == 5
    await call(hass, "update_item", entity_id, item="Quiet Harbor", status="completed")  # nothing changes
    assert (await hass.async_add_executor_job(store.notes, STEAM, "12"))["status"] == "completed"

    # Removed from the list: the status goes, the rest stays.
    await call(hass, "remove_item", entity_id, item=["Quiet Harbor"])
    notes = await hass.async_add_executor_job(store.notes, STEAM, "12")
    assert notes["status"] is None and notes["rating"] == 5
    assert "Quiet Harbor" not in [i[0] for i in await items(hass, entity_id)]


async def test_an_update_from_a_list_that_is_behind_keeps_newer_notes(hass, deps, clients):
    entry, entity_id = await backlog_setup(hass)
    store = entry.runtime_data.store
    # The Games page saves new notes and 100%, and the list has not refreshed yet.
    await hass.async_add_executor_job(store.set_notes, STEAM, "12", "completed", 5, "Newer", None)
    await call(hass, "update_item", entity_id, item="Quiet Harbor", status="completed")
    notes = await hass.async_add_executor_job(store.notes, STEAM, "12")
    assert notes["status"] == "completed" and notes["notes"] == "Newer"
    # Only a change of notes: the status stays as stored.
    await hass.async_add_executor_job(store.set_notes, STEAM, "14", "playing", None, "", None)
    await call(hass, "update_item", entity_id, item="14", description="Later")
    notes = await hass.async_add_executor_job(store.notes, STEAM, "14")
    assert notes["status"] == "playing" and notes["notes"] == "Later"


async def test_games_are_listed_by_when_they_joined_the_backlog(hass, deps, clients, clock):
    _, entity_id = await backlog_setup(hass)
    clock.tick(60)
    await call(hass, "add_item", entity_id, item="Ember Vale")
    clock.tick(60)
    await call(hass, "add_item", entity_id, item="100%_Orange")
    clock.tick(60)
    await call(hass, "update_item", entity_id, item="Ember Vale", description="Edited, not re-added")
    assert [i[0] for i in await items(hass, entity_id)][:3] == ["100%_Orange", "Ember Vale", "14"]


@pytest.mark.parametrize(
    ("item", "key"),
    [("Nowhere Land", "game_not_found"), ("Ember", "game_ambiguous")],
)
async def test_adding_a_game_that_is_not_there_or_not_clear(hass, deps, clients, item, key):
    _, entity_id = await backlog_setup(hass)
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, "add_item", entity_id, item=item)
    assert err.value.translation_key == key


async def test_unknown_items_and_renames_are_refused(hass, deps, clients):
    _, entity_id = await backlog_setup(hass)
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, "update_item", entity_id, item="Quiet Harbor", rename="Quiet Harbor Classic")
    assert err.value.translation_key == "rename_not_supported"
    with pytest.raises(ServiceValidationError):  # Home Assistant: no item with that name
        await call(hass, "remove_item", entity_id, item=["Not here"])


async def test_unknown_uids_are_refused(hass, deps, clients):
    _, entity_id = await backlog_setup(hass)
    entity = hass.data["todo"].get_entity(entity_id)
    with pytest.raises(ServiceValidationError) as err:
        await entity.async_delete_todo_items(["steam:nope"])
    assert err.value.translation_key == "item_not_found"
    with pytest.raises(ServiceValidationError) as err:  # Home Assistant refuses blank names before this
        await entity.async_create_todo_item(TodoItem(summary="  "))
    assert err.value.translation_key == "game_not_found"


async def test_only_the_player_or_an_admin_changes_a_linked_players_list(hass, deps, clients, hass_admin_user):
    options = {CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10, CONF_PERSON: "person.alex"}
    entry, entity_id = await backlog_setup(hass, options=options)
    store = entry.runtime_data.store
    member = await hass.auth.async_create_user("Member", group_ids=["system-users"])
    hass.states.async_set("person.alex", "home", {"user_id": hass_admin_user.id})  # Alex is someone else
    as_member = Context(user_id=member.id)
    for service, data in (
        ("add_item", {"item": "Ember Vale"}),
        ("update_item", {"item": "Quiet Harbor", "status": "needs_action"}),
        ("remove_item", {"item": ["Quiet Harbor"]}),
    ):
        with pytest.raises(ServiceValidationError) as err:
            await call(hass, service, entity_id, context=as_member, **data)
        assert err.value.translation_key == "not_allowed"
    assert await hass.async_add_executor_job(store.notes, STEAM, "10") is None
    assert (await hass.async_add_executor_job(store.notes, STEAM, "12"))["status"] == "beaten"

    await call(hass, "add_item", entity_id, context=Context(user_id=hass_admin_user.id), item="Ember Vale")
    hass.states.async_set("person.alex", "home", {"user_id": member.id})  # Alex is this member
    await call(hass, "remove_item", entity_id, context=as_member, item=["Ember Vale"])
    assert (await hass.async_add_executor_job(store.notes, STEAM, "10")) is None
    hass.states.async_set("person.alex", "home", {"user_id": hass_admin_user.id})
    assert not await may_change_notes(hass, entry, "a-user-that-is-gone")


async def test_saving_notes_in_the_panel_updates_the_list(hass, deps, clients, hass_ws_client):
    _, entity_id = await backlog_setup(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id(
        {"type": "game_ledger/set_notes", "platform": STEAM, "game_id": "11", "status": "backlog"}
    )
    assert (await ws.receive_json())["success"]
    await hass.async_block_till_done()
    assert ("Ember Vale II", "needs_action", None) in await items(hass, entity_id)


def test_an_exact_name_is_found_past_many_longer_ones(store: Store):
    seed(store, [(STEAM, str(i), f"Orbit {i}", 100 - i) for i in range(1, 25)] + [(STEAM, "0", "Orbit", 0)])
    assert [g["game_id"] for g in store.find_games("orbit")] == ["0"]
    assert len(store.find_games("orbit ")) == 20


def test_set_backlog_state_with_nothing_to_change(store: Store):
    seed(store)
    store.set_backlog_state(STEAM, "12", None, None)
    assert store.notes(STEAM, "12") is None


def test_a_050_database_gets_the_backlog_date(tmp_path, clock):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.executescript(
        "CREATE TABLE game_notes(platform TEXT, game_id TEXT, status TEXT, rating INTEGER, notes TEXT, "
        "price REAL, updated INTEGER, PRIMARY KEY(platform, game_id));"
        "INSERT INTO game_notes VALUES('steam','1','backlog',NULL,'',NULL,1234);"
        "PRAGMA user_version=2;"
    )
    db.close()
    store = Store(path, TZ)
    assert store.one("SELECT status_since FROM game_notes")["status_since"] == 1234
    assert store.one("PRAGMA user_version")["user_version"] == 5
    store.close()


def test_a_060_database_gets_the_day_source(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.executescript(
        "CREATE TABLE daily(platform TEXT, game_id TEXT, day TEXT, minutes REAL, PRIMARY KEY(platform, game_id, day));"
        "INSERT INTO daily VALUES('steam','1','2026-12-01',30);"
        "PRAGMA user_version=3;"
    )
    db.close()
    store = Store(path, TZ)
    assert store.one("SELECT source FROM daily") == {"source": None}  # tracked
    assert store.one("PRAGMA user_version")["user_version"] == 5
    store.close()
