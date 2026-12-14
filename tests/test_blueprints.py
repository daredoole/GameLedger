"""The rare achievement, game started scene and backlog nudge blueprints."""

from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
import shutil
from typing import Any

from homeassistant.components import automation
from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint import models
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.yaml import load_yaml
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
    async_mock_service,
)

ROOT = Path(__file__).parent.parent / "blueprints" / "automation" / "game_ledger"
UNLOCKED, STARTED, ENDED = (
    "game_ledger_achievement_unlocked",
    "game_ledger_session_started",
    "game_ledger_session_ended",
)


@pytest.mark.parametrize(
    ("name", "title", "inputs"),
    [
        ("rare_achievement", "GameLedger rare achievement", {"player", "max_rarity", "phone", "actions"}),
        (
            "game_started_scene",
            "GameLedger game started scene",
            {"title", "player", "platforms", "start_scene", "end_scene", "start_actions", "end_actions"},
        ),
        ("backlog_nudge", "GameLedger backlog nudge", {"backlog", "playing", "at", "weekdays", "phone", "actions"}),
        ("session_energy", "GameLedger session energy", {"player", "platform", "meter", "rate", "actions"}),
        ("more_time", "GameLedger more time", {"player", "phone", "wait"}),
    ],
)
def test_the_blueprints_are_valid(name, title, inputs):
    blueprint = models.Blueprint(load_yaml(ROOT / f"{name}.yaml"), schema=AUTOMATION_BLUEPRINT_SCHEMA)
    assert blueprint.name == title
    assert set(blueprint.inputs) == inputs
    assert blueprint.metadata["source_url"].endswith(f"/blueprints/automation/game_ledger/{name}.yaml")


@pytest.fixture(autouse=True)
async def stop_automations(hass: HomeAssistant):
    """Turn the automations off after each test, so no time trigger is left waiting for tomorrow."""
    yield
    if hass.services.has_service(automation.DOMAIN, "turn_off"):
        await hass.services.async_call(automation.DOMAIN, "turn_off", {"entity_id": "all"}, blocking=True)


async def use(hass: HomeAssistant, name: str, inputs: dict[str, Any]) -> None:
    target = Path(hass.config.path(f"blueprints/automation/game_ledger/{name}.yaml"))
    target.parent.mkdir(parents=True, exist_ok=True)
    await hass.async_add_executor_job(shutil.copy, ROOT / f"{name}.yaml", target)
    assert await async_setup_component(
        hass,
        automation.DOMAIN,
        {automation.DOMAIN: {"use_blueprint": {"path": f"game_ledger/{name}.yaml", "input": inputs}}},
    )
    await hass.async_block_till_done()


def phone(hass: HomeAssistant) -> tuple[str, list[ServiceCall]]:
    entry = MockConfigEntry(domain="mobile_app")
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("mobile_app", "p1")}, name="Pixel Nine"
    )
    return device.id, async_mock_service(hass, "notify", "mobile_app_pixel_nine")


def unlock(hass: HomeAssistant, rarity: Any, entry_id: str = "e1", **data: Any) -> None:
    hass.bus.async_fire(
        UNLOCKED,
        {
            "entry_id": entry_id,
            "platform": "steam",
            "platform_name": "Steam",
            "game": "Ember Vale",
            "achievement": "First light",
            "icon": "https://cdn.example.com/a.png",
            "rarity": rarity,
        }
        | data,
    )


async def test_rare_achievements_go_to_the_phone(hass: HomeAssistant):
    device, notified = phone(hass)
    await use(
        hass,
        "rare_achievement",
        {"phone": device, "max_rarity": 5, "actions": [{"event": "also", "event_data": {"r": "{{ rarity }}"}}]},
    )
    also = async_capture_events(hass, "also")
    unlock(hass, 3.14)
    unlock(hass, 5.0, achievement=None)  # on the line counts; no name
    unlock(hass, 42.0)  # common
    unlock(hass, None)  # rarity unknown
    await hass.async_block_till_done()
    assert [c.data for c in notified] == [
        {
            "title": "Rare achievement in Ember Vale",
            "message": "First light: only 3.1% of Steam players have it.",
            "data": {"image": "https://cdn.example.com/a.png", "group": "GameLedger"},
        },
        {
            "title": "Rare achievement in Ember Vale",
            "message": "An achievement: only 5.0% of Steam players have it.",
            "data": {"image": "https://cdn.example.com/a.png", "group": "GameLedger"},
        },
    ]
    assert [e.data["r"] for e in also] == [3.14, 5.0]


async def test_rare_achievements_for_one_player_without_a_phone(hass: HomeAssistant):
    _, notified = phone(hass)
    await use(hass, "rare_achievement", {"player": "e2", "actions": [{"event": "also"}]})
    also = async_capture_events(hass, "also")
    unlock(hass, 1.0)
    unlock(hass, 1.0, entry_id="e2", icon=None)
    unlock(hass, 9.9, entry_id="e2")  # under the default 10%
    await hass.async_block_till_done()
    assert notified == [] and len(also) == 2


async def test_scenes_follow_the_session(hass: HomeAssistant):
    scenes = async_mock_service(hass, "scene", "turn_on")
    await use(
        hass,
        "game_started_scene",
        {
            "start_scene": "scene.game_on",
            "end_scene": "scene.evening",
            "platforms": ["steam", "xbox"],
            "title": " ember vale ",
            "start_actions": [{"event": "on", "event_data": {"g": "{{ game }}", "p": "{{ platform }}"}}],
            "end_actions": [{"event": "off", "event_data": {"m": "{{ minutes }}"}}],
        },
    )
    on, off = async_capture_events(hass, "on"), async_capture_events(hass, "off")
    base = {"entry_id": "e1", "game": "Ember Vale", "platform": "steam", "platform_name": "Steam"}
    hass.bus.async_fire(STARTED, base)
    hass.bus.async_fire(STARTED, base | {"game": "Another"})
    hass.bus.async_fire(STARTED, base | {"platform": "psn", "platform_name": "PlayStation"})  # not chosen
    hass.bus.async_fire(ENDED, base | {"minutes": 95})
    await hass.async_block_till_done()
    assert [c.data["entity_id"] for c in scenes] == [["scene.game_on"], ["scene.evening"]]
    assert [e.data for e in on] == [{"g": "Ember Vale", "p": "Steam"}]
    assert [e.data for e in off] == [{"m": 95}]


async def test_scenes_for_one_player_and_only_a_start_scene(hass: HomeAssistant):
    scenes = async_mock_service(hass, "scene", "turn_on")
    await use(hass, "game_started_scene", {"player": "e2", "start_scene": "scene.game_on"})
    base = {"game": "Ember Vale", "platform": "pc", "platform_name": "PC"}
    hass.bus.async_fire(STARTED, base | {"entry_id": "e1"})
    hass.bus.async_fire(STARTED, base | {"entry_id": "e2"})
    hass.bus.async_fire(ENDED, base | {"entry_id": "e2", "minutes": 10})
    await hass.async_block_till_done()
    assert [c.data["entity_id"] for c in scenes] == [["scene.game_on"]]


BACKLOG, PLAYING = "todo.gameledger_backlog", "binary_sensor.gameledger_playing"
FRIDAY, MONDAY, NEXT_FRIDAY = 11, 14, 18  # December 2026


def at(day: int, hour: int = 19) -> datetime:
    """Local time in Home Assistant's time zone (set per test)."""
    return datetime(2026, 12, day, hour, 0, 0, tzinfo=dt_util.get_default_time_zone())


async def nudge(hass, freezer, items: list[dict[str, Any]], **inputs: Any):
    freezer.move_to(at(FRIDAY, 18))
    hass.states.async_set(BACKLOG, str(len(items)))
    hass.states.async_set(PLAYING, "off")
    async_mock_service(
        hass,
        "todo",
        "get_items",
        response={BACKLOG: {"items": items}},
        supports_response=SupportsResponse.ONLY,
    )
    device, notified = phone(hass)
    await use(
        hass,
        "backlog_nudge",
        {"backlog": BACKLOG, "playing": PLAYING, "phone": device, "actions": [{"event": "nudged"}]} | inputs,
    )
    return notified, async_capture_events(hass, "nudged")


async def fire_at(hass, freezer, when: datetime) -> None:
    freezer.move_to(when)
    async_fire_time_changed(hass, when)
    await hass.async_block_till_done()


async def test_the_nudge_suggests_a_backlog_game(hass: HomeAssistant, freezer):
    notified, nudged = await nudge(
        hass, freezer, [{"summary": "Ember Vale", "description": "Try the bow", "status": "needs_action"}]
    )
    await fire_at(hass, freezer, at(FRIDAY))
    assert [c.data for c in notified] == [
        {
            "title": "How about Ember Vale?",
            "message": "Try the bow",
            "data": {"tag": "game_ledger_backlog_nudge", "group": "GameLedger"},
        }
    ]
    assert len(nudged) == 1


async def test_the_nudge_without_notes(hass: HomeAssistant, freezer):
    notified, _ = await nudge(hass, freezer, [{"summary": "Quiet Harbor", "status": "needs_action"}])
    await fire_at(hass, freezer, at(FRIDAY))
    assert notified[0].data["message"] == "It has been waiting in your backlog."


async def test_the_nudge_without_a_phone(hass: HomeAssistant, freezer):
    notified, nudged = await nudge(hass, freezer, [{"summary": "Quiet Harbor"}], phone="")
    await fire_at(hass, freezer, at(FRIDAY))
    assert notified == [] and len(nudged) == 1


@pytest.mark.parametrize(
    ("items", "playing", "day"),
    [
        ([{"summary": "Ember Vale"}], "on", FRIDAY),  # already playing
        ([{"summary": "Ember Vale"}], "off", MONDAY),  # a Monday
        ([], "off", FRIDAY),  # nothing in the backlog
    ],
)
async def test_no_nudge(hass: HomeAssistant, freezer, items, playing, day):
    notified, nudged = await nudge(hass, freezer, items)
    hass.states.async_set(PLAYING, playing)
    freezer.move_to(at(day, 18))
    await fire_at(hass, freezer, at(day))
    assert notified == [] and nudged == []


async def test_no_nudge_when_the_list_is_behind(hass: HomeAssistant, freezer):
    notified, nudged = await nudge(hass, freezer, [])
    hass.states.async_set(BACKLOG, "1")  # the count says one, the list has none any more
    await fire_at(hass, freezer, at(FRIDAY))
    assert notified == [] and nudged == []


async def settle() -> None:
    """Let the automation run up to its wait; block_till_done would wait for the answer forever."""
    for _ in range(50):
        await asyncio.sleep(0)


def ask(hass: HomeAssistant, request_id: str, entry_id: str = "e1") -> None:
    hass.bus.async_fire(
        "game_ledger_time_requested",
        {
            "entry_id": entry_id,
            "request_id": request_id,
            "player": "Alex",
            "minutes": 30,
            "today": 95,
            "today_limit": 90,
        },
    )


async def test_more_time_asks_a_parent_and_answers(hass: HomeAssistant, freezer):
    device, notified = phone(hass)
    answers = async_mock_service(hass, "game_ledger", "answer_time_request")
    await use(hass, "more_time", {"phone": device, "player": "e1"})
    ask(hass, "abc")
    ask(hass, "def")
    ask(hass, "zzz", entry_id="e2")  # another player
    await settle()
    assert [c.data["title"] for c in notified] == ["Alex asks for more time"] * 2
    assert notified[0].data["message"] == "30 more minutes? Played 95 min today of 90."
    assert notified[0].data["data"] == {
        "tag": "game_ledger_more_time_abc",
        "group": "GameLedger",
        "actions": [{"action": "GL_APPROVE_abc", "title": "Approve"}, {"action": "GL_DECLINE_abc", "title": "Decline"}],
    }
    hass.bus.async_fire("mobile_app_notification_action", {"action": "GL_APPROVE_nope"})  # not one of these
    hass.bus.async_fire("mobile_app_notification_action", {"action": "GL_DECLINE_def"})
    hass.bus.async_fire("mobile_app_notification_action", {"action": "GL_APPROVE_abc"})
    await settle()
    assert sorted((c.data["request_id"], c.data["approve"]) for c in answers) == [("abc", True), ("def", False)]
    assert answers[0].data["config_entry_id"] == "e1"


async def test_more_time_lapses_without_an_answer(hass: HomeAssistant, freezer):
    device, notified = phone(hass)
    answers = async_mock_service(hass, "game_ledger", "answer_time_request")
    await use(hass, "more_time", {"phone": device, "wait": 5})
    hass.bus.async_fire(
        "game_ledger_time_requested",
        {"entry_id": "e9", "request_id": "q", "player": "Sam", "minutes": 15, "today": 20, "today_limit": 0},
    )
    await settle()
    assert notified[0].data["message"] == "15 more minutes? Played 20 min today."
    freezer.tick(301)
    async_fire_time_changed(hass)
    await settle()
    hass.bus.async_fire("mobile_app_notification_action", {"action": "GL_APPROVE_q"})  # too late
    await settle()
    assert answers == []


async def test_dedicated_session_meter(hass: HomeAssistant):
    sensor = "sensor.console"
    await use(
        hass,
        "session_energy",
        {
            "player": "e1",
            "platform": "steam",
            "meter": sensor,
            "rate": 0.22,
            "actions": [
                {"event": "bill", "event_data": {"cost": "{{ cost }}", "kwh": "{{ kwh }}", "m": "{{ minutes }}"}}
            ],
        },
    )
    bills = async_capture_events(hass, "bill")
    base = {
        "entry_id": "e1",
        "game": "Ember Vale",
        "platform": "steam",
        "game_id": "42",
        "started_at": "2026-12-09T18:00:00Z",
    }
    for value in [1.5, 0.1, "unavailable"]:
        hass.states.async_set(sensor, 1, {"unit_of_measurement": "kWh"})
        hass.bus.async_fire(STARTED, base)
        await settle()
        hass.bus.async_fire(ENDED, base | {"started_at": "2026-12-09T16:00:00Z", "minutes": 1})
        await settle()
        hass.states.async_set(sensor, value, {"unit_of_measurement": "kWh"})
        hass.bus.async_fire(ENDED, base | {"minutes": 30})
        await settle()
    assert [c.data for c in bills] == [{"kwh": 0.5, "cost": 0.11, "m": 30}]


METER = "sensor.console"
PLAY = {
    "entry_id": "e1",
    "game": "Ember Vale",
    "platform": "steam",
    "game_id": "42",
    "started_at": "2026-12-09T18:00:00Z",
}


def reading(hass, value, unit="kWh"):
    hass.states.async_set(METER, value, {"unit_of_measurement": unit})


async def metered_room(hass):
    await use(
        hass,
        "session_energy",
        {
            "player": "e1",
            "platform": "steam",
            "meter": METER,
            "rate": 0.2,
            "actions": [{"event": "bill", "event_data": {"game": "{{ game }}", "kwh": "{{ kwh }}"}}],
        },
    )
    return async_capture_events(hass, "bill")


@pytest.mark.parametrize(("value", "unit"), [(10.2, "kWh"), (0, "kWh"), ("unavailable", "kWh"), (13000, "Wh")])
async def test_invalid_mid_session_reading_cancels_report_even_if_meter_recovers(hass, value, unit):
    bills = await metered_room(hass)
    reading(hass, 10)
    hass.bus.async_fire(STARTED, PLAY)
    await settle()
    for amount, units in [(11, "kWh"), (value, unit), (12, "kWh")]:
        reading(hass, amount, units)
        await settle()
    hass.bus.async_fire(ENDED, PLAY | {"minutes": 15})
    await settle()
    assert not bills


async def test_meter_matches_the_game_and_handles_back_to_back_sessions(hass):
    bills = await metered_room(hass)
    reading(hass, 10)
    hass.bus.async_fire(STARTED, PLAY)
    await settle()
    hass.bus.async_fire(ENDED, PLAY | {"game_id": "other", "minutes": 1})
    await settle()
    reading(hass, 10.5)
    await settle()
    second = PLAY | {"game_id": "43", "game": "New game", "started_at": "2026-12-09T18:15:00Z"}
    hass.bus.async_fire(ENDED, PLAY | {"minutes": 15})
    hass.bus.async_fire(STARTED, second | {"previous_started_at": PLAY["started_at"]})
    await settle()
    reading(hass, 11.5)
    await settle()
    hass.bus.async_fire(ENDED, second | {"minutes": 30})
    await settle()
    assert [e.data for e in bills] == [{"game": "Ember Vale", "kwh": 0.5}, {"game": "New game", "kwh": 1.0}]


async def test_overlapping_session_cannot_claim_the_same_meter_reading(hass):
    bills = await metered_room(hass)
    reading(hass, 10)
    hass.bus.async_fire(STARTED, PLAY)
    await settle()
    overlap = PLAY | {"game": "Other", "game_id": "other", "started_at": "2026-12-09T18:02:00Z"}
    hass.bus.async_fire(STARTED, overlap)
    await settle()
    reading(hass, 11)
    await settle()
    hass.bus.async_fire(ENDED, PLAY | {"minutes": 15})
    await settle()
    reading(hass, 12)
    await settle()
    hass.bus.async_fire(ENDED, overlap | {"minutes": 20})
    await settle()
    assert [e.data for e in bills] == [{"game": "Ember Vale", "kwh": 1.0}]


async def test_meter_reset_attribute_and_unusable_baselines(hass):
    bills = await metered_room(hass)
    for value, unit in [(10, "Wh"), (-1, "kWh"), ("unavailable", "kWh"), (10, "kWh")]:
        reading(hass, value, unit)
        hass.bus.async_fire(STARTED, PLAY)
        await settle()
        hass.states.async_set(METER, 11, {"unit_of_measurement": "kWh", "last_reset": "2026-12-09T18:01:00Z"})
        await settle()
        hass.bus.async_fire(ENDED, PLAY | {"minutes": 5})
        await settle()
    assert not bills
