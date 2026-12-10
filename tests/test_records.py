"""Personal records and milestones, and their events."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant

from custom_components.game_ledger.const import DOMAIN, MILESTONE_REACHED, RECORD_BROKEN, STEAM, XBOX
from custom_components.game_ledger.records import changes, compute, level, longest_streak
from custom_components.game_ledger.store import Store

from .conftest import TZ, setup


def ts(text: str) -> int:
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ).timestamp())


def session(store: Store, platform: str, game_id: str, name: str, start: str, minutes: int) -> None:
    begin = ts(start)
    store.run(
        "INSERT INTO sessions(platform, game_id, name, start, end, open) VALUES(?,?,?,?,?,0)",
        platform,
        game_id,
        name,
        begin,
        begin + minutes * 60,
    )


def test_level_and_streak():
    assert level(9.9, (10, 25)) == 0 and level(25, (10, 25)) == 25 and level(1e9, (10, 25)) == 25
    assert longest_streak(set()) is None
    days = {"2026-12-01", "2026-12-02", "2026-12-03", "2026-12-05", "2026-12-06", "2026-12-07"}
    assert longest_streak(days) == (3, "2026-12-07")  # the latest of equal runs


def test_nothing_yet(store: Store):
    assert compute(store) == {
        "records": {},
        "milestones": {"total_hours": 0, "achievements": 0, "completed_games": 0, "game_hours": {}},
    }


def test_records_and_milestones_from_tracked_play(store: Store):
    store.upsert_game(STEAM, "10", name="Ember Vale", minutes_total=6100)  # 101 hours
    store.upsert_game(XBOX, "20", name="Quiet Harbor", minutes_total=599)  # under 10 hours
    session(store, STEAM, "10", "Ember Vale", "2026-12-06 20:00", 90)
    session(store, STEAM, "10", "Ember Vale", "2026-12-07 20:00", 150)
    session(store, XBOX, "20", "Quiet Harbor", "2026-12-07 10:00", 30)
    session(store, XBOX, "20", "Quiet Harbor", "2026-12-08 10:00", 4)  # under five minutes: no streak day
    store.run(
        "INSERT INTO sessions(platform, game_id, name, start, end, open) VALUES(?,?,?,?,?,1)",
        STEAM,
        "10",
        "Ember Vale",
        ts("2026-12-09 08:00"),
        ts("2026-12-09 11:00"),
    )  # still open: not a record yet
    unlocked = [{"id": f"a{i}", "unlocked": True, "unlocked_at": ts("2026-12-07 21:00") + i} for i in range(3)] + [
        {"id": "b", "unlocked": True, "unlocked_at": ts("2026-12-06 21:00")},
        {"id": "old", "unlocked": True},
    ]
    store.put_achievements(STEAM, "10", unlocked)
    store.put_achievements(XBOX, "20", [{"id": "x", "unlocked": True, "unlocked_at": 100}])  # all done
    found = compute(store)
    assert found["records"] == {
        "longest_session": {
            "value": 150,
            "unit": "min",
            "platform": STEAM,
            "game_id": "10",
            "game": "Ember Vale",
            "day": "2026-12-07",
        },
        "best_day": {"value": 180, "unit": "min", "day": "2026-12-07"},  # tied with today's open session: the first
        "longest_streak": {"value": 2, "unit": "days", "day": "2026-12-07"},
        "best_unlock_day": {"value": 3, "unit": "achievements", "day": "2026-12-07"},
    }
    assert found["milestones"] == {
        "total_hours": 100,
        "achievements": 0,
        "completed_games": 1,
        "game_hours": {"steam/10": {"level": 100, "platform": STEAM, "game_id": "10", "game": "Ember Vale"}},
    }


def test_changes_since_the_last_look():
    seen: dict[str, Any] = {
        "records": {
            "longest_session": {"value": 100, "unit": "min"},
            "best_day": {"value": 300, "unit": "min", "day": "2026-01-01"},
        },
        "milestones": {"total_hours": 50, "game_hours": {"steam/10": {"level": 25}}},
    }
    found: dict[str, Any] = {
        "records": {
            "longest_session": {"value": 150, "unit": "min", "platform": STEAM, "game_id": "10", "game": "Ember Vale"},
            "best_day": {"value": 300, "unit": "min", "day": "2026-01-01"},  # equal: not beaten
            "longest_streak": {"value": 4, "unit": "days", "day": "2026-12-07"},  # first value: not beaten
        },
        "milestones": {
            "total_hours": 100,
            "achievements": 0,
            "completed_games": 1,
            "game_hours": {
                "steam/10": {"level": 25, "platform": STEAM, "game_id": "10", "game": "Ember Vale"},
                "xbox/20": {"level": 10, "platform": XBOX, "game_id": "20", "game": "Quiet Harbor"},
            },
        },
    }
    assert changes(seen, found) == [
        (
            RECORD_BROKEN,
            {
                "record": "longest_session",
                "value": 150,
                "unit": "min",
                "platform": STEAM,
                "platform_name": "Steam",
                "game_id": "10",
                "game": "Ember Vale",
                "previous": 100,
            },
        ),
        (MILESTONE_REACHED, {"milestone": "total_hours", "value": 100}),
        (MILESTONE_REACHED, {"milestone": "completed_games", "value": 1}),
        (
            MILESTONE_REACHED,
            {
                "milestone": "game_hours",
                "value": 10,
                "game_id": "20",
                "game": "Quiet Harbor",
                "platform": XBOX,
                "platform_name": "Xbox",
            },
        ),
    ]
    assert changes({}, found)[0][1]["milestone"] == "total_hours"  # nothing seen: every level is new


async def test_the_ledger_fires_new_records_once(hass: HomeAssistant, deps, clients, clock):
    entry = await setup(hass)
    ledger, store = entry.runtime_data.ledger, entry.runtime_data.store
    fired: list[Any] = []
    for kind in (RECORD_BROKEN, MILESTONE_REACHED):
        hass.bus.async_listen(f"{DOMAIN}_{kind}", fired.append)
    await hass.async_add_executor_job(session, store, STEAM, "10", "Ember Vale", "2026-12-01 20:00", 60)
    await hass.async_add_executor_job(store.set_meta, "records", None)
    ledger._records_at = 0
    assert await ledger.check_records() == 0  # the first look only remembers
    assert await hass.async_add_executor_job(store.meta, "records")
    await hass.async_add_executor_job(session, store, STEAM, "10", "Ember Vale", "2026-12-08 08:00", 900)
    assert await ledger.check_records() == 0  # too soon after the last look
    clock.tick(600)
    assert await ledger.check_records() >= 1
    await hass.async_block_till_done()
    broken = {e.data["record"]: e for e in fired if e.event_type == f"{DOMAIN}_{RECORD_BROKEN}"}
    assert broken["longest_session"].data["value"] == 900 and broken["best_day"].data["previous"] == 60
    assert broken["best_day"].data["entry_id"] == entry.entry_id and "device_id" in broken["best_day"].data
    state = hass.states.get("event.gameledger_records_and_milestones")
    assert state is not None and state.attributes["event_type"] in (RECORD_BROKEN, MILESTONE_REACHED)
    clock.tick(600)
    assert await ledger.check_records() == 0  # nothing new since
