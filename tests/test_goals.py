"""Goals: hours of play per week and games finished per year."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant

from custom_components.game_ledger.const import DOMAIN, GOAL_REACHED, STEAM
from custom_components.game_ledger.store import Store

from .conftest import NOW, TZ, setup


def session(store: Store, game_id: str, start: str, minutes: int) -> None:
    begin = int(datetime.strptime(start, "%Y-%m-%d %H:%M").replace(tzinfo=TZ).timestamp())
    store.run(
        "INSERT INTO sessions(platform, game_id, name, start, end, open) VALUES(?,?,?,?,?,0)",
        STEAM,
        game_id,
        "Ember Vale",
        begin,
        begin + minutes * 60,
    )


def test_goals_start_unset_and_track_progress(store: Store):
    assert store.goals() == {"weekly_hours": 0, "yearly_finished": 0}
    status = store.current_goals()
    assert status["weekly_hours"] == {"target": 0, "current": 0, "progress": None, "period": "2026-W50"}
    assert status["yearly_finished"] == {"target": 0, "current": 0, "progress": None, "period": "2026"}

    assert store.set_goal("weekly_hours", 4) == {"weekly_hours": 4, "yearly_finished": 0}
    store.set_goal("yearly_finished", 4)
    session(store, "10", "2026-12-06 18:00", 120)  # last Sunday: not counted
    session(store, "10", "2026-12-07 20:00", 90)  # this Monday
    store.set_notes(STEAM, "10", "beaten", None, "", None)
    store.set_notes(STEAM, "20", "completed", None, "", None)
    store.set_notes(STEAM, "30", "playing", None, "", None)  # not finished
    status = store.current_goals()
    assert status["weekly_hours"] == {"target": 4, "current": 1.5, "progress": 38, "period": "2026-W50"}
    assert status["yearly_finished"] == {"target": 4, "current": 2, "progress": 50, "period": "2026"}

    session(store, "10", "2026-12-08 20:00", 600)
    assert store.current_goals()["weekly_hours"]["progress"] == 100  # capped
    assert store.sensor_snapshot()["goals"]["weekly_hours"]["current"] == 11.5


async def test_goal_entities_and_event(hass: HomeAssistant, deps, clients, monkeypatch):
    # The snapshot runs in an executor thread, where the test clock can be bypassed.
    monkeypatch.setattr("custom_components.game_ledger.store.now", lambda: int(datetime.fromisoformat(NOW).timestamp()))
    entry = await setup(hass)
    ledger, store = entry.runtime_data.ledger, entry.runtime_data.store
    fired: list[Any] = []
    hass.bus.async_listen(f"{DOMAIN}_{GOAL_REACHED}", fired.append)
    weekly, yearly = "number.gameledger_weekly_play_goal", "number.gameledger_games_to_finish_this_year"
    assert hass.states.get(weekly).state == "0"
    assert hass.states.get("sensor.gameledger_weekly_play_goal").state == "unknown"
    assert await ledger.check_goals() == 0  # no targets

    for entity_id, value in ((weekly, 2), (yearly, 1)):
        await hass.services.async_call("number", "set_value", {"entity_id": entity_id, "value": value}, blocking=True)
    assert hass.states.get(weekly).state == "2"
    assert hass.states.get(weekly).attributes["unit_of_measurement"] == "h"
    assert hass.states.get(yearly).state == "1"
    sensor = hass.states.get("sensor.gameledger_weekly_play_goal")
    assert sensor.state == "0"
    assert sensor.attributes["target"] == 2 and sensor.attributes["period"] == "2026-W50"

    await hass.async_add_executor_job(session, store, "10", "2026-12-08 20:00", 150)
    await hass.async_add_executor_job(store.set_notes, STEAM, "10", "completed", None, "", None)
    assert await ledger.check_goals() == 2
    assert await ledger.check_goals() == 0  # once per period
    await hass.async_block_till_done()
    assert sorted((e.data["goal"], e.data["target"], e.data["period"]) for e in fired) == [
        ("weekly_hours", 2, "2026-W50"),
        ("yearly_finished", 1, "2026"),
    ]
    assert next(e for e in fired if e.data["goal"] == "weekly_hours").data["current"] == 2.5
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.gameledger_yearly_finished_games_goal").state == "100"
