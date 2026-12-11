"""Every player's week together: the household report."""

from __future__ import annotations

from pathlib import Path
import shutil

from homeassistant.components import automation
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_mock_service,
)

from custom_components.game_ledger.const import CONF_DB, CONF_IDLE_MINUTES, CONF_WEEKLY_REPORT, DOMAIN
from custom_components.game_ledger.logbook import describe
from custom_components.game_ledger.report import compose_household

from .conftest import DATA, setup
from .test_report import BLUEPRINT, seeded, until_monday

EVENT = f"{DOMAIN}_household_report"


def player(name: str, minutes: int, previous: int = 0, top: str | None = "Alpha") -> dict:
    return {
        "player": name,
        "minutes": minutes,
        "previous_minutes": previous,
        "change_minutes": minutes - previous,
        "top_game": top,
    }


def test_the_household_in_words():
    players = [
        player("You", 45, 300),
        player("Alex", 600, 480, "Ember Vale"),
        player("Sam", 0),
        player("Kim", 90, 90, None),
    ]
    assert compose_household(players, 1) == (
        "Your household's gaming week",
        "12 h 15 min of play last week. Alex: 10 h (2 h more), mostly Ember Vale."
        " Kim: 1 h 30 min. You: 45 min (4 h 15 min less), mostly Alpha. Sam: no games.",
    )
    assert compose_household(players, 0)[1].startswith("12 h 15 min of play this week so far. Alex: 10 h, mostly")
    assert compose_household(players, 3)[1].startswith("12 h 15 min of play that week.")
    assert compose_household([player("You", 0), player("Alex", 0)], 1)[1] == "No games played last week."


async def test_the_household_report_on_monday(hass: HomeAssistant, deps, clients, clock):
    first = await seeded(hass)
    alex = await seeded(hass, data={**DATA, CONF_DB: "game_ledger_alex.db"}, title="Alex", unique_id=f"{DOMAIN}_alex")
    events = async_capture_events(hass, EVENT)
    await until_monday(hass, clock)
    assert len(events) == 1  # once, from the first player, on Monday only
    data = events[0].data
    assert data["title"] == "Your household's gaming week" and data["minutes"] == 90
    assert [(p["entry_id"], p["player"], p["minutes"], p["top_game"]) for p in data["players"]] == [
        (first.entry_id, "You", 45, "Alpha"),
        (alex.entry_id, "Alex", 45, "Alpha"),
    ]
    assert data["message"].startswith("1 h 30 min of play last week. You: 45 min (4 h 15 min less), mostly Alpha.")
    assert describe(events[0]) == {"name": "GameLedger", "message": "household report: 1 h 30 min of play"}


async def test_no_household_report_for_one_player_or_when_reports_are_off(hass: HomeAssistant, deps, clients, clock):
    await seeded(hass, options={CONF_IDLE_MINUTES: 10, CONF_WEEKLY_REPORT: False})
    events = async_capture_events(hass, EVENT)
    await until_monday(hass, clock)  # one player
    await setup(hass, data={**DATA, CONF_DB: "game_ledger_alex.db"}, title="Alex", unique_id=f"{DOMAIN}_alex")
    clock.move_to("2026-12-21 14:00:00+00:00")  # the next Monday: Alex reports, but is not the first player
    await until_monday(hass, clock)
    assert events == []


async def test_the_household_action(hass: HomeAssistant, deps, clients, clock):
    await seeded(hass)
    await setup(hass, data={**DATA, CONF_DB: "game_ledger_alex.db"}, title="Alex", unique_id=f"{DOMAIN}_alex")
    result = await hass.services.async_call(DOMAIN, "household_report", {}, blocking=True, return_response=True)
    assert [(p["player"], p["minutes"], p["top_game"]) for p in result["players"]] == [
        ("You", 300, "Alpha"),
        ("Alex", 0, None),
    ]
    assert result["message"].endswith("Alex: no games.")
    week = await hass.services.async_call(
        DOMAIN, "household_report", {"weeks_ago": 0}, blocking=True, return_response=True
    )
    assert week["minutes"] == 45


async def run_blueprint(hass: HomeAssistant, **inputs) -> list:
    target = Path(hass.config.path("blueprints/automation/game_ledger/weekly_report.yaml"))
    target.parent.mkdir(parents=True, exist_ok=True)
    await hass.async_add_executor_job(shutil.copy, BLUEPRINT, target)
    phone = MockConfigEntry(domain="mobile_app")
    phone.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=phone.entry_id, identifiers={("mobile_app", "p1")}, name="Pixel Nine"
    )
    notified = async_mock_service(hass, "notify", "mobile_app_pixel_nine")
    assert await async_setup_component(
        hass,
        automation.DOMAIN,
        {
            automation.DOMAIN: {
                "use_blueprint": {"path": "game_ledger/weekly_report.yaml", "input": {"phone": device.id} | inputs}
            }
        },
    )
    await hass.async_block_till_done()
    return notified


async def test_the_blueprint_sends_the_household_report_when_asked(hass: HomeAssistant):
    notified = await run_blueprint(hass, player="e2", household=True)
    hass.bus.async_fire(EVENT, {"title": "Your household's gaming week", "message": "3 h of play last week."})
    hass.bus.async_fire(f"{DOMAIN}_weekly_report", {"entry_id": "e2", "title": "Alex's gaming week", "message": "m"})
    await hass.async_block_till_done()
    assert [(c.data["title"], c.data["data"]["tag"]) for c in notified] == [
        ("Your household's gaming week", "game_ledger_household_report"),
        ("Alex's gaming week", "game_ledger_weekly_report"),
    ]


async def test_the_blueprint_skips_the_household_report_by_default(hass: HomeAssistant):
    notified = await run_blueprint(hass)
    hass.bus.async_fire(EVENT, {"title": "t", "message": "m"})
    await hass.async_block_till_done()
    assert notified == []
