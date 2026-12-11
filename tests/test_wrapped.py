"""Wrapped: a year in review."""

from __future__ import annotations

from datetime import datetime

from homeassistant.core import HomeAssistant

from custom_components.game_ledger.const import DOMAIN, STEAM, XBOX
from custom_components.game_ledger.store import Store

from .conftest import TZ, setup


def ts(text: str) -> int:
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ).timestamp())


def seed(store: Store) -> None:
    for platform, game_id, name in ((STEAM, "1", "Ember Vale"), (XBOX, "2", "Quiet Harbor"), (STEAM, "3", "Starfall")):
        store.run("INSERT INTO games(platform, game_id, name, minutes_total) VALUES(?,?,?,1)", platform, game_id, name)
    store.cache("details:steam:1", {"genres": ["RPG"]})
    store.cache("details:xbox:2", {"genres": ["Puzzle", "Indie"]})
    for platform, game_id, day, minutes in (
        (STEAM, "1", "2026-03-01", 120),
        (STEAM, "1", "2026-03-02", 60),
        (STEAM, "1", "2026-03-03", 30),
        (XBOX, "2", "2026-07-04", 90),
        (STEAM, "3", "2025-05-01", 300),  # first played last year: not new this year
        (STEAM, "3", "2026-08-01", 40),
    ):
        store.run("INSERT INTO daily(platform, game_id, day, minutes) VALUES(?,?,?,?)", platform, game_id, day, minutes)
    store.run("INSERT INTO estimates(platform, game_id, day, minutes) VALUES('steam','1','2026-01-10',100)")
    store.run(
        "INSERT INTO sessions(platform, game_id, name, start, end, open) VALUES(?,?,?,?,?,0)",
        STEAM,
        "1",
        "Ember Vale",
        ts("2026-03-01 21:00"),
        ts("2026-03-01 23:00"),
    )
    for ach_id, rarity, when in (
        ("a", 12.5, "2026-03-01 22:00"),
        ("b", 1.5, "2026-03-02 22:00"),
        ("c", 0.1, "2025-02-01 10:00"),
    ):
        store.run(
            "INSERT INTO achievements(platform, game_id, ach_id, name, unlocked, unlocked_at, rarity) "
            "VALUES('steam','1',?,?,1,?,?)",
            ach_id,
            f"Feat {ach_id}",
            ts(when),
            rarity,
        )


def test_year_review(store: Store):
    empty = store.year_review(2026)
    assert empty["minutes"] == 0 and empty["longest_streak"] is None and empty["rarest"] is None
    assert empty["genres"] == [] and empty["time_of_day"] is None and empty["new_games"] == 0
    seed(store)
    review = store.year_review(2026)
    assert review["year"] == 2026 and review["partial"] is True
    assert review["minutes"] == 100 + 120 + 60 + 30 + 90 + 40
    assert review["estimated_minutes"] == 100
    assert review["previous_minutes"] == 300
    assert [g["name"] for g in review["top_games"]] == ["Ember Vale", "Quiet Harbor", "Starfall"]
    assert review["months"][0] == 100 and review["months"][2] == 210 and review["months"][6] == 90
    assert review["longest_streak"] == {"days": 3, "ended": "2026-03-03"}
    assert review["genres"][0] == {"name": "RPG", "minutes": 310}
    assert {g["name"] for g in review["genres"][1:]} == {"Indie", "Puzzle"}
    assert review["time_of_day"] == "evening"
    assert review["rarest"]["name"] == "Feat b" and review["rarest"]["game"] == "Ember Vale"
    assert review["new_games"] == 2  # Ember Vale and Quiet Harbor; Starfall began in 2025
    last = store.year_review(2025)
    assert last["partial"] is False and last["minutes"] == 300
    assert last["rarest"]["name"] == "Feat c"
    assert last["genres"] == [] and last["time_of_day"] is None
    old = store.year_review(2020)  # before this year and last: no mix
    assert old["minutes"] == 0 and old["genres"] == []


async def test_wrapped_over_websocket(hass: HomeAssistant, deps, clients, hass_ws_client):
    entry = await setup(hass)
    await hass.async_add_executor_job(seed, entry.runtime_data.store)
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": f"{DOMAIN}/wrapped", "year": 2026})
    answer = await ws.receive_json()
    assert answer["success"] and answer["result"]["year"] == 2026 and answer["result"]["new_games"] >= 2
    await ws.send_json_auto_id({"type": f"{DOMAIN}/wrapped", "year": 2027})
    assert (await ws.receive_json())["error"]["code"] == "not_found"
    await ws.send_json_auto_id({"type": f"{DOMAIN}/wrapped", "year": 1999})
    assert (await ws.receive_json())["error"]["code"] == "invalid_format"
