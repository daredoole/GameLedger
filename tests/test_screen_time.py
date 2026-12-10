"""Screen time: the daily limit, the curfew, their entities and the blueprint."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from pathlib import Path
import shutil
from typing import Any

from homeassistant.components import automation
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util, yaml as yaml_util
import pytest
from pytest_homeassistant_custom_component.common import async_capture_events, async_fire_time_changed

from custom_components.game_ledger.store import Store, in_window

from .conftest import setup

BLUEPRINT = Path(__file__).parents[1] / "blueprints" / "automation" / "game_ledger" / "screen_time.yaml"


@pytest.mark.parametrize(
    ("at", "start", "end", "inside"),
    [
        ("12:00", "09:00", "17:00", True),
        ("17:00", "09:00", "17:00", False),
        ("08:59", "09:00", "17:00", False),
        ("23:30", "21:00", "07:00", True),
        ("06:59", "21:00", "07:00", True),
        ("07:00", "21:00", "07:00", False),
        ("12:00", "21:00", "07:00", False),
        ("12:00", "12:00", "12:00", False),
    ],
)
def test_in_window(at, start, end, inside):
    assert in_window(datetime.fromisoformat(f"2026-12-10T{at}:00"), start, end) is inside


def played_today(store: Store, minutes: int) -> None:
    day = datetime.now(store.tz).strftime("%Y-%m-%d")
    store.daily = lambda *_a, **_k: [  # type: ignore[method-assign]
        {"platform": "steam", "id": "10", "name": "Ember Vale", "day": day, "minutes": minutes}
    ]


def test_limit_and_curfew_in_the_snapshot(store: Store):
    assert store.screen_time() == {"limit": 0, "curfew": False, "curfew_start": "21:00", "curfew_end": "07:00"}
    played_today(store, 45)
    off = store.sensor_snapshot()["screen_time"]
    assert off["remaining"] is None and off["over_limit"] is False and off["curfew_active"] is False

    assert store.set_screen_time(limit=60)["limit"] == 60
    assert store.sensor_snapshot()["screen_time"] == {
        "limit": 60,
        "curfew": False,
        "curfew_start": "21:00",
        "curfew_end": "07:00",
        "today": 45,
        "remaining": 15,
        "over_limit": False,
        "curfew_active": False,
    }
    played_today(store, 75)
    over = store.sensor_snapshot()["screen_time"]
    assert over["remaining"] == 0 and over["over_limit"] is True
    assert store.screen_time_status() == over  # the panel's summary reads the same status
    assert store.summary()["screen_time"] == over

    local = datetime.now(store.tz)
    window = {
        "curfew_start": (local - timedelta(hours=1)).strftime("%H:%M"),
        "curfew_end": (local + timedelta(hours=1)).strftime("%H:%M"),
    }
    store.set_screen_time(**window)
    assert store.sensor_snapshot()["screen_time"]["curfew_active"] is False  # set but not switched on
    store.set_screen_time(curfew=True)
    assert store.sensor_snapshot()["screen_time"]["curfew_active"] is True


async def test_screen_time_entities_change_the_settings(hass: HomeAssistant, deps, clients):
    entry = await setup(hass)
    store = entry.runtime_data.store
    assert hass.states.get("sensor.gameledger_play_time_left_today").state == "unknown"
    assert hass.states.get("binary_sensor.gameledger_over_daily_limit").state == "off"
    assert hass.states.get("binary_sensor.gameledger_curfew_active").state == "off"
    assert hass.states.get("number.gameledger_daily_play_limit").state == "0"
    assert hass.states.get("switch.gameledger_curfew").state == "off"
    assert hass.states.get("time.gameledger_curfew_starts").state == "21:00:00"
    assert hass.states.get("time.gameledger_curfew_ends").state == "07:00:00"

    async def call(domain: str, service: str, entity_id: str, **data: Any) -> None:
        await hass.services.async_call(domain, service, {"entity_id": entity_id, **data}, blocking=True)

    await call("number", "set_value", "number.gameledger_daily_play_limit", value=90)
    assert hass.states.get("number.gameledger_daily_play_limit").state == "90"
    assert hass.states.get("sensor.gameledger_play_time_left_today").state == "90"
    await call("time", "set_value", "time.gameledger_curfew_starts", time="00:00:00")
    await call("time", "set_value", "time.gameledger_curfew_ends", time="23:59:00")
    await call("switch", "turn_on", "switch.gameledger_curfew")
    assert hass.states.get("switch.gameledger_curfew").state == "on"
    assert hass.states.get("binary_sensor.gameledger_curfew_active").state == "on"
    assert await hass.async_add_executor_job(store.screen_time) == {
        "limit": 90,
        "curfew": True,
        "curfew_start": "00:00",
        "curfew_end": "23:59",
    }
    await call("switch", "turn_off", "switch.gameledger_curfew")
    assert hass.states.get("binary_sensor.gameledger_curfew_active").state == "off"

    await hass.async_add_executor_job(lambda: store.set_meta("screen_time", {"curfew_start": None}))
    await entry.runtime_data.coordinator.async_refresh()
    assert hass.states.get("time.gameledger_curfew_starts").state == "unknown"


# ---- the blueprint ------------------------------------------------------------------------------

PLAYING, LEFT, OVER, CURFEW, NOW = (
    "binary_sensor.p",
    "sensor.r",
    "binary_sensor.o",
    "binary_sensor.c",
    "sensor.n",
)


async def run_blueprint(hass: HomeAssistant, grace: int = 0) -> None:
    target = Path(hass.config.path("blueprints/automation/game_ledger/screen_time.yaml"))
    target.parent.mkdir(parents=True, exist_ok=True)
    await hass.async_add_executor_job(shutil.copy, BLUEPRINT, target)
    for entity_id, state in ((PLAYING, "off"), (LEFT, "60"), (OVER, "off"), (CURFEW, "off"), (NOW, "Alpha")):
        hass.states.async_set(entity_id, state)
    assert await async_setup_component(
        hass,
        automation.DOMAIN,
        {
            automation.DOMAIN: {
                "use_blueprint": {
                    "path": "game_ledger/screen_time.yaml",
                    "input": {
                        "playing": PLAYING,
                        "remaining": LEFT,
                        "over_limit": OVER,
                        "curfew": CURFEW,
                        "now_playing": NOW,
                        "warn_minutes": 10,
                        "grace_minutes": grace,
                        "warning_actions": [
                            {"event": "warned", "event_data": {"left": "{{ minutes_left }}", "game": "{{ game }}"}}
                        ],
                        "limit_actions": [{"event": "stopped", "event_data": {"reason": "{{ reason }}"}}],
                    },
                }
            }
        },
    )
    await hass.async_block_till_done()


def test_the_blueprint_is_valid():
    from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
    from homeassistant.components.blueprint import models

    blueprint = models.Blueprint(
        yaml_util.load_yaml(BLUEPRINT), expected_domain="automation", schema=AUTOMATION_BLUEPRINT_SCHEMA
    )
    assert blueprint.name == "GameLedger screen time"
    assert set(blueprint.inputs) >= {"playing", "remaining", "warning_actions", "limit_actions", "grace_minutes"}


async def test_blueprint_warns_while_playing(hass: HomeAssistant):
    await run_blueprint(hass)
    warned = async_capture_events(hass, "warned")
    hass.states.async_set(LEFT, "8")  # running low, but nobody is playing
    await hass.async_block_till_done()
    assert warned == []
    hass.states.async_set(PLAYING, "on")  # starts a game with 8 minutes left
    await hass.async_block_till_done()
    assert [e.data for e in warned] == [{"left": 8, "game": "Alpha"}]
    hass.states.async_set(LEFT, "30")
    hass.states.async_set(LEFT, "5")  # crosses below again during play
    await hass.async_block_till_done()
    assert len(warned) == 2


async def test_blueprint_acts_when_time_is_up_or_curfew_starts(hass: HomeAssistant):
    await run_blueprint(hass)
    stopped = async_capture_events(hass, "stopped")
    hass.states.async_set(PLAYING, "on")
    await hass.async_block_till_done()
    assert stopped == []  # plenty of time left
    hass.states.async_set(OVER, "on")
    await hass.async_block_till_done()
    hass.states.async_set(CURFEW, "on")
    await hass.async_block_till_done()
    assert [e.data["reason"] for e in stopped] == ["limit", "curfew"]
    hass.states.async_set(PLAYING, "off")
    hass.states.async_set(PLAYING, "on")  # starting a game during the curfew acts too
    await hass.async_block_till_done()
    assert len(stopped) == 3


async def test_blueprint_grace_period_spares_a_game_that_was_quit(hass: HomeAssistant):
    await run_blueprint(hass, grace=5)
    stopped = async_capture_events(hass, "stopped")
    hass.states.async_set(PLAYING, "on")
    hass.states.async_set(OVER, "on")
    for _ in range(5):  # let the run reach its grace delay; blocking here would wait out the delay
        await asyncio.sleep(0)
    hass.states.async_set(PLAYING, "off")  # saved and quit in time
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=6))
    await hass.async_block_till_done()
    assert stopped == []


async def test_blueprint_acts_after_the_grace_period_if_still_playing(hass: HomeAssistant):
    await run_blueprint(hass, grace=5)
    stopped = async_capture_events(hass, "stopped")
    hass.states.async_set(PLAYING, "on")
    hass.states.async_set(OVER, "on")
    for _ in range(5):
        await asyncio.sleep(0)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=4))
    for _ in range(5):
        await asyncio.sleep(0)
    assert stopped == []  # still within the grace period
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=6))
    await hass.async_block_till_done()
    assert [e.data["reason"] for e in stopped] == ["limit"]
