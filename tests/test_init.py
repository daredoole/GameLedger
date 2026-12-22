"""Setup, unload, entities, panel, websocket commands and diagnostics."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from homeassistant.components import frontend
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.game_ledger import panel
from custom_components.game_ledger.const import (
    CONF_EPIC_TOKEN,
    CONF_IDLE_MINUTES,
    CONF_SHOW_PANEL,
    CONF_SOURCES,
    CONF_STEAM_ID,
    CONF_XBOX_API_KEY,
    DB_FILE,
    EPIC,
    PANEL_URL,
    PSN,
    STEAM,
    XBOX,
)
from custom_components.game_ledger.diagnostics import async_get_config_entry_diagnostics

from .conftest import TOKEN, setup


def entity(hass: HomeAssistant, domain: str, unique_suffix: str) -> str:
    registry = er.async_get(hass)
    entries = [e for e in registry.entities.values() if e.unique_id.endswith(unique_suffix) and e.domain == domain]
    assert len(entries) == 1, unique_suffix
    return entries[0].entity_id


async def test_setup_syncs_and_creates_entities(hass, deps, clients):
    entry = await setup(hass)
    assert entry.state is ConfigEntryState.LOADED
    clients.steam.player.assert_awaited()
    clients.epic.playtime.assert_awaited()
    assert PANEL_URL in hass.data[frontend.DATA_PANELS]

    lifetime = hass.states.get(entity(hass, "sensor", f"{EPIC}_lifetime_play_time"))
    assert float(lifetime.state) == pytest.approx(2.0)  # 120 minutes shown in hours
    assert hass.states.get(entity(hass, "sensor", f"{XBOX}_gamerscore")).state == "12000"
    assert hass.states.get(entity(hass, "sensor", f"{entry.entry_id}_now_playing")).state == "Not playing"
    assert hass.states.get(entity(hass, "binary_sensor", f"{entry.entry_id}_playing")).state == STATE_OFF
    registry = er.async_get(hass)
    assert not [e for e in registry.entities.values() if e.unique_id.endswith(f"{EPIC}_now_playing")]
    assert not [e for e in registry.entities.values() if e.unique_id.endswith(f"{EPIC}_playing")]


async def test_now_playing_and_periodic_sync(hass, deps, clients):
    entry = await setup(hass)
    clients.xbox.presence.return_value = ("1234", "Forza", None)
    entry.runtime_data.ledger.jobs["xbox_presence"].due = 0
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=11))
    await hass.async_block_till_done(wait_background_tasks=True)

    now_playing = hass.states.get(entity(hass, "sensor", f"{entry.entry_id}_now_playing"))
    assert now_playing.state == "Forza"
    assert now_playing.attributes["entity_picture"] == "https://x/c.jpg"
    assert now_playing.attributes["source"] == XBOX and now_playing.attributes["since"]
    xbox_playing = hass.states.get(entity(hass, "sensor", f"{XBOX}_now_playing"))
    assert xbox_playing.state == "Forza" and xbox_playing.attributes["source"] == XBOX
    assert hass.states.get(entity(hass, "binary_sensor", f"{XBOX}_playing")).state == STATE_ON
    steam_playing = hass.states.get(entity(hass, "sensor", f"{STEAM}_now_playing"))
    assert "entity_picture" not in steam_playing.attributes and "since" not in steam_playing.attributes
    assert "entity_picture" not in hass.states.get(entity(hass, "sensor", f"{XBOX}_play_time_today")).attributes

    clients.xbox.presence.reset_mock()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=22))  # presence not due yet
    await hass.async_block_till_done(wait_background_tasks=True)
    clients.xbox.presence.assert_not_awaited()


async def test_sync_button(hass, deps, clients):
    await setup(hass)
    clients.steam.player.reset_mock()
    button = entity(hass, "button", "_sync")
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    clients.steam.player.assert_awaited_once()
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)


async def test_button_while_sync_running(hass, deps, clients):
    entry = await setup(hass)
    clients.steam.player.reset_mock()
    async with entry.runtime_data.ledger.lock:
        await hass.services.async_call("button", "press", {"entity_id": entity(hass, "button", "_sync")}, blocking=True)
    clients.steam.player.assert_not_awaited()


async def test_epic_token_rotation_is_saved_without_reload(hass, deps, clients):
    entry = await setup(hass)
    assert clients.epic.token == TOKEN
    new = {**TOKEN, "refresh_token": "r2"}
    with patch.object(hass.config_entries, "async_reload") as reload:
        await clients.on_token(new)
        await hass.async_block_till_done()
    assert entry.data[CONF_EPIC_TOKEN] == new
    reload.assert_not_called()


async def test_options_reload_and_hide_panel(hass, deps, clients):
    entry = await setup(hass)
    hass.config_entries.async_update_entry(entry, options={CONF_SHOW_PANEL: False, CONF_IDLE_MINUTES: 20})
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.ledger.idle_after == 1200
    assert PANEL_URL not in hass.data[frontend.DATA_PANELS]


async def test_single_source_and_unload_and_remove(hass, deps, clients):
    entry = await setup(hass, data={CONF_SOURCES: [XBOX], CONF_XBOX_API_KEY: "k"}, options={})
    assert PANEL_URL in hass.data[frontend.DATA_PANELS]
    clients.steam.player.assert_not_awaited()
    registry = er.async_get(hass)
    assert not [e for e in registry.entities.values() if f"_{STEAM}_" in e.unique_id]

    db = Path(hass.config.path(DB_FILE))
    assert db.exists()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert PANEL_URL not in hass.data[frontend.DATA_PANELS]
    await hass.config_entries.async_remove(entry.entry_id)
    assert not db.exists()


@pytest.mark.parametrize("expected_lingering_timers", [True])  # a failed unload keeps the schedule
async def test_unload_failure_keeps_store_open(hass, deps, clients):
    entry = await setup(hass)
    with patch.object(hass.config_entries, "async_unload_platforms", return_value=False):
        assert not await hass.config_entries.async_unload(entry.entry_id)
    assert PANEL_URL in hass.data[frontend.DATA_PANELS]
    assert entry.runtime_data.store.one("SELECT 1 AS ok") == {"ok": 1}  # store still open


async def test_panel_registration_is_idempotent(hass, deps):
    await panel.async_register_panel(hass)
    await panel.async_register_panel(hass)
    assert PANEL_URL in hass.data[frontend.DATA_PANELS]
    panel.async_unregister_panel(hass)
    panel.async_unregister_panel(hass)
    assert PANEL_URL not in hass.data[frontend.DATA_PANELS]


async def test_websocket_commands(hass, deps, clients, hass_ws_client):
    entry = await setup(hass)
    client = await hass_ws_client(hass)

    async def call(msg_type: str, **kwargs):
        await client.send_json_auto_id({"type": f"game_ledger/{msg_type}", **kwargs})
        return await client.receive_json()

    summary = (await call("summary"))["result"]
    assert summary["configured"] == {
        STEAM: True,
        XBOX: True,
        PSN: False,
        EPIC: True,
        "nintendo": False,
        "gog": False,
        "retro": False,
        "pc": False,
    }
    assert summary["status"]["epic"]["ok"] is True
    games = (await call("games"))["result"]
    assert {g["platform"] for g in games} == {STEAM, XBOX, EPIC}
    assert (await call("daily", days=30))["success"]
    assert (await call("daily", days=0))["error"]["code"] == "invalid_format"
    assert (await call("timeline"))["result"] == []
    assert (await call("recent", limit=5))["result"] == []
    assert (await call("sessions"))["result"] == []
    detail = (await call("game", platform=EPIC, game_id="Sugar"))["result"]
    assert detail["game"]["name"] == "Rocket League"
    assert (await call("game", platform=EPIC, game_id="nope"))["error"]["code"] == "not_found"
    assert (await call("sync"))["result"] == {"ok": True}
    assert all(job.due == 0 for job in entry.runtime_data.ledger.jobs.values())

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert (await call("summary"))["error"]["code"] == "not_loaded"


async def test_diagnostics_redact_credentials(hass, deps, clients):
    entry = await setup(hass)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    text = str(diag)
    for secret in ("steam-key", "xbox-key", "76561198000000001", "acct", "'r'"):
        assert secret not in text
    assert diag["rows"]["games"] == 3 and diag["status"]["epic"]["ok"] is True
    # Job results can name the account; diagnostics keep only their type.
    assert "Gamer" not in text
    assert diag["status"]["xbox_account"]["result"] == "str"
    assert all(
        "result" not in state or state["result"] in {"str", "int", "NoneType", "dict", "list"}
        for state in diag["status"].values()
    )
    assert diag["options"] == {CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10}


async def test_cards_load_on_every_dashboard_until_the_last_player_unloads(hass, deps, clients, hass_client):
    """The dashboard cards are a frontend module: present while any player is loaded."""
    from custom_components.game_ledger.const import CONF_DB, CONF_IDLE_MINUTES, CONF_SHOW_PANEL
    from custom_components.game_ledger.panel import CARDS_URL

    from .conftest import DATA

    def cards() -> bool:
        return CARDS_URL in hass.data[frontend.DATA_EXTRA_MODULE_URL].urls

    first = await setup(hass, options={CONF_SHOW_PANEL: False, CONF_IDLE_MINUTES: 10})
    assert cards()  # the cards do not depend on the sidebar panel
    second = await setup(
        hass, data={**DATA, CONF_DB: "game_ledger_b.db"}, options={CONF_IDLE_MINUTES: 10}, title="B", unique_id="b"
    )
    assert list(hass.data[frontend.DATA_EXTRA_MODULE_URL].urls).count(CARDS_URL) == 1
    await hass.config_entries.async_unload(first.entry_id)
    assert cards()
    await hass.config_entries.async_unload(second.entry_id)
    assert not cards()
    resp = await (await hass_client()).get(CARDS_URL)
    assert resp.status == 200  # still served: a dashboard cached in a browser does not break
    assert "game-ledger-week-card" in await resp.text()


async def test_removed_sources_lose_their_devices(hass, deps, clients):
    from homeassistant.helpers import device_registry as dr

    from custom_components.game_ledger import async_remove_config_entry_device

    entry = await setup(hass)
    registry = dr.async_get(hass)
    names = lambda: sorted(d.name for d in dr.async_entries_for_config_entry(registry, entry.entry_id))  # noqa: E731
    assert names() == ["Epic Games", "GameLedger", "Steam", "Xbox"]
    xbox = next(d for d in dr.async_entries_for_config_entry(registry, entry.entry_id) if d.name == "Xbox")
    assert not await async_remove_config_entry_device(hass, entry, xbox)  # still in use

    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_SOURCES: [STEAM, EPIC]})
    assert await hass.config_entries.async_reload(entry.entry_id)  # as Reconfigure does
    await hass.async_block_till_done(wait_background_tasks=True)
    assert names() == ["Epic Games", "GameLedger", "Steam"]
    assert await async_remove_config_entry_device(hass, entry, xbox)


async def test_a_failing_job_is_logged_once_and_when_it_is_back(hass, deps, clients, caplog):
    from custom_components.game_ledger.api import ApiError

    entry = await setup(hass)
    ledger = entry.runtime_data.ledger
    job = ledger.jobs["steam_library"]
    clients.steam.owned.side_effect = ApiError("Steam down")
    with caplog.at_level("INFO", logger="custom_components.game_ledger.ledger"):
        await ledger.run_job(job)
        await ledger.run_job(job)
        clients.steam.owned.side_effect = None
        await ledger.run_job(job)
        await ledger.run_job(job)
    lines = [r.getMessage() for r in caplog.records if r.name == "custom_components.game_ledger.ledger"]
    assert lines == ["GameLedger steam_library is unavailable: Steam down", "GameLedger steam_library is back"]


async def test_shared_xbox_upgrade_preserves_other_sources_and_entities(hass, deps, clients, hass_ws_client):
    from .conftest import DATA

    data = {**DATA, "xbox_entry": "retired"}
    data.pop(CONF_XBOX_API_KEY)
    entry = await setup(hass, data=data)
    clients.xbox.account.assert_not_awaited()
    clients.steam.player.assert_awaited()
    clients.epic.playtime.assert_awaited()
    sensor = entity(hass, "sensor", f"{XBOX}_gamerscore")
    assert hass.states.get(sensor) is not None
    playing = entity(hass, "binary_sensor", f"{XBOX}_playing")
    assert hass.states.get(playing).state == "unavailable"
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "game_ledger/summary"})
    summary = (await client.receive_json())["result"]
    assert summary["configured"][XBOX]
    assert summary["status"]["xbox_account"]["action"] == "reauth"
    old_ids = {e.unique_id for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)}
    # Reconnect with a new OpenXBL credential and reload the same player.
    with (
        patch("custom_components.game_ledger.config_flow.validate_steam", return_value=(DATA[CONF_STEAM_ID], None)),
        patch("custom_components.game_ledger.config_flow.XboxClient", return_value=clients.xbox),
    ):
        result = await entry.start_reconfigure_flow(hass)
        configure = hass.config_entries.flow.async_configure
        flow = result["flow_id"]
        await configure(flow, {CONF_SOURCES: DATA[CONF_SOURCES]})
        await configure(flow, {s: "update" for s in DATA[CONF_SOURCES]})
        await configure(flow, {CONF_STEAM_ID: DATA[CONF_STEAM_ID]})
        await configure(flow, {"xbox_method": "openxbl"})
        await configure(flow, {CONF_XBOX_API_KEY: "new"})
        result = await configure(flow, {})
        assert result["reason"] == "reconfigure_successful"
        await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.data == {**DATA, CONF_XBOX_API_KEY: "new"}
    assert old_ids == {e.unique_id for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)}
    assert hass.states.get(sensor).state == "12000"
    assert hass.states.get(playing).state == STATE_OFF
