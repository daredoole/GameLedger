"""Screen time: the daily limit, the curfew, their entities and the blueprint."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from pathlib import Path
import shutil
from typing import Any

from homeassistant.components import automation
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util, yaml as yaml_util
import pytest
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_fire_time_changed,
    async_mock_service,
)
import voluptuous as vol

from custom_components.game_ledger.const import CONF_WORKDAY, DOMAIN
from custom_components.game_ledger.coordinator import free_day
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
    assert store.screen_time() == {
        "limit": 0,
        "weekend_limit": None,
        "curfew": False,
        "curfew_start": "21:00",
        "curfew_end": "07:00",
    }
    played_today(store, 45)
    off = store.sensor_snapshot()["screen_time"]
    assert off["remaining"] is None and off["over_limit"] is False and off["curfew_active"] is False

    assert store.set_screen_time(limit=60)["limit"] == 60
    assert store.sensor_snapshot()["screen_time"] == {
        "limit": 60,
        "weekend_limit": None,
        "curfew": False,
        "curfew_start": "21:00",
        "curfew_end": "07:00",
        "request": None,
        "free_day": False,  # a Wednesday
        "bonus": 0,
        "today_limit": 60,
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
        "weekend_limit": None,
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


async def run_blueprint(hass: HomeAssistant, grace: int = 0, **inputs: Any) -> None:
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
                    }
                    | inputs,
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
    assert set(blueprint.inputs) >= {
        "playing",
        "remaining",
        "warning_actions",
        "limit_actions",
        "grace_minutes",
        "consoles",
        "console_action",
    }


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


def test_days_off_and_bonus_time(store: Store):
    played_today(store, 45)
    store.set_screen_time(limit=60, weekend_limit=180)
    status = store.screen_time_status()
    assert status["free_day"] is False and status["today_limit"] == 60  # a Wednesday
    store.free_today = True  # a holiday by the workday sensor
    status = store.screen_time_status()
    assert status["free_day"] is True and status["today_limit"] == 180 and status["remaining"] == 135
    saturday = datetime(2026, 12, 12, 12, tzinfo=store.tz)
    store.free_today = None
    assert store.screen_time_status(45, saturday)["today_limit"] == 180  # without a sensor, weekends are off
    store.free_today = False
    assert store.screen_time_status(45, saturday)["today_limit"] == 60  # the sensor says it is a school day

    assert store.add_bonus(15) == 15
    assert store.add_bonus(30) == 45
    status = store.screen_time_status()
    assert status["bonus"] == 45 and status["today_limit"] == 105 and status["remaining"] == 60
    assert store.screen_time_status(45, saturday)["bonus"] == 0  # bonus time is for its own day only
    assert store.add_bonus(10_000) == 720  # capped

    store.set_screen_time(limit=0, weekend_limit=None)
    status = store.screen_time_status()
    assert status["today_limit"] == 0 and status["remaining"] is None  # no limit: bonus adds nothing
    store.set_screen_time(limit=60, weekend_limit=0)
    store.free_today = True
    assert store.screen_time_status()["over_limit"] is False  # 0 on days off: no limit then


async def test_weekend_limit_workday_sensor_and_bonus(hass: HomeAssistant, deps, clients, monkeypatch):
    # The executor reads epoch seconds directly. Keep its fallback date on a school day.
    wednesday = datetime(2026, 12, 9, 17, tzinfo=dt_util.UTC)
    monkeypatch.setattr("custom_components.game_ledger.store.now", lambda: int(wednesday.timestamp()))
    hass.states.async_set("binary_sensor.workday", "off")
    entry = await setup(hass, options={CONF_WORKDAY: "binary_sensor.workday"})
    store, coordinator = entry.runtime_data.store, entry.runtime_data.coordinator
    weekend = "number.gameledger_weekend_and_holiday_play_limit"

    async def call(domain: str, service: str, **data: Any) -> Any:
        return await hass.services.async_call(domain, service, data, blocking=True, return_response=domain == DOMAIN)

    await call("number", "set_value", entity_id="number.gameledger_daily_play_limit", value=60)
    assert hass.states.get(weekend).state == "60"  # follows the daily limit until set
    await call("number", "set_value", entity_id=weekend, value=120)
    assert hass.states.get(weekend).state == "120"
    assert coordinator.data["screen_time"]["free_day"] is True
    assert coordinator.data["screen_time"]["today_limit"] == 120
    hass.states.async_set("binary_sensor.workday", "on")
    await coordinator.async_refresh()
    assert coordinator.data["screen_time"]["today_limit"] == 60
    hass.states.async_set("binary_sensor.workday", "unavailable")
    await coordinator.async_refresh()
    assert coordinator.data["screen_time"]["free_day"] is False  # back to weekends (a Wednesday)

    await call("button", "press", entity_id="button.gameledger_add_15_minutes_of_play")
    assert coordinator.data["screen_time"]["bonus"] == 15
    assert await call(DOMAIN, "add_bonus_time", minutes=30) == {"bonus_minutes": 45}
    assert hass.states.get("sensor.gameledger_play_time_left_today").state == str(105 - coordinator.data["today"])
    assert await hass.async_add_executor_job(store.bonus_today, wednesday.astimezone(store.tz)) == 45
    with pytest.raises(vol.Invalid):
        await call(DOMAIN, "add_bonus_time", minutes=0)
    with pytest.raises(ServiceValidationError):
        await call(DOMAIN, "add_bonus_time", minutes=5, config_entry_id="nope")


def test_free_day_without_a_sensor(hass: HomeAssistant):
    assert free_day(hass, None) is None
    assert free_day(hass, "binary_sensor.missing") is None


@pytest.mark.parametrize(
    ("action", "service"), [(None, "media_pause"), ("pause", "media_pause"), ("turn_off", "turn_off")]
)
async def test_blueprint_pauses_the_console(hass: HomeAssistant, action, service):
    calls = async_mock_service(hass, "media_player", service)
    extra = {"console_action": action} if action else {}
    await run_blueprint(hass, consoles=["media_player.xbox", "media_player.ps5"], **extra)
    stopped = async_capture_events(hass, "stopped")
    hass.states.async_set(PLAYING, "on")
    await hass.async_block_till_done()
    hass.states.async_set(OVER, "on")
    await hass.async_block_till_done()
    assert [c.data["entity_id"] for c in calls] == [["media_player.xbox", "media_player.ps5"]]
    assert len(stopped) == 1


async def test_blueprint_goes_on_when_a_console_refuses(hass: HomeAssistant):
    async def refuse(call: ServiceCall) -> None:
        raise HomeAssistantError("the console is asleep")

    hass.services.async_register("media_player", "media_pause", refuse)
    await run_blueprint(hass, consoles=["media_player.xbox"])
    stopped = async_capture_events(hass, "stopped")
    hass.states.async_set(PLAYING, "on")
    await hass.async_block_till_done()
    hass.states.async_set(OVER, "on")
    await hass.async_block_till_done()
    assert len(stopped) == 1


async def test_blueprint_without_consoles_pauses_nothing(hass: HomeAssistant):
    calls = async_mock_service(hass, "media_player", "media_pause")
    await run_blueprint(hass)
    hass.states.async_set(PLAYING, "on")
    await hass.async_block_till_done()
    hass.states.async_set(OVER, "on")
    await hass.async_block_till_done()
    assert calls == []
