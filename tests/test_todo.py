"""The backlog to-do list."""

from __future__ import annotations

from homeassistant.components.todo import TodoItem
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.game_ledger.const import STEAM, XBOX

from .conftest import setup


async def backlog_setup(hass):
    entry = await setup(hass)
    store = entry.runtime_data.store

    def seed():
        for platform, gid, name, minutes in (
            (STEAM, "10", "Hades", 600),
            (XBOX, "H1", "Hades", 30),
            (STEAM, "11", "Hades II", 5),
            (STEAM, "12", "Celeste", 0),
            (STEAM, "13", "100%_Orange", 0),
            (STEAM, "14", None, 0),
        ):
            store.run(
                "INSERT OR REPLACE INTO games(platform, game_id, name, minutes_total) VALUES(?,?,?,?)",
                platform,
                gid,
                name,
                minutes,
            )
        store.set_notes(STEAM, "12", "beaten", 5, "Loved it", None)
        store.set_notes(STEAM, "14", "backlog", None, "", None)

    await hass.async_add_executor_job(seed)
    await entry.runtime_data.coordinator.async_refresh()
    entity_id = er.async_get(hass).async_get_entity_id("todo", "game_ledger", f"{entry.entry_id}_backlog")
    return entry, entity_id


async def items(hass, entity_id):
    result = await hass.services.async_call(
        "todo", "get_items", {"entity_id": entity_id}, blocking=True, return_response=True
    )
    return [(i["summary"], i["status"], i.get("description")) for i in result[entity_id]["items"]]


async def call(hass, service, entity_id, **data):
    await hass.services.async_call("todo", service, {"entity_id": entity_id, **data}, blocking=True)


async def test_the_backlog_lists_games_to_play_and_those_finished(hass, deps, clients):
    entry, entity_id = await backlog_setup(hass)
    assert await items(hass, entity_id) == [("14", "needs_action", None), ("Celeste", "completed", "Loved it")]
    assert hass.states.get(entity_id).state == "1"

    # Adding by name: the exact name wins, and the most-played platform of a game on two.
    await call(hass, "add_item", entity_id, item="hades", description=" Try the bow ")
    store = entry.runtime_data.store
    notes = await hass.async_add_executor_job(store.notes, STEAM, "10")
    assert notes["status"] == "backlog" and notes["notes"] == "Try the bow"
    assert ("Hades", "needs_action", "Try the bow") in await items(hass, entity_id)
    await call(hass, "add_item", entity_id, item="100%")  # wildcards are plain text
    assert (await hass.async_add_executor_job(store.notes, STEAM, "13"))["status"] == "backlog"

    # Checked off: beaten; unchecked: back in the backlog; a completed game stays completed.
    await call(hass, "update_item", entity_id, item="Hades", status="completed")
    assert (await hass.async_add_executor_job(store.notes, STEAM, "10"))["status"] == "beaten"
    await call(hass, "update_item", entity_id, item="Hades", status="needs_action", description="Again")
    notes = await hass.async_add_executor_job(store.notes, STEAM, "10")
    assert notes["status"] == "backlog" and notes["notes"] == "Again"
    await hass.async_add_executor_job(lambda: store.update_notes(STEAM, "12", status="completed"))
    await entry.runtime_data.coordinator.async_refresh()
    await call(hass, "update_item", entity_id, item="Celeste", status="completed", description="")
    notes = await hass.async_add_executor_job(store.notes, STEAM, "12")
    assert notes["status"] == "completed" and notes["notes"] == "" and notes["rating"] == 5

    # Removed from the list: the status goes, the rest stays.
    await call(hass, "remove_item", entity_id, item=["Celeste"])
    notes = await hass.async_add_executor_job(store.notes, STEAM, "12")
    assert notes["status"] is None and notes["rating"] == 5
    assert "Celeste" not in [i[0] for i in await items(hass, entity_id)]


@pytest.mark.parametrize(
    ("item", "key"),
    [("Zelda", "game_not_found"), ("Had", "game_ambiguous")],
)
async def test_adding_a_game_that_is_not_there_or_not_clear(hass, deps, clients, item, key):
    _, entity_id = await backlog_setup(hass)
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, "add_item", entity_id, item=item)
    assert err.value.translation_key == key


async def test_unknown_items_and_renames_are_refused(hass, deps, clients):
    _, entity_id = await backlog_setup(hass)
    with pytest.raises(ServiceValidationError) as err:
        await call(hass, "update_item", entity_id, item="Celeste", rename="Celeste Classic")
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


async def test_saving_notes_in_the_panel_updates_the_list(hass, deps, clients, hass_ws_client):
    _, entity_id = await backlog_setup(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id(
        {"type": "game_ledger/set_notes", "platform": STEAM, "game_id": "11", "status": "backlog"}
    )
    assert (await ws.receive_json())["success"]
    await hass.async_block_till_done()
    assert ("Hades II", "needs_action", None) in await items(hass, entity_id)
