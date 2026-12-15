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
    assert review["minutes"] == 120 + 60 + 30 + 90 + 40
    assert review["estimated_minutes"] == 100
    assert review["previous_minutes"] == 300
    assert sum(review["story_seconds"].values()) == 340 * 60
    assert "2026-01-10" not in review["story_seconds"]
    assert review["previous_story_seconds"] == {"2025-05-01": 18000}
    assert [g["name"] for g in review["top_games"]] == ["Ember Vale", "Quiet Harbor", "Starfall"]
    assert review["months"][0] == 0 and review["months"][2] == 210 and review["months"][6] == 90
    assert review["longest_streak"] == {"days": 3, "ended": "2026-03-03"}
    assert review["genres"][0] == {"name": "RPG", "minutes": 210}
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
    await ws.send_json_auto_id({"type": f"{DOMAIN}/adjustments", "entry_id": entry.entry_id, "days": 9200})
    result = await ws.receive_json()
    assert result["success"] and isinstance(result["result"], list)
    await ws.send_json_auto_id({"type": f"{DOMAIN}/adjustments", "days": 9201})
    assert (await ws.receive_json())["error"]["code"] == "invalid_format"
    await ws.send_json_auto_id({"type": f"{DOMAIN}/wrapped", "year": 2027})
    assert (await ws.receive_json())["error"]["code"] == "not_found"
    await ws.send_json_auto_id({"type": f"{DOMAIN}/wrapped", "year": 1999})
    assert (await ws.receive_json())["error"]["code"] == "invalid_format"


def test_activity_reconciliation_preserves_history(store: Store):
    """Keep app usage out of gaming stats and keep household screen-time accounting independent."""
    start = ts("2026-12-09 08:00")
    for platform, gid, title, offset, length in (
        (XBOX, "app", "Moonlight UWP", 0, 180),
        (STEAM, "1", "GTA IV", 0, 60),
        (XBOX, "copy", "Grand Theft Auto IV: The Complete Edition", 30, 60),
        (STEAM, "other", "YouTube", 100, 15),
        (STEAM, "2", "Ember Vale", 120, 15),
    ):
        store.upsert_game(platform, gid, name=title, minutes_total=length, last_played=start)
        store.run(
            "INSERT INTO sessions(platform,game_id,name,start,end,open,device) VALUES(?,?,?,?,?,0,'Moonlight')",
            platform,
            gid,
            title,
            start + offset * 60,
            start + (offset + length) * 60,
        )
    store.run("INSERT INTO daily VALUES('xbox','copy','2026-12-09',60,NULL)")
    store.run("INSERT INTO estimates VALUES('steam','1','2026-12-09',90,'evidence')")
    store.upsert_game(STEAM, "431960", name="Localized software", minutes_total=80, last_played=start)
    store.run("INSERT INTO estimates VALUES('steam','431960','2026-09-09',80,'evidence')")
    store.upsert_game(XBOX, "unplaced", name="Untimed", minutes_total=150, last_played=start)
    store.set_meta("estimate_info", {"undated": {XBOX: 150}})
    store.run(
        "INSERT INTO achievements(platform, game_id, ach_id, name, unlocked, unlocked_at, rarity) "
        "VALUES('steam','431960','demo','First render',1,?,1)",
        start,
    )
    before = store.export()
    result = store.year_review(2026)
    assert result["achievements"] == 0 and result["rarest"] is None and store.timeline() == []
    assert result["minutes"] == 105 and result["days_played"] == 1
    assert result["longest_session"]["minutes"] == 60 and result["time_of_day"] == "morning"
    assert result["top_games"][0] == {"name": "GTA IV", "game_id": "1", "minutes": 90, "platform": STEAM}
    assert result["new_games"] == 2
    audit = result["accuracy"]
    assert audit["undated_minutes"] == 150 and audit["estimated_seconds"] == 0
    assert audit["measured_seconds"] == 6300 and audit["overlap_days"] == {"2026-12-09": 1800}
    assert audit["stream_overlap_seconds"] == 6300
    changes = store.adjustments(1)
    assert sorted((row["platform"], row["kind"], row["seconds"]) for row in changes) == [
        (STEAM, "excluded", 900),
        (XBOX, "excluded", 10800),
        (XBOX, "overlap", 1800),
    ]
    assert {r["day"] for r in changes} == {"2026-12-09"}
    assert sum(r["seconds"] for r in store.adjustments(365) if r["kind"] == "excluded_estimate") == 4800
    assert len(audit["games"][0]["copies"]) == 2
    assert audit["missing"] == [{"platform": XBOX, "game_id": "unplaced", "name": "Untimed", "last_day": "2026-12-09"}]
    assert {x["name"] for x in audit["excluded"]} == {"Localized software", "YouTube", "Moonlight UWP"}
    assert store.week_report(0)["minutes"] == 105
    assert store.month_report(0)["new_games_count"] == 2
    assert sum(sum(hours.values()) for hours in store.hourly_play(start + 4 * 3600).values()) == 105
    snapshot = store.sensor_snapshot()
    assert snapshot["screen_time"]["today"] == 330
    assert snapshot["today"] == 105 and snapshot["top_week"]["minutes"] == 90
    assert store.export() == before


def test_wrapped_clips_simultaneous_sessions_and_comparison_at_leap_day(store: Store):
    start = ts("2024-02-28 23:30")
    for gid, offset, length in (("1", 0, 60), ("2", 5, 10), ("3", 20, 70)):
        store.run(
            "INSERT INTO sessions(platform,game_id,name,start,end,open) VALUES('steam',?,?,?,?,0)",
            gid,
            "Title " + gid,
            start + offset * 60,
            start + (offset + length) * 60,
        )
    store.run("INSERT INTO daily VALUES('steam','1','2023-02-28',10,NULL)")
    store.run("INSERT INTO daily VALUES('steam','1','2023-03-01',20,NULL)")
    store.run("INSERT INTO daily VALUES('steam','1','2024-02-27',2,'pc_history')")
    report = store.year_review(2024, at=ts("2024-02-29 12:00"))
    assert report["previous_minutes"] == 10 and report["minutes"] == 92
    assert report["story_seconds"] == {"2024-02-27": 120, "2024-02-28": 1800, "2024-02-29": 3600}
    assert report["previous_story_seconds"] == {"2023-02-28": 600}
    assert report["accuracy"]["overlap_days"] == {"2024-02-28": 1200, "2024-02-29": 1800}
    assert report["accuracy"]["pc_seconds"] == 120
    assert report["longest_session"]["minutes"] == 60  # later 70-minute session overlaps the first by 40
    assert report["longest_streak"]["days"] == 2 and report["days_played"] == 3


def test_long_date_only_days_remain_visible_without_inventing_times(store: Store):
    store.run("INSERT INTO daily VALUES('steam','1','2026-07-10',1200,'pc_history')")
    report = store.year_review(2026)
    assert report["accuracy"]["long_days"] == {"2026-07-10": 72000}
    assert report["minutes"] == 1200 and report["longest_session"] is None
    assert report["time_of_day"] is None


def test_recap_retains_short_imports_and_clamps_the_import_share(store: Store):
    store.run("INSERT INTO daily VALUES('steam','first','2025-10-01',0.5,'pc_history')")
    assert store.year_review(2025)["minutes"] == 1
    start = ts("2026-10-01 12:00")
    store.run("INSERT INTO daily VALUES('steam','second','2026-10-01',30,'pc_history')")
    for game_id, offset in (("first", 0), ("second", 600)):
        store.run(
            "INSERT INTO sessions(platform,game_id,start,end,open) VALUES('steam',?,?,?,0)",
            game_id,
            start + offset,
            start + offset + 1800,
        )
    result = store.year_review(2026)
    assert result["minutes"] == 40
    assert result["accuracy"]["pc_seconds"] == 600
    assert len(result["accuracy"]["games"]) == 2  # unnamed copies stay separate


def test_story_keeps_subsecond_imports_below_streak_cutoff(store: Store):
    for year in (2025, 2026):
        for day in range(1, 4):
            store.run("INSERT INTO daily VALUES('steam','1',?,?,'pc_history')", f"{year}-01-0{day}", 299.6 / 60)
    report = store.year_review(2026, at=ts("2026-01-10 12:00"))
    assert report["longest_streak"] is None
    for key in ("story_seconds", "previous_story_seconds"):
        assert sorted(report[key].values()) == [299.6] * 3


def test_missing_copies_use_local_activity_day_without_assigning_minutes(store: Store):
    """The late evening here is already January in UTC."""
    for platform, gid, at in (
        (STEAM, "1", "2025-12-31 23:56"),
        (XBOX, "2", "2025-12-31 23:57"),
        (STEAM, "3", "2025-01-01 00:00"),
        (STEAM, "4", "2026-01-01 00:00"),
    ):
        store.upsert_game(platform, gid, name="Quest", minutes_total=90, last_played=ts(at))
    store.run("INSERT INTO daily VALUES('steam','1','2025-12-31',12,NULL)")
    before = store.export()
    review = store.year_review(2025)
    assert review["accuracy"]["missing"] == [
        {"platform": XBOX, "game_id": "2", "name": "Quest", "last_day": "2025-12-31"},
        {"platform": STEAM, "game_id": "3", "name": "Quest", "last_day": "2025-01-01"},
    ]
    assert review["accuracy"]["measured_seconds"] == 720
    assert store.export() == before
