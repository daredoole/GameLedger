"""PC games: entities that are on while a game runs."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest

from custom_components.game_ledger.api import PcClient, pc_game_name
from custom_components.game_ledger.const import CONF_PC_GAMES, CONF_SOURCES, DOMAIN, PC
from custom_components.game_ledger.store import Store

from .conftest import setup

ELDEN = "binary_sensor.system_monitor_process_eldenring_exe"
HADES = "sensor.desktop_hades_running"


def test_game_names_drop_process_wording(hass: HomeAssistant):
    for entity_id, friendly, name in (
        (ELDEN, "System Monitor Process eldenring.exe", "eldenring"),
        (HADES, "Hades is running", "Hades"),
        ("switch.baldurs_gate_3", None, "baldurs gate 3"),
        ("binary_sensor.x", "Process .exe", "binary_sensor.x"),  # nothing left: the entity id
    ):
        hass.states.async_set(entity_id, "on", {"friendly_name": friendly} if friendly else {})
        assert pc_game_name(hass.states.get(entity_id)) == name


async def test_running_games(hass: HomeAssistant):
    client = PcClient(hass, [ELDEN, HADES, "input_boolean.chess", "binary_sensor.gone", "sensor.count"])
    hass.states.async_set(ELDEN, "on", {"friendly_name": "Elden Ring"})
    hass.states.async_set(HADES, "off")
    hass.states.async_set("input_boolean.chess", "unavailable")
    hass.states.async_set("sensor.count", "2", {"friendly_name": "Factorio process"})
    assert client.running() == [{"id": ELDEN, "name": "Elden Ring"}, {"id": "sensor.count", "name": "Factorio"}]
    hass.states.async_set("sensor.count", "0")
    hass.states.async_set(HADES, "Running", {"friendly_name": "Hades"})
    assert client.running() == [{"id": ELDEN, "name": "Elden Ring"}, {"id": HADES, "name": "Hades"}]


def test_running_time_adds_up(store: Store):
    elden = [{"id": ELDEN, "name": "Elden Ring"}]
    assert store.apply_running(PC, elden, 1000, 180) == 0  # the first look starts the clock
    assert store.apply_running(PC, elden, 1090, 180) == 1  # 90 s: one minute, 30 s carried
    assert store.apply_running(PC, elden, 1120, 180) == 1  # 30 + 30 s
    assert store.apply_running(PC, elden, 5000, 180) == 3  # Home Assistant was down: only 3 minutes count
    game = store.one("SELECT * FROM games WHERE platform=? AND game_id=?", PC, ELDEN)
    assert game["minutes_total"] == 5 and game["name"] == "Elden Ring" and game["last_played"] == 5000
    assert store.apply_running(PC, [], 5060, 180) == 0  # stopped: its carried seconds are dropped
    assert store.meta("pc_running") == {"at": 5060, "carry": {}}
    assert store.apply_running(PC, elden, 5000, 180) == 0  # a clock that went back counts nothing


async def test_pc_play_becomes_sessions(hass: HomeAssistant, deps):
    hass.states.async_set(ELDEN, "on", {"friendly_name": "Elden Ring"})
    clock = {"t": 1_796_800_000}
    with (
        patch("custom_components.game_ledger.store.now", lambda: clock["t"]),
        patch("custom_components.game_ledger.ledger.now", lambda: clock["t"]),
    ):
        entry = await setup(hass, data={CONF_SOURCES: [PC], CONF_PC_GAMES: [ELDEN]})
        ledger = entry.runtime_data.ledger
        assert ledger.jobs["pc"].status["result"] == "Elden Ring"
        assert hass.states.get("binary_sensor.pc_games_playing").state == "on"
        for _ in range(5):
            clock["t"] += 60
            await ledger.run_job(ledger.jobs["pc"])
        hass.states.async_set(ELDEN, "off")
        clock["t"] += 60
        await ledger.run_job(ledger.jobs["pc"])
        assert ledger.jobs["pc"].status["result"] is None
        store = entry.runtime_data.store
        assert store.one("SELECT minutes_total m FROM games WHERE game_id=?", ELDEN)["m"] == 5
        assert not store.live()


@pytest.fixture
def loaded(hass: HomeAssistant) -> None:
    hass.config.components.update({"frontend", "panel_custom", "webhook"})


async def test_setup_picks_game_entities(hass: HomeAssistant, loaded):
    with patch("custom_components.game_ledger.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [PC]})
        assert result["step_id"] == PC
        result: dict[str, Any] = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_PC_GAMES: [ELDEN, HADES, ELDEN]}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_SOURCES: [PC], CONF_PC_GAMES: [ELDEN, HADES]}
