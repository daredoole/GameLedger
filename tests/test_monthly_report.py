"""The monthly report: the store's summary of a calendar month, its wording, the event and the action."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import async_capture_events, async_fire_time_changed

from custom_components.game_ledger.const import CONF_DB, CONF_IDLE_MINUTES, CONF_WEEKLY_REPORT, DOMAIN, MONTHLY_REPORT
from custom_components.game_ledger.logbook import describe
from custom_components.game_ledger.report import compose_month
from custom_components.game_ledger.store import Store

from .conftest import DATA, TZ
from .test_report import seed, seeded

EVENT = f"{DOMAIN}_{MONTHLY_REPORT}"


def at(day: str) -> float:
    return datetime.fromisoformat(f"{day}T12:00:00").replace(tzinfo=TZ).timestamp()


def test_last_month_in_numbers(store: Store):
    seed(store)
    november = store.month_report()
    assert november | {"platforms": None, "top_games": None} == {
        "month": "2026-11",
        "month_start": "2026-11-01",
        "month_end": "2026-11-30",
        "minutes": 320,
        "previous_minutes": 0,
        "change_minutes": 320,
        "days_played": 2,
        "platforms": None,
        "top_games": None,
        "busiest_day": {"day": "2026-11-25", "weekday": "Wednesday", "minutes": 200},
        "achievements": 0,
        "longest_session": {"platform": "epic", "game_id": "4", "name": "Delta", "minutes": 200},
        "new_games": [
            {"platform": "epic", "game_id": "4", "name": "Delta"},
            {"platform": "steam", "game_id": "1", "name": "Alpha"},
        ],
        "new_games_count": 2,
    }
    december = store.month_report(0)
    assert (december["month"], december["month_end"], december["minutes"]) == ("2026-12", "2026-12-31", 225)
    assert december["previous_minutes"] == 320 and december["achievements"] == 3
    assert [g["game_id"] for g in december["new_games"]] == ["2", "3"]


def test_months_cross_the_new_year(store: Store):
    seed(store)
    january = store.month_report(0, at("2027-01-15"))
    assert (january["month_start"], january["month_end"], january["previous_minutes"]) == (
        "2027-01-01",
        "2027-01-31",
        225,
    )
    last_december = store.month_report(12, at("2026-12-09"))
    assert (last_december["month"], last_december["minutes"], last_december["new_games"]) == ("2025-12", 0, [])


def month(**changes: Any) -> dict[str, Any]:
    base = {
        "month_start": "2026-11-01",
        "minutes": 600,
        "previous_minutes": 300,
        "change_minutes": 300,
        "days_played": 4,
        "top_games": [{"name": "Ember Vale", "minutes": 400}],
        "busiest_day": {"weekday": "Saturday", "minutes": 240},
        "achievements": 0,
        "new_games_count": 0,
    }
    return base | changes


def test_the_monthly_message_reads_naturally():
    assert compose_month(month(), None, 1) == (
        "Your gaming month",
        "10 h of play in November, 5 h more than the month before. Most played: Ember Vale (6 h 40 min). "
        "Busiest day: Saturday (4 h).",
    )
    title, message = compose_month(month(change_minutes=-60, new_games_count=1), "Alex", 1)
    assert title == "Alex's gaming month" and "1 h less than the month before" in message
    assert message.endswith("1 new game started.")
    _, message = compose_month(month(change_minutes=0, new_games_count=3), None, 1)
    assert "the same as the month before" in message and message.endswith("3 new games started.")
    _, message = compose_month(month(month_start="2025-11-01", previous_minutes=0), None, 13)
    assert message.startswith("10 h of play in November 2025.")
    _, message = compose_month(month(), None, 0)
    assert message.startswith("10 h of play this month so far.")
    assert compose_month(month(minutes=0), None, 0) == (
        "Your gaming month",
        "No games played this month so far.",
    )


async def until_the_first(hass: HomeAssistant, clock) -> None:
    """9:00 in New York from Wednesday Dec 30 to Saturday Jan 2."""
    for day in ("2026-12-30", "2026-12-31", "2027-01-01", "2027-01-02"):
        clock.move_to(f"{day} 14:00:00+00:00")
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)


async def test_the_report_fires_on_the_first(hass: HomeAssistant, deps, clients, clock):
    entry = await seeded(hass)
    events = async_capture_events(hass, EVENT)
    await until_the_first(hass, clock)
    assert len(events) == 1
    data = events[0].data
    assert data["entry_id"] == entry.entry_id and data["month"] == "2026-12" and "device_id" in data
    assert data["title"] == "Your gaming month"
    assert data["message"].startswith("3 h 45 min of play in December, 1 h 35 min less than the month before.")
    assert describe(events[0]) == {"name": "GameLedger", "message": "monthly report: 3 h 45 min of play"}


async def test_the_monthly_report_follows_the_report_option(hass: HomeAssistant, deps, clients, clock):
    await seeded(hass, options={CONF_IDLE_MINUTES: 10, CONF_WEEKLY_REPORT: False})
    events = async_capture_events(hass, EVENT)
    await until_the_first(hass, clock)
    assert events == []


async def test_the_action_returns_a_month(hass: HomeAssistant, deps, clients, clock):
    entry = await seeded(hass)
    result = await hass.services.async_call(DOMAIN, MONTHLY_REPORT, {}, blocking=True, return_response=True)
    assert result["entry_id"] == entry.entry_id and result["month"] == "2026-11" and result["minutes"] == 320
    result = await hass.services.async_call(
        DOMAIN, MONTHLY_REPORT, {"months_ago": 0}, blocking=True, return_response=True
    )
    assert result["platforms"][0]["name"] and result["message"].startswith("3 h 45 min of play this month so far")


async def test_a_household_player_without_a_device_still_gets_it(hass: HomeAssistant, deps, clients, clock):
    alex = await seeded(hass, data={**DATA, CONF_DB: "game_ledger_alex.db"}, title="Alex", unique_id=f"{DOMAIN}_alex")
    registry = dr.async_get(hass)
    overall = next(d for d in dr.async_entries_for_config_entry(registry, alex.entry_id) if not d.via_device_id)
    registry.async_remove_device(overall.id)
    events = async_capture_events(hass, EVENT)
    await until_the_first(hass, clock)
    assert [e.data["title"] for e in events] == ["Alex's gaming month"]
    assert "device_id" not in events[0].data
