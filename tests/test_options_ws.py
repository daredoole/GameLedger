"""Options from the Games page's Settings: admins only, checked as the options form checks them."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntryState
import pytest

from custom_components.game_ledger.config_flow import clean_options, current_options
from custom_components.game_ledger.const import (
    CONF_CHORE_MINUTES,
    CONF_DEVICES,
    CONF_IDLE_MINUTES,
    CONF_PERSON,
    CONF_SHOW_PANEL,
    CONF_TRACK_FRIENDS,
    CONF_WEEKLY_REPORT,
    CONF_WORKDAY,
)

from .conftest import setup

OPTIONS = {
    CONF_SHOW_PANEL: True,
    CONF_IDLE_MINUTES: 15,
    CONF_TRACK_FRIENDS: False,
    CONF_WEEKLY_REPORT: True,
    CONF_PERSON: "person.alex",
    CONF_WORKDAY: None,
    "chores": None,
    CONF_CHORE_MINUTES: 20,
    CONF_DEVICES: ["switch.moonlight", "media_player.steam_deck"],
}


async def call(ws: Any, kind: str, **msg: Any) -> dict[str, Any]:
    await ws.send_json_auto_id({"type": f"game_ledger/{kind}", **msg})
    return await ws.receive_json()


def test_defaults_and_cleaning():
    assert current_options({}) == {
        CONF_SHOW_PANEL: True,
        CONF_IDLE_MINUTES: 10,
        CONF_TRACK_FRIENDS: True,
        CONF_WEEKLY_REPORT: True,
        CONF_PERSON: None,
        CONF_WORKDAY: None,
        "chores": None,
        CONF_CHORE_MINUTES: 15,
        CONF_DEVICES: [],
    }
    assert clean_options({**OPTIONS, CONF_DEVICES: [], CONF_IDLE_MINUTES: 15.0}) == {
        CONF_SHOW_PANEL: True,
        CONF_IDLE_MINUTES: 15,
        CONF_TRACK_FRIENDS: False,
        CONF_WEEKLY_REPORT: True,
        CONF_PERSON: "person.alex",
        CONF_CHORE_MINUTES: 20,
    }


async def test_an_admin_reads_and_saves_the_options(hass, deps, clients, hass_ws_client):
    entry = await setup(hass)
    ws = await hass_ws_client(hass)
    reply = await call(ws, "options")
    assert reply["result"]["options"] == current_options(entry.options)

    reply = await call(ws, "set_options", **OPTIONS)
    assert reply["success"], reply
    await hass.async_block_till_done()
    assert dict(entry.options) == clean_options(OPTIONS)
    assert reply["result"]["options"] == current_options(entry.options)
    # GameLedger reloaded with them.
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.options == dict(entry.options)


@pytest.mark.parametrize(
    "bad",
    [
        {CONF_IDLE_MINUTES: 1},
        {CONF_CHORE_MINUTES: 500},
        {CONF_SHOW_PANEL: "yes"},
        {CONF_PERSON: "light.kitchen"},
        {CONF_WORKDAY: "not an entity"},
        {"chores": "person.alex"},
        {CONF_DEVICES: ["light.kitchen"]},
        {CONF_DEVICES: [f"switch.s{i}" for i in range(21)]},
        {"unknown": 1},
    ],
)
async def test_options_are_checked(hass, deps, clients, hass_ws_client, bad):
    entry = await setup(hass)
    before = dict(entry.options)
    ws = await hass_ws_client(hass)
    reply = await call(ws, "set_options", **{**OPTIONS, **bad})
    assert reply["error"]["code"] == "invalid_format"
    assert dict(entry.options) == before


async def test_only_admins_see_or_change_the_options(hass, deps, clients, hass_ws_client, hass_read_only_access_token):
    entry = await setup(hass)
    before = dict(entry.options)
    member = await hass_ws_client(hass, hass_read_only_access_token)
    assert (await call(member, "options"))["error"]["code"] == "unauthorized"
    assert (await call(member, "set_options", **OPTIONS))["error"]["code"] == "unauthorized"
    assert dict(entry.options) == before
