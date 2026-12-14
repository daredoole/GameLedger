"""Play streak, achievements this week and most played this week."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.helpers import entity_registry as er

from custom_components.game_ledger.const import STEAM, XBOX
from custom_components.game_ledger.store import Store

from .conftest import TZ, setup

TODAY = datetime(2026, 12, 9, 12, tzinfo=TZ)  # a Wednesday; the frozen clock


def played(store: Store, days_ago: int, minutes: float, platform: str = STEAM, game_id: str = "10") -> None:
    day = (TODAY - timedelta(days=days_ago)).strftime("%Y-%m-%d")
    store.run(
        "INSERT OR REPLACE INTO daily(platform, game_id, day, minutes) VALUES(?,?,?,?)", platform, game_id, day, minutes
    )


def name(store: Store, platform: str, game_id: str, title: str | None) -> None:
    store.run("INSERT OR REPLACE INTO games(platform, game_id, name) VALUES(?,?,?)", platform, game_id, title)


def test_the_streak_counts_days_with_five_minutes(store: Store):
    assert store.sensor_snapshot()["streak"] == 0
    played(store, 1, 30)
    played(store, 2, 4)  # too little: the streak stops here
    played(store, 2, 2, XBOX, "X1")  # ...unless the platforms add up to five
    played(store, 3, 10)
    assert store.sensor_snapshot()["streak"] == 3  # from yesterday, while today has nothing yet
    played(store, 0, 5)
    assert store.sensor_snapshot()["streak"] == 4
    played(store, 5, 60)  # after a gap: not part of it
    assert store.sensor_snapshot()["streak"] == 4


def test_a_long_streak_is_counted_past_the_first_week(store: Store):
    for days_ago in range(100):
        played(store, days_ago, 20)
    assert store.sensor_snapshot()["streak"] == 100
    assert store.play_streak([], TODAY, span=4096) == 0  # the longest span is not extended


def test_the_weeks_top_game_and_unlocks(store: Store):
    snap = store.sensor_snapshot()
    assert snap["top_week"] is None and snap["achievements_week"] == 0
    name(store, STEAM, "10", "Ember Vale")
    name(store, XBOX, "X1", "Quiet Harbor")
    played(store, 0, 30)
    played(store, 1, 50)
    played(store, 2, 80, XBOX, "X1")
    played(store, 3, 500)  # Sunday: last week
    played(store, 1, 70, STEAM, "11")  # no name: its id stands in
    top = store.sensor_snapshot()["top_week"]
    assert top == {"name": "Ember Vale", "platform": STEAM, "game_id": "10", "minutes": 80}
    played(store, 0, 0.4, XBOX, "X1")  # under a minute is not counted
    assert store.sensor_snapshot()["top_week"]["name"] == "Ember Vale"
    played(store, 0, 31, STEAM, "11")  # 101 minutes now
    assert store.sensor_snapshot()["top_week"]["name"] == "11"
    assert (
        Store.top_game(  # unnamed games tied: the id decides, not the order of the rows
            [
                {"platform": "gog", "id": "20", "name": None, "minutes": 30},
                {"platform": "gog", "id": "10", "name": None, "minutes": 30},
            ]
        )["game_id"]
        == "10"
    )

    monday = int(datetime(2026, 12, 7, tzinfo=TZ).timestamp())
    for i, ts in enumerate((monday - 1, monday, monday + 3600)):
        store.run(
            "INSERT INTO achievements(platform, game_id, ach_id, unlocked, unlocked_at) VALUES(?,?,?,?,?)",
            STEAM,
            "10",
            f"a{i}",
            1,
            ts,
        )
    store.run(
        "INSERT INTO achievements(platform, game_id, ach_id, unlocked, unlocked_at) VALUES(?,?,?,?,?)",
        STEAM,
        "10",
        "locked",
        0,
        None,
    )
    assert store.sensor_snapshot()["achievements_week"] == 2


async def test_the_sensors(hass, deps, clients):
    # Not frozen: the coordinator reads the store in an executor thread, which the frozen clock does not reach.
    entry = await setup(hass)
    store = entry.runtime_data.store
    await hass.async_block_till_done(wait_background_tasks=True)  # the first sync is done
    today = datetime.now(store.tz)

    def fill():
        store.run("DELETE FROM daily")
        store.run("DELETE FROM sessions")
        name(store, STEAM, "10", "Ember Vale")
        for days_ago in (0, 1):
            day = (today - timedelta(days=days_ago)).strftime("%Y-%m-%d")
            store.run("INSERT INTO daily(platform, game_id, day, minutes) VALUES(?,?,?,45)", STEAM, "10", day)

    await hass.async_add_executor_job(fill)
    await entry.runtime_data.coordinator.async_refresh()
    registry = er.async_get(hass)

    def state(key):
        entity_id = registry.async_get_entity_id("sensor", "game_ledger", f"{entry.entry_id}_{key}")
        return hass.states.get(entity_id)

    streak = state("play_streak")
    assert streak.state == "2" and streak.attributes["unit_of_measurement"] == "d"
    top = state("most_played_week")
    assert top.state == "Ember Vale"
    week = 90 if today.weekday() else 45  # on a Monday, yesterday was last week
    assert top.attributes["platform"] == STEAM and top.attributes["minutes"] == week
    assert state("achievements_week").state.isdigit()

    await hass.async_add_executor_job(store.run, "DELETE FROM daily")
    await entry.runtime_data.coordinator.async_refresh()
    assert state("most_played_week").state == "unknown"
    assert "platform" not in state("most_played_week").attributes
