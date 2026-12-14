"""Genre and time-of-day mix, this year against last."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant

from custom_components.game_ledger.const import STEAM, XBOX
from custom_components.game_ledger.store import Store, time_of_day

from .conftest import TZ, setup


def ts(text: str) -> int:
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ).timestamp())


def seed(store: Store) -> None:
    for platform, game_id, name in ((STEAM, "1", "Ember Vale"), (XBOX, "2", "Quiet Harbor"), (STEAM, "3", "Starfall")):
        store.run(
            "INSERT INTO games(platform, game_id, name, minutes_total) VALUES(?,?,?,100)", platform, game_id, name
        )
    store.cache("details:steam:1", {"genres": ["Action", "RPG"]})
    store.cache("details:xbox:2", {"genres": ["Puzzle"]})
    store.cache("details:steam:3", None)  # no store page: unknown
    for platform, game_id, day, minutes in (
        (STEAM, "1", "2026-03-01", 120),
        (STEAM, "1", "2025-06-01", 60),
        (STEAM, "1", "2024-05-01", 100),  # before last year
        (XBOX, "2", "2026-12-01", 30),
        (STEAM, "3", "2026-01-05", 45),
    ):
        store.run("INSERT INTO daily(platform, game_id, day, minutes) VALUES(?,?,?,?)", platform, game_id, day, minutes)
    for start, end in (
        ("2026-06-01 18:00", "2026-06-01 23:00"),  # evening 4 h, night 1 h
        ("2026-12-08 07:30", "2026-12-08 08:30"),  # morning
        ("2025-07-01 13:00", "2025-07-01 14:00"),  # afternoon
        ("2024-12-31 23:30", "2025-01-01 00:30"),  # only the new year's half counts
    ):
        store.run(
            "INSERT INTO sessions(platform, game_id, name, start, end, open) VALUES(?,?,?,?,?,0)",
            STEAM,
            "1",
            "Ember Vale",
            ts(start),
            ts(end),
        )


def test_time_of_day():
    assert [time_of_day(h) for h in (4, 5, 11, 12, 16, 17, 21, 22, 23)] == [
        "night",
        "morning",
        "morning",
        "afternoon",
        "afternoon",
        "evening",
        "evening",
        "night",
        "night",
    ]


def test_year_mix(store: Store):
    assert store.year_mix() == [
        {"year": 2026, "genres": {}, "unknown": {}, "tod": {}},
        {"year": 2025, "genres": {}, "unknown": {}, "tod": {}},
    ]
    seed(store)
    this, last = store.year_mix()
    # 120 + 300 (June session) + 60 (December session) minutes of Ember Vale, split between two genres
    assert this["genres"] == {STEAM: {"Action": 240.0, "RPG": 240.0}, XBOX: {"Puzzle": 30.0}}
    assert this["unknown"] == {STEAM: 45.0}
    assert this["tod"] == {STEAM: {"evening": 240.0, "night": 60.0, "morning": 60.0}}
    assert last["genres"] == {STEAM: {"Action": 75.0, "RPG": 75.0}}  # June, July and the New Year's half hour
    assert last["tod"] == {STEAM: {"afternoon": 60.0, "night": 30.0}}
    assert last["unknown"] == {}


def test_genre_queue_waits_after_a_try(store: Store):
    seed(store)
    store.run("INSERT INTO games(platform, game_id, name, minutes_total) VALUES('steam','4','Cold Ridge',900)")
    store.run("INSERT INTO games(platform, game_id, name, minutes_total) VALUES('steam','5','Unplayed',0)")
    assert store.genre_queue((), 5, 0) == []
    assert store.genre_queue((STEAM, XBOX), 5, 0) == [{"platform": STEAM, "game_id": "4"}]
    store.cache("tried:steam:4", True)
    assert store.genre_queue((STEAM,), 5, 0) == []  # tried just now
    assert store.genre_queue((STEAM,), 5, 2**40) == [{"platform": STEAM, "game_id": "4"}]  # long ago


async def test_genres_job_looks_up_the_most_played(hass: HomeAssistant, deps, clients):
    entry = await setup(hass)
    ledger, store = entry.runtime_data.ledger, entry.runtime_data.store
    await hass.async_block_till_done(wait_background_tasks=True)
    await hass.async_add_executor_job(store.run, "DELETE FROM cache")
    clients.steam.details.reset_mock()
    clients.steam.news.reset_mock()
    played: list[Any] = await hass.async_add_executor_job(
        store.q, "SELECT game_id FROM games WHERE platform='steam' AND minutes_total>0 ORDER BY minutes_total DESC"
    )
    assert played
    assert await ledger.fill_genres(limit=1) == 1
    clients.steam.details.assert_awaited_once_with(played[0]["game_id"])
    clients.steam.news.assert_not_awaited()  # genres only need the store page
    assert await hass.async_add_executor_job(store.cached, f"tried:steam:{played[0]['game_id']}", 60) == (True, True)
    summary = await hass.async_add_executor_job(store.summary)
    assert [y["year"] for y in summary["mix"]] == [2026, 2025]


def test_older_reviews_and_precise_pc_imports(store: Store):
    seed(store)
    store.run("INSERT INTO daily VALUES('steam','1','2019-01-01',?,'pc_history')", 71 / 60)
    store.run("INSERT INTO daily VALUES('xbox','2','2019-01-01',2,'pc_history')")
    store.run("INSERT INTO estimates VALUES('steam','1','2021-02-01',6,'evidence')")
    summary = store.summary()
    assert summary["history_years"] == [2026, 2025, 2024, 2021, 2019]
    assert summary["pc_history"] == [
        {"platform": STEAM, "day": "2019-01-01", "games": 1, "seconds": 71},
        {"platform": XBOX, "day": "2019-01-01", "games": 1, "seconds": 120},
    ]
    day = store.daily(9200)[0]
    assert day["pc_seconds"] == 71 and day["minutes"] == 71 / 60
    old = store.year_review(2024)
    assert old["genres"] == [{"name": "Action", "minutes": 65}, {"name": "RPG", "minutes": 65}]
    assert old["time_of_day"] == "night" and old["minutes"] == 130
    assert store.year_review(2019)["time_of_day"] is None
