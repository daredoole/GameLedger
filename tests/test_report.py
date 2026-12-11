"""The weekly report: the store's summary, its wording, the Monday event, the action and the blueprint."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import shutil
from typing import Any

from homeassistant.components import automation
from homeassistant.components.device_automation import DeviceAutomationType
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
    async_get_device_automations,
    async_mock_service,
)

from custom_components.game_ledger.const import (
    CONF_DB,
    CONF_IDLE_MINUTES,
    CONF_WEEKLY_REPORT,
    DOMAIN,
    WEEKLY_REPORT,
)
from custom_components.game_ledger.logbook import describe
from custom_components.game_ledger.report import compose
from custom_components.game_ledger.store import Store

from .conftest import DATA, TZ, setup

EVENT = f"{DOMAIN}_{WEEKLY_REPORT}"


async def until_monday(hass: HomeAssistant, clock) -> None:
    """9:00 in New York on each day from Thursday Dec 10 to Monday Dec 14."""
    for day in range(10, 15):
        clock.move_to(f"2026-12-{day} 14:00:00+00:00")
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)  # time listeners run in the background


BLUEPRINT = Path(__file__).parents[1] / "blueprints" / "automation" / "game_ledger" / "weekly_report.yaml"


def ts(day: str, hour: int = 20) -> int:
    return int(datetime.fromisoformat(f"{day}T{hour:02d}:00:00").replace(tzinfo=TZ).timestamp())


def seed(store: Store) -> None:
    """Last week (Nov 30 to Dec 6) and the week before it, around NOW (Wednesday Dec 9)."""
    with store.lock:
        store.db.executemany(
            "INSERT INTO games(platform, game_id, name) VALUES(?,?,?)",
            [("steam", "1", "Alpha"), ("xbox", "2", "Beta"), ("psn", "3", None), ("epic", "4", "Delta")],
        )
        store.db.executemany(
            "INSERT INTO daily(platform, game_id, day, minutes) VALUES(?,?,?,?)",
            [
                ("steam", "1", "2026-11-30", 120),
                ("steam", "1", "2026-12-02", 60),
                ("xbox", "2", "2026-12-02", 90),
                ("psn", "3", "2026-12-06", 30),
                ("epic", "4", "2026-11-25", 200),  # the week before
                ("steam", "1", "2026-12-08", 45),  # this week
            ],
        )
        store.db.executemany(
            "INSERT INTO estimates(platform, game_id, day, minutes, kind) VALUES(?,?,?,?,?)",
            [("steam", "1", "2026-12-01", 500, "evidence")],  # a guess: never in a report
        )
        store.db.executemany(
            "INSERT INTO sessions(platform, game_id, name, start, end, open) VALUES(?,?,?,?,?,0)",
            [
                ("steam", "1", "Alpha", ts("2026-11-30"), ts("2026-11-30") + 7200),
                ("xbox", "2", "Beta", ts("2026-12-02"), ts("2026-12-02") + 5400),
                ("epic", "4", "Delta", ts("2026-11-25"), ts("2026-11-25") + 12000),  # outside the week
            ],
        )
        store.db.executemany(
            "INSERT INTO achievements(platform, game_id, ach_id, unlocked, unlocked_at) VALUES(?,?,?,?,?)",
            [
                ("steam", "1", "a", 1, ts("2026-12-01")),
                ("steam", "1", "b", 1, ts("2026-12-06", 23)),
                ("steam", "1", "c", 1, ts("2026-12-07", 1)),  # this week
                ("xbox", "2", "d", 0, None),
            ],
        )


def test_last_week_in_numbers(store: Store):
    seed(store)
    report = store.week_report()
    assert report == {
        "week_start": "2026-11-30",
        "week_end": "2026-12-06",
        "minutes": 300,
        "previous_minutes": 200,
        "change_minutes": 100,
        "days_played": 3,
        "platforms": [
            {"platform": "steam", "minutes": 180},
            {"platform": "xbox", "minutes": 90},
            {"platform": "psn", "minutes": 30},
        ],
        "top_games": [
            {"platform": "steam", "game_id": "1", "name": "Alpha", "minutes": 180},
            {"platform": "xbox", "game_id": "2", "name": "Beta", "minutes": 90},
            {"platform": "psn", "game_id": "3", "name": None, "minutes": 30},
        ],
        "busiest_day": {"day": "2026-12-02", "weekday": "Wednesday", "minutes": 150},
        "achievements": 2,
        "longest_session": {"platform": "steam", "game_id": "1", "name": "Alpha", "minutes": 120},
    }
    so_far = store.week_report(0)
    assert (so_far["week_start"], so_far["week_end"], so_far["minutes"]) == ("2026-12-07", "2026-12-13", 45)
    assert so_far["achievements"] == 1 and so_far["longest_session"] is None
    empty = store.week_report(10)
    assert empty["minutes"] == 0 and empty["busiest_day"] is None and empty["top_games"] == []


def report(**changes: Any) -> dict[str, Any]:
    base = {
        "week_start": "2026-11-30",
        "minutes": 300,
        "previous_minutes": 200,
        "change_minutes": 100,
        "days_played": 3,
        "top_games": [{"name": "Alpha", "minutes": 180}],
        "busiest_day": {"weekday": "Wednesday", "minutes": 150},
        "achievements": 2,
    }
    return base | changes


@pytest.mark.parametrize(
    ("changes", "player", "weeks_ago", "title", "message"),
    [
        (
            {},
            None,
            1,
            "Your gaming week",
            "5 h of play last week, 1 h 40 min more than the week before. Most played: Alpha (3 h). "
            "Busiest day: Wednesday (2 h 30 min). 2 achievements unlocked.",
        ),
        (
            {"change_minutes": -45, "achievements": 1, "days_played": 1},
            "Alex",
            1,
            "Alex's gaming week",
            "5 h of play last week, 45 min less than the week before. Most played: Alpha (3 h). "
            "1 achievement unlocked.",
        ),
        (
            {"change_minutes": 0, "achievements": 0, "top_games": [{"name": None, "minutes": 30}]},
            None,
            3,
            "Your gaming week",
            "5 h of play the week of 2026-11-30, the same as the week before. Most played: an unknown game (30 min). "
            "Busiest day: Wednesday (2 h 30 min).",
        ),
        (
            {"previous_minutes": 0, "achievements": 0, "days_played": 1},
            None,
            1,
            "Your gaming week",
            "5 h of play last week. Most played: Alpha (3 h).",
        ),
        (
            {"achievements": 0, "days_played": 1},
            None,
            0,
            "Your gaming week",
            "5 h of play this week so far. Most played: Alpha (3 h).",
        ),
        ({"minutes": 0}, None, 1, "Your gaming week", "No games played last week."),
    ],
)
def test_the_message_reads_naturally(changes, player, weeks_ago, title, message):
    assert compose(report(**changes), player, weeks_ago) == (title, message)


async def seeded(hass: HomeAssistant, **kwargs: Any):
    await hass.config.async_set_time_zone("America/New_York")
    entry = await setup(hass, **kwargs)
    await hass.async_add_executor_job(seed, entry.runtime_data.store)
    return entry


async def test_the_report_fires_on_monday_morning(hass: HomeAssistant, deps, clients, clock):
    entry = await seeded(hass)
    events = async_capture_events(hass, EVENT)
    await until_monday(hass, clock)
    assert len(events) == 1  # Monday only
    data = events[0].data
    device = dr.async_get(hass).async_get(data["device_id"])
    assert (DOMAIN, entry.entry_id) in device.identifiers
    assert data["entry_id"] == entry.entry_id and data["player"] is None
    assert (data["week_start"], data["week_end"]) == ("2026-12-07", "2026-12-13")
    assert data["platforms"] == [{"platform": "steam", "minutes": 45, "name": "Steam"}]
    assert data["title"] == "Your gaming week"
    assert data["message"].startswith("45 min of play last week, 4 h 15 min less than the week before.")
    assert describe(events[0]) == {"name": "GameLedger", "message": "weekly report: 45 min of play"}


async def test_the_report_can_be_turned_off(hass: HomeAssistant, deps, clients, clock):
    await seeded(hass, options={CONF_IDLE_MINUTES: 10, CONF_WEEKLY_REPORT: False})
    events = async_capture_events(hass, EVENT)
    await until_monday(hass, clock)
    assert events == []


async def test_a_household_player_gets_their_own_report_without_a_device(hass: HomeAssistant, deps, clients, clock):
    alex = await seeded(hass, data={**DATA, CONF_DB: "game_ledger_alex.db"}, title="Alex", unique_id=f"{DOMAIN}_alex")
    registry = dr.async_get(hass)
    overall = next(d for d in dr.async_entries_for_config_entry(registry, alex.entry_id) if not d.via_device_id)
    registry.async_remove_device(overall.id)  # removed by the user: the event still fires, without a device
    events = async_capture_events(hass, EVENT)
    await until_monday(hass, clock)
    assert [e.data["title"] for e in events] == ["Alex's gaming week"]
    assert "device_id" not in events[0].data
    assert describe(events[0])["name"] == "Alex"


async def test_the_action_returns_any_players_week(hass: HomeAssistant, deps, clients, clock):
    first = await seeded(hass)
    alex = await setup(hass, data={**DATA, CONF_DB: "game_ledger_alex.db"}, title="Alex", unique_id=f"{DOMAIN}_alex")
    result = await hass.services.async_call(DOMAIN, WEEKLY_REPORT, {}, blocking=True, return_response=True)
    assert result["entry_id"] == first.entry_id and result["minutes"] == 300
    result = await hass.services.async_call(
        DOMAIN, WEEKLY_REPORT, {"config_entry_id": alex.entry_id, "weeks_ago": 0}, blocking=True, return_response=True
    )
    assert result["player"] == "Alex" and result["message"] == "No games played this week so far."
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN, WEEKLY_REPORT, {"config_entry_id": "nobody"}, blocking=True, return_response=True
        )
    assert err.value.translation_key == "not_loaded"
    await hass.config_entries.async_unload(first.entry_id)
    await hass.config_entries.async_unload(alex.entry_id)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, WEEKLY_REPORT, {}, blocking=True, return_response=True)


NEW_OVERALL = [
    "monthly_report",
    "record_broken",
    "milestone_reached",
    "goal_reached",
    "time_requested",
    "time_answered",
]


async def test_the_overall_device_offers_the_report_trigger(hass: HomeAssistant, deps, clients):
    entry = await setup(hass)
    registry = dr.async_get(hass)
    overall = next(d for d in dr.async_entries_for_config_entry(registry, entry.entry_id) if not d.via_device_id)
    triggers = await async_get_device_automations(hass, DeviceAutomationType.TRIGGER, overall.id)
    assert [t["type"] for t in triggers if t["domain"] == DOMAIN] == [WEEKLY_REPORT, *NEW_OVERALL]
    calls: list[ServiceCall] = async_mock_service(hass, "test", "report")
    assert await async_setup_component(
        hass,
        automation.DOMAIN,
        {
            automation.DOMAIN: {
                "triggers": {"platform": "device", "domain": DOMAIN, "device_id": overall.id, "type": WEEKLY_REPORT},
                "actions": {"action": "test.report", "data": {"message": "{{ trigger.event.data.message }}"}},
            }
        },
    )
    hass.bus.async_fire(EVENT, {"device_id": overall.id, "message": "hi"})
    hass.bus.async_fire(EVENT, {"device_id": "another", "message": "no"})
    await hass.async_block_till_done()
    assert [c.data["message"] for c in calls] == ["hi"]


# ---- the blueprint ------------------------------------------------------------------------------


def test_the_blueprint_is_valid():
    from homeassistant.components.blueprint import models
    from homeassistant.util.yaml import load_yaml

    blueprint = models.Blueprint(load_yaml(BLUEPRINT), schema=automation.config.AUTOMATION_BLUEPRINT_SCHEMA)
    assert blueprint.name == "GameLedger weekly report"
    assert set(blueprint.inputs) == {"player", "household", "phone", "actions"}


async def run_blueprint(hass: HomeAssistant, **inputs: Any) -> list[ServiceCall]:
    target = Path(hass.config.path("blueprints/automation/game_ledger/weekly_report.yaml"))
    target.parent.mkdir(parents=True, exist_ok=True)
    await hass.async_add_executor_job(shutil.copy, BLUEPRINT, target)
    phone = MockConfigEntry(domain="mobile_app")
    phone.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=phone.entry_id, identifiers={("mobile_app", "p1")}, name="Pixel Nine"
    )
    notified = async_mock_service(hass, "notify", "mobile_app_pixel_nine")
    inputs = {"phone": device.id} | inputs
    assert await async_setup_component(
        hass,
        automation.DOMAIN,
        {automation.DOMAIN: {"use_blueprint": {"path": "game_ledger/weekly_report.yaml", "input": inputs}}},
    )
    await hass.async_block_till_done()
    return notified


async def test_blueprint_sends_the_report_to_the_phone(hass: HomeAssistant):
    notified = await run_blueprint(hass, actions=[{"event": "also", "event_data": {"t": "{{ title }}"}}])
    also = async_capture_events(hass, "also")
    hass.bus.async_fire(EVENT, {"entry_id": "e1", "title": "Your gaming week", "message": "5 h of play last week."})
    await hass.async_block_till_done()
    assert [c.data for c in notified] == [
        {
            "title": "Your gaming week",
            "message": "5 h of play last week.",
            "data": {"tag": "game_ledger_weekly_report", "group": "GameLedger"},
        }
    ]
    assert [e.data for e in also] == [{"t": "Your gaming week"}]


async def test_blueprint_only_for_one_player_and_without_a_phone(hass: HomeAssistant):
    notified = await run_blueprint(hass, player="e2", phone="", actions=[{"event": "also"}])
    also = async_capture_events(hass, "also")
    hass.bus.async_fire(EVENT, {"entry_id": "e1", "title": "t", "message": "m"})
    hass.bus.async_fire(EVENT, {"entry_id": "e2", "title": "t", "message": "m"})
    await hass.async_block_till_done()
    assert notified == [] and len(also) == 1
