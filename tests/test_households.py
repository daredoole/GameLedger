"""Households: more than one player, each with their own accounts, history, devices and screen time."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.components import frontend
from homeassistant.core import Context, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, intent
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.game_ledger.const import (
    CONF_DB,
    CONF_IDLE_MINUTES,
    CONF_PERSON,
    CONF_PSN_NPSSO,
    CONF_PSN_TOKEN,
    CONF_SHOW_PANEL,
    CONF_SOURCES,
    CONF_TRACK_FRIENDS,
    DB_FILE,
    DOMAIN,
    PANEL_URL,
    PSN,
    STEAM,
)
from custom_components.game_ledger.intents import INTENT_NOW_PLAYING, INTENT_PLAY_TIME

from .conftest import DATA, setup

ALEX_DB = "game_ledger_alex0000001.db"
ALEX = {**DATA, CONF_DB: ALEX_DB}


async def two_players(hass: HomeAssistant, alex_options: dict[str, Any] | None = None) -> tuple[Any, Any]:
    first = await setup(hass)
    options = {CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10, **(alex_options or {})}
    alex = await setup(hass, data=ALEX, options=options, title="Alex", unique_id=f"{DOMAIN}_alex")
    return first, alex


# ---- adding a player ----------------------------------------------------------------------------


async def test_a_second_player_is_named_and_gets_their_own_database(hass: HomeAssistant):
    hass.config.components.update(
        {"application_credentials", "http", "frontend", "panel_custom", "webhook", "websocket_api"}
    )
    MockConfigEntry(domain=DOMAIN, title="GameLedger", unique_id=DOMAIN, data=DATA).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["step_id"] == "player"
    for name, error in (("  ", "name_required"), ("gameledger", "name_taken")):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"name": name})
        assert result["errors"] == {"name": error}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": " Alex ", CONF_PERSON: "person.alex"}
    )
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [PSN]})
    token = {"refresh_token": "r", "account_id": "1"}
    with (
        patch("custom_components.game_ledger.config_flow.PsnClient.sign_in", AsyncMock(return_value=token)),
        patch("custom_components.game_ledger.async_setup_entry", AsyncMock(return_value=True)),
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PSN_NPSSO: "a" * 64})
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY and result["title"] == "Alex"
    created = result["result"]
    assert created.data[CONF_DB].startswith("game_ledger_") and created.data[CONF_DB] != DB_FILE
    assert created.data[CONF_SOURCES] == [PSN] and created.data[CONF_PSN_TOKEN] == token
    assert created.options[CONF_PERSON] == "person.alex"
    assert created.unique_id == f"{DOMAIN}_{created.data[CONF_DB][12:-3]}"

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"name": "Sam"})  # no person
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [PSN]})
    with (
        patch("custom_components.game_ledger.config_flow.PsnClient.sign_in", AsyncMock(return_value=token)),
        patch("custom_components.game_ledger.async_setup_entry", AsyncMock(return_value=True)),
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PSN_NPSSO: "a" * 64})
        await hass.async_block_till_done()
    assert result["title"] == "Sam" and CONF_PERSON not in result["result"].options
    assert result["result"].data[CONF_DB] != created.data[CONF_DB]


async def test_options_link_and_unlink_a_person(hass: HomeAssistant, deps, clients):
    entry = await setup(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10, CONF_TRACK_FRIENDS: True, CONF_PERSON: "person.me"},
    )
    assert entry.options[CONF_PERSON] == "person.me"
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10, CONF_TRACK_FRIENDS: True}
    )
    assert CONF_PERSON not in entry.options
    await hass.async_block_till_done()


# ---- running side by side ------------------------------------------------------------------------


async def test_players_have_separate_history_and_devices(hass: HomeAssistant, deps, clients):
    first, alex = await two_players(hass)
    assert Path(hass.config.path(DB_FILE)).exists() and Path(hass.config.path(ALEX_DB)).exists()
    assert first.runtime_data.store is not alex.runtime_data.store
    names = {d.name for d in dr.async_entries_for_config_entry(dr.async_get(hass), alex.entry_id)}
    assert {"GameLedger Alex", "Alex Steam"} <= names
    names = {d.name for d in dr.async_entries_for_config_entry(dr.async_get(hass), first.entry_id)}
    assert {"GameLedger", "Steam"} <= names  # the first player keeps the names they always had
    assert hass.states.get("sensor.gameledger_play_time_today") is not None
    assert hass.states.get("sensor.gameledger_alex_play_time_today") is not None
    assert hass.states.get("number.gameledger_alex_daily_play_limit") is not None


async def test_the_panel_asks_for_one_player(hass: HomeAssistant, deps, clients, hass_ws_client):
    hass.states.async_set("person.alex", "home", {"entity_picture": "/api/image/alex.png", "user_id": "u-alex"})
    first, alex = await two_players(hass, {CONF_PERSON: "person.alex"})
    client = await hass_ws_client(hass)

    await client.send_json_auto_id({"type": "game_ledger/summary"})
    summary = (await client.receive_json())["result"]
    assert summary["player"] == first.entry_id
    assert summary["players"] == [
        {"entry_id": first.entry_id, "name": "GameLedger", "picture": None, "user_id": None},
        {"entry_id": alex.entry_id, "name": "Alex", "picture": "/api/image/alex.png", "user_id": "u-alex"},
    ]
    await client.send_json_auto_id({"type": "game_ledger/summary", "entry_id": alex.entry_id})
    assert (await client.receive_json())["result"]["player"] == alex.entry_id
    await client.send_json_auto_id({"type": "game_ledger/games", "entry_id": alex.entry_id})
    assert (await client.receive_json())["success"]
    await client.send_json_auto_id({"type": "game_ledger/games", "entry_id": "nobody"})
    assert (await client.receive_json())["error"]["code"] == "not_loaded"


async def test_unloading_one_player_keeps_the_panel_and_assist(hass: HomeAssistant, deps, clients):
    first, alex = await two_players(hass)
    await hass.config_entries.async_unload(alex.entry_id)
    assert PANEL_URL in hass.data[frontend.DATA_PANELS]
    assert INTENT_PLAY_TIME in {h.intent_type for h in intent.async_get(hass)}
    await hass.config_entries.async_unload(first.entry_id)
    assert PANEL_URL not in hass.data[frontend.DATA_PANELS]
    assert INTENT_PLAY_TIME not in {h.intent_type for h in intent.async_get(hass)}


async def test_the_panel_stays_while_any_player_shows_it(hass: HomeAssistant, deps, clients):
    first = await setup(hass, options={CONF_SHOW_PANEL: False, CONF_IDLE_MINUTES: 10})
    alex = await setup(
        hass, data=ALEX, options={CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10}, title="Alex", unique_id="a"
    )
    assert PANEL_URL in hass.data[frontend.DATA_PANELS]
    await hass.config_entries.async_unload(first.entry_id)
    assert PANEL_URL in hass.data[frontend.DATA_PANELS]
    await hass.config_entries.async_unload(alex.entry_id)
    assert PANEL_URL not in hass.data[frontend.DATA_PANELS]


async def test_removing_a_player_deletes_only_their_history(hass: HomeAssistant, deps, clients):
    _first, alex = await two_players(hass)
    await hass.config_entries.async_remove(alex.entry_id)
    await hass.async_block_till_done()
    assert not Path(hass.config.path(ALEX_DB)).exists()
    assert Path(hass.config.path(DB_FILE)).exists()


# ---- Assist knows who is asking ------------------------------------------------------------------


async def ask(hass: HomeAssistant, intent_type: str, user_id: str | None = None, **slots: Any) -> str:
    response = await intent.async_handle(
        hass,
        "test",
        intent_type,
        {key: {"value": value} for key, value in slots.items()},
        context=Context(user_id=user_id),
    )
    return response.speech["plain"]["speech"]


async def test_assist_answers_for_a_player(hass: HomeAssistant, deps, clients):
    hass.states.async_set("person.alex", "home", {"friendly_name": "Alexandra", "user_id": "u-alex"})
    first, alex = await two_players(hass, {CONF_PERSON: "person.alex"})
    platforms = {STEAM: {"today": 30}}
    first.runtime_data.coordinator.data = {"platforms": {STEAM: {"today": 90}}, "playing": "Alpha"}
    alex.runtime_data.coordinator.data = {
        "platforms": platforms,
        "screen_time": {"limit": 60, "remaining": 30, "over_limit": False},
    }
    assert await ask(hass, INTENT_PLAY_TIME) == "You played 1 hour and 30 minutes today."
    assert await ask(hass, INTENT_PLAY_TIME, player="alex") == (
        "Alex played 30 minutes today. Alex has 30 minutes left today."
    )
    assert await ask(hass, INTENT_PLAY_TIME, player="Alexandra", period="week") == "Alex hasn't played this week."
    assert await ask(hass, INTENT_PLAY_TIME, user_id="u-alex") == (
        "You played 30 minutes today. You have 30 minutes left today."
    )
    assert await ask(hass, INTENT_PLAY_TIME, user_id="u-alex", player="Alex") == (
        "You played 30 minutes today. You have 30 minutes left today."
    )
    assert await ask(hass, INTENT_PLAY_TIME, user_id="u-other") == "You played 1 hour and 30 minutes today."
    assert await ask(hass, INTENT_PLAY_TIME, player="Bob") == "I don't know a player called Bob."
    alex.runtime_data.coordinator.data["screen_time"]["over_limit"] = True
    assert (await ask(hass, INTENT_PLAY_TIME, player="Alex")).endswith(" Alex has reached today's limit.")

    assert await ask(hass, INTENT_NOW_PLAYING, name="Alex") == "Alex is not playing anything right now."
    alex.runtime_data.coordinator.data |= {"playing": "Beta", "playing_platform": STEAM}
    assert await ask(hass, INTENT_NOW_PLAYING, name="alexandra") == "Alex is playing Beta on Steam."
    assert await ask(hass, INTENT_NOW_PLAYING, user_id="u-alex") == "You are playing Beta on Steam."
    assert await ask(hass, INTENT_NOW_PLAYING, name="Pal") == "Pal is playing Counter-Strike on Steam."


async def test_preferences_compare_revisions_by_player(hass: HomeAssistant, deps, clients, hass_ws_client):
    first, alex = await two_players(hass)
    laptop, phone = await hass_ws_client(hass), await hass_ws_client(hass)

    async def save(client, entry, expected, version):
        await client.send_json_auto_id(
            {
                "type": "game_ledger/save_preferences",
                "entry_id": entry.entry_id,
                "expected": expected,
                "value": {"version": version, "lists": [], "plans": [{"text": str(version)}]},
            }
        )
        return await client.receive_json()

    assert (await save(laptop, first, 0, 10))["success"]
    assert (await save(phone, alex, 0, 20))["success"]
    assert (await save(phone, first, 0, 30))["result"]["conflict"]["plans"] == [{"text": "10"}]
    assert (await save(phone, first, 10, 10))["error"]["code"] == "invalid_version"
    assert (await save(phone, first, 10, 31))["success"]
    assert (await save(laptop, first, 10, 40))["result"]["conflict"]["version"] == 31
