"""Setup, unload, entities, panel, websocket commands and diagnostics."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from homeassistant.components import frontend
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.game_ledger import panel
from custom_components.game_ledger.const import (
    CONF_EPIC_TOKEN,
    CONF_IDLE_MINUTES,
    CONF_SHOW_PANEL,
    CONF_SOURCES,
    CONF_STEAM_API_KEY,
    CONF_STEAM_ID,
    CONF_XBOX_API_KEY,
    DB_FILE,
    DOMAIN,
    EPIC,
    PANEL_URL,
    STEAM,
    XBOX,
)
from custom_components.game_ledger.diagnostics import async_get_config_entry_diagnostics

from .conftest import stub_epic, stub_steam, stub_xbox

TOKEN = {"refresh_token": "r", "refresh_until": 9999999999, "account_id": "acct", "display_name": "Epic Person"}
DATA = {
    CONF_SOURCES: [STEAM, XBOX, EPIC],
    CONF_STEAM_API_KEY: "steam-key",
    CONF_STEAM_ID: "76561198000000001",
    CONF_XBOX_API_KEY: "xbox-key",
    CONF_EPIC_TOKEN: TOKEN,
}


@pytest.fixture
async def deps(hass: HomeAssistant, tmp_path: Path) -> None:
    """Real http and websocket_api; frontend and panel_custom marked loaded (no frontend build in tests)."""
    hass.config.config_dir = str(tmp_path)
    hass.config.components.update({"frontend", "panel_custom"})
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "websocket_api", {})


@pytest.fixture
def clients():
    """Stub source clients handed to the integration."""
    ns = SimpleNamespace(steam=stub_steam(), xbox=stub_xbox(), epic=stub_epic(), on_token=None)

    def make_epic(session, token, on_token):
        ns.on_token = on_token
        ns.epic.token = token
        return ns.epic

    with (
        patch("custom_components.game_ledger.SteamClient", return_value=ns.steam),
        patch("custom_components.game_ledger.XboxClient", return_value=ns.xbox),
        patch("custom_components.game_ledger.EpicClient", side_effect=make_epic),
    ):
        yield ns


async def setup(hass: HomeAssistant, data=None, options=None) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="GameLedger",
        unique_id=DOMAIN,
        data=data or DATA,
        options={CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10} if options is None else options,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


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
    clients.xbox.presence.return_value = ("1234", "Forza")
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
    assert summary["configured"] == {STEAM: True, XBOX: True, EPIC: True}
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
    assert diag["options"] == {CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10}
