"""History store: attribution, sessions, achievements, estimates and read models."""

from __future__ import annotations

from datetime import datetime
import sqlite3
import time
from unittest.mock import patch

import pytest

from custom_components.game_ledger.const import EPIC, STEAM, XBOX
from custom_components.game_ledger.store import Store, distribute, iter_days, month_bounds

from .conftest import TZ

H = 3600
D = 86400


def ts(text: str) -> int:
    """Epoch seconds of a New York wall time."""
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ).timestamp())


def daily_rows(store, **where):
    rows = store.q("SELECT platform, game_id, day, minutes FROM daily ORDER BY day")
    return [r for r in rows if all(r[k] == v for k, v in where.items())]


# ---- helpers ------------------------------------------------------------------------


def test_iter_days_and_month_bounds():
    assert list(iter_days("2024-02-28", "2024-03-01")) == ["2024-02-28", "2024-02-29", "2024-03-01"]
    assert month_bounds("2024-02") == ("2024-02-01", "2024-02-29")
    assert month_bounds("2024-12") == ("2024-12-01", "2024-12-31")


def test_distribute():
    # Two evidence days a week apart share the time with the days between.
    out, left = distribute(100, ["2024-01-01", "2024-01-08"])
    assert set(out) == set(iter_days("2024-01-01", "2024-01-08")) and left == pytest.approx(0)
    assert out["2024-01-01"] > out["2024-01-04"]
    # Busier days weigh more.
    out, _ = distribute(100, {"2024-01-01": 4, "2024-01-02": 1})
    assert out["2024-01-01"] > out["2024-01-02"]
    # One evidence day without a window places nothing.
    assert distribute(100, ["2024-01-01"]) == ({}, 100.0)
    # Far-apart evidence days do not fill the gap; excluded days are skipped.
    out, _ = distribute(10, ["2024-01-01", "2024-03-01", "2024-01-02"], exclude=["2024-01-02"])
    assert set(out) == {"2024-01-01", "2024-03-01"}
    out, _ = distribute(10, ["2024-01-01", "2024-01-04"], exclude=["2024-01-02"])
    assert set(out) == {"2024-01-01", "2024-01-03", "2024-01-04"}
    # A window spreads over every day; per-day caps leave the rest undated.
    out, left = distribute(1000, [], exclude=["2024-01-02"], window=("2024-01-01", "2024-01-03"), day_cap=100)
    assert set(out) == {"2024-01-01", "2024-01-03"} and left == pytest.approx(800)
    assert distribute(0.2, [], window=("2024-01-01", "2024-01-01")) == ({}, 0.2)
    # A session count limits the days: evidence days first, the rest spaced across the window.
    month = ("2024-01-01", "2024-01-30")
    out, left = distribute(300, {"2024-01-20": 2, "2024-01-05": 1}, window=month, day_cap=720, max_days=4)
    assert sorted(out) == ["2024-01-05", "2024-01-09", "2024-01-20", "2024-01-24"] and left == pytest.approx(0)
    out, _ = distribute(300, {"2024-01-20": 2, "2024-01-05": 1, "2024-01-09": 1}, window=month, max_days=2)
    assert sorted(out) == ["2024-01-05", "2024-01-20"]  # the strongest evidence, earliest first on a tie
    out, _ = distribute(60, {}, window=("2024-01-01", "2024-01-03"), max_days=5)  # more sessions than days
    assert len(out) == 3


# ---- primitives -----------------------------------------------------------------------


def test_meta_and_days(store):
    assert store.meta("missing", 5) == 5
    store.set_meta("k", {"a": 1})
    store.set_meta("k", [2])
    assert store.meta("k") == [2]
    assert store.day_of(ts("2026-12-09 00:30")) == "2026-12-09"
    assert store.day_start("2026-12-09") == ts("2026-12-09 00:00")


def test_migration_unwraps_double_encoded_meta(tmp_path):
    path = tmp_path / "imported.db"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
    values = {
        "snapshot": '"{\\"ts\\": 5}"',  # an object encoded twice
        "list": '"[1, 2]"',  # a list encoded twice
        "steam_assets_at": '"1796868217"',  # a timestamp stored as a string
        "label_at": '"soon"',  # not a number: kept
        "xbox_base": '"https://example.invalid/"',  # a plain string: kept
        "xbox_xuid": '"2533274800000000"',  # digits outside an *_at key stay a string
        "number": "7",
    }
    raw.executemany("INSERT INTO meta VALUES(?,?)", values.items())
    raw.commit()
    raw.close()

    db = Store(path, TZ)
    assert db.meta("snapshot") == {"ts": 5}
    assert db.meta("list") == [1, 2]
    assert db.meta("steam_assets_at") == 1796868217
    assert db.meta("label_at") == "soon"
    assert db.meta("xbox_base") == "https://example.invalid/"
    assert db.meta("xbox_xuid") == "2533274800000000"
    assert db.meta("number") == 7
    assert db.one("PRAGMA user_version")["user_version"] == 6
    # Already migrated: a later value that looks double-encoded is left alone.
    db.set_meta("later", "[x]")
    db.close()
    db = Store(path, TZ)
    assert db.meta("later") == "[x]"
    db.close()


def test_upsert_game(store):
    store.upsert_game(STEAM, "10")
    store.upsert_game(STEAM, "10", name="CS", cover_urls=["c"], devices=["PC"], hero_urls=None)
    game = store.games()[0]
    assert game["name"] == "CS" and game["cover"] == ["c"] and game["hero"] == [] and game["devices"] == ["PC"]


def test_record_total_attributes_increases(store):
    store.upsert_game(XBOX, "1")
    t = ts("2026-12-09 11:00")
    assert store.record_total(XBOX, "1", 100, t) == 0  # baseline
    assert store.record_total(XBOX, "1", 100, t + H) == 0  # unchanged
    assert store.record_total(XBOX, "1", 130, t + H) == 30
    assert daily_rows(store) == [{"platform": XBOX, "game_id": "1", "day": "2026-12-09", "minutes": 30}]
    assert store.record_total(XBOX, "1", 50, t + 2 * H) == 0  # reset re-baselines
    assert store.record_total(XBOX, "1", 60, t + 3 * H, discount=20) == 0  # all idle
    assert store.record_total(XBOX, "1", 90, t + 4 * H, discount=10) == 20
    assert store.games()[0]["minutes"] == 90


def test_attribute_splits_at_midnight_and_has_a_floor(store):
    store.attribute(XBOX, "1", ts("2026-12-07 22:00"), ts("2026-12-08 00:30"), 60)
    assert [(r["day"], r["minutes"]) for r in daily_rows(store)] == [("2026-12-07", 30), ("2026-12-08", 30)]
    store.attribute(XBOX, "2", ts("2026-12-08 12:00") - 10, ts("2026-12-08 12:00"), 5)
    assert daily_rows(store, game_id="2")[0]["minutes"] == 5


def test_profile_and_forget(store):
    store.set_profile(XBOX, "Gamer", "https://a", 100)
    store.set_profile(XBOX, "Gamer2")
    profile = store.summary()["profiles"][XBOX]
    assert (profile["name"], profile["avatar_url"], profile["score"]) == ("Gamer2", "https://a", 100)
    store.upsert_game(EPIC, "dlc")
    store.record_total(EPIC, "dlc", 5, int(time.time()))
    store.forget_games(EPIC, ["dlc"])
    assert store.games() == [] and store.q("SELECT * FROM samples") == []


# ---- sessions ---------------------------------------------------------------------------


def test_presence_sessions(store):
    t = int(time.time())
    store.presence(STEAM, "10", "CS", t - 600, 300)
    store.presence(STEAM, "10", "CS", t - 540, 300)
    rows = store.q("SELECT game_id, start, end, open FROM sessions")
    assert rows == [{"game_id": "10", "start": t - 600, "end": t - 540, "open": 1}]
    store.presence(STEAM, "20", "Dota", t - 480, 300)  # switched game
    store.presence(STEAM, "20", "Dota", t - 60, 300)  # too long since: new session
    store.presence(STEAM, None, None, t, 300)  # stopped
    assert [r["open"] for r in store.q("SELECT open FROM sessions")] == [0, 0, 0]
    store.presence(STEAM, "20", "Dota", t, 300)
    store.end_session(STEAM, t - 100)  # ends no earlier than it started
    assert store.one("SELECT start, end, open FROM sessions ORDER BY id DESC") == {"start": t, "end": t, "open": 0}


# ---- achievements ------------------------------------------------------------------------


def test_put_achievements(store):
    items = [
        {"id": "a", "name": "A", "unlocked": True, "unlocked_at": 1700000000, "score": 10, "icon": "i"},
        {"id": "b", "name": "B", "unlocked": False, "score": 5},
    ]
    store.put_achievements(XBOX, "1", items)
    store.put_achievements(XBOX, "1", [{"id": "a", "name": "A2", "unlocked": True}])
    game = store.games()[0]
    assert (game["ach_unlocked"], game["ach_total"]) == (1, 1)
    assert (game["score_unlocked"], game["score_total"]) == (10, 15)  # kept from the scored list
    row = store.one("SELECT * FROM achievements WHERE ach_id='a'")
    assert (row["name"], row["icon_url"], row["unlocked_at"], row["score"]) == ("A2", "i", 1700000000, 10)


# ---- platform writers ---------------------------------------------------------------------


def owned(minutes: int, recent: int = 0, last: int | None = None):
    return [{"game_id": "10", "name": "CS", "minutes": minutes, "recent": recent, "last_played": last}]


def test_apply_steam_owned_consumes_idle_minutes(store):
    t = int(time.time())
    assets = {"10": {"library_capsule": "https://cap"}}
    assert store.apply_steam_owned(owned(100, 20), assets, t, {"10": 15}) == {"10": 15}  # baseline only
    assert store.meta("steam_2w_snapshot") == {"ts": t, "games": {"10": 20}}
    assert store.games()[0]["cover"][0] == "https://cap"
    assert store.apply_steam_owned(owned(110), {}, t + H, {"10": 15}) == {"10": 5}
    assert store.apply_steam_owned(owned(130), {}, t + 2 * H, {"10": 5}) == {}
    assert store.meta("steam_2w_snapshot")["ts"] == t  # first snapshot kept
    assert sum(r["minutes"] for r in daily_rows(store)) == 15
    assert store.apply_steam_owned(owned(130), {}, t + 3 * H, {}) == {}


def test_steam_achievement_queue(store):
    store.apply_steam_owned(owned(100, last=5), {}, int(time.time()), {})
    store.upsert_game(STEAM, "20", name="Never played")
    assert [r["game_id"] for r in store.steam_achievement_queue(10)] == ["10"]
    store.upsert_game(STEAM, "10", ach_sig="100", ach_synced_at=int(time.time()))
    assert store.steam_achievement_queue(10) == []


def test_xbox_writers(store):
    t = int(time.time())
    titles = [
        {
            "game_id": "1",
            "name": "Forza",
            "cover": [],
            "hero": ["h"],
            "last_played": t - 10 * D,
            "devices": ["Xbox360"],
            "score_total": 100,
            "score_unlocked": 10,
            "ach_total": None,
            "ach_unlocked": 2,
        },
        {
            "game_id": "2",
            "name": "Old",
            "cover": ["c"],
            "hero": [],
            "last_played": t - 100 * D,
            "devices": ["XboxOne", "PC"],
            "score_total": None,
            "score_unlocked": None,
            "ach_total": 5,
            "ach_unlocked": 0,
        },
        {
            "game_id": "3",
            "name": "No achievements",
            "cover": [],
            "hero": [],
            "last_played": None,
            "devices": [],
            "score_total": None,
            "score_unlocked": None,
            "ach_total": None,
            "ach_unlocked": None,
        },
    ]
    store.apply_xbox_titles(titles)
    assert store.xbox_minute_ids(t - 30 * D) == ["1"]
    assert store.xbox_minute_ids(0) == ["1", "2", "3"]
    queue = store.xbox_achievement_queue(10)
    assert [(r["game_id"], r["x360"], r["sig"]) for r in queue] == [("1", True, "2/10"), ("2", False, "0/0")]
    store.apply_xbox_titles([{**titles[0], "ach_unlocked": 0, "score_unlocked": 0}])
    assert store.xbox_achievement_queue(1)[0]["sig"] == "2/10"
    store.upsert_game(XBOX, "1", ach_sig="2/10")
    assert [r["game_id"] for r in store.xbox_achievement_queue(10)] == ["2"]

    assert store.apply_totals(XBOX, {"1": 50, "unknown": 9}, t) == 1
    assert store.apply_totals(XBOX, {"1": 80}, t + H) == 1
    assert store.games()[0]["last_played"] == t + H


def test_epic_named(store):
    store.upsert_game(EPIC, "a", name="A")
    store.upsert_game(EPIC, "b")
    assert store.epic_named() == {"a"}


# ---- estimates ------------------------------------------------------------------------------


def estimates(store, game_id=None):
    rows = store.q("SELECT game_id, day, minutes, kind FROM estimates ORDER BY day")
    return [r for r in rows if game_id is None or r["game_id"] == game_id]


def test_estimates_from_achievement_evidence(store):
    t = int(time.time())
    store.upsert_game(XBOX, "1", last_played=ts("2026-11-20 20:00"))
    store.put_achievements(
        XBOX,
        "1",
        [
            {"id": "a", "unlocked": True, "unlocked_at": ts("2026-11-10 20:00")},
            {"id": "b", "unlocked": True, "unlocked_at": ts("2026-11-10 21:00")},
            {"id": "c", "unlocked": True, "unlocked_at": ts("2026-11-15 20:00")},
            {"id": "old", "unlocked": True, "unlocked_at": 100},  # console placeholder date
        ],
    )
    store.record_total(XBOX, "1", 600, t)
    # Undatable: one evidence day only.
    store.upsert_game(XBOX, "2", last_played=ts("2026-10-01 20:00"))
    store.record_total(XBOX, "2", 120, t)
    # No time before tracking.
    store.upsert_game(XBOX, "3")
    store.record_total(XBOX, "3", 0, t)
    store.record_total(XBOX, "3", 30, t + 60)
    # Lifetime known but never sampled (should not happen; skipped).
    store.upsert_game(XBOX, "4")
    store.run("UPDATE games SET minutes_total=50 WHERE game_id='4'")

    assert store.rebuild_estimates() > 0
    rows = estimates(store, "1")
    assert rows[0]["day"] == "2026-11-10" and rows[-1]["day"] == "2026-11-20"
    assert all(r["kind"] == "evidence" for r in rows)
    assert sum(r["minutes"] for r in rows) == pytest.approx(600, abs=1)
    assert estimates(store, "2") == [] and estimates(store, "3") == [] and estimates(store, "4") == []
    info = store.meta("estimate_info")
    assert info["undated"] == {XBOX: 120} and info["minutes"] == 600 and info["replay_years"] == []


def test_estimates_skip_time_seen_live(store):
    t = int(time.time())
    store.upsert_game(XBOX, "1")
    store.presence(XBOX, "1", "G", t - 2 * H, 9999)
    store.presence(XBOX, "1", "G", t - H, 9999)
    store.record_total(XBOX, "1", 60, t)
    store.rebuild_estimates()
    assert estimates(store) == []


def test_replay_dates_are_separate_from_play_history(store):
    store.upsert_game(STEAM, "10", name="Test")
    store.upsert_game(XBOX, "10", name="Test")
    old = {"start": "2024-01-01", "days": 4}
    recent = {"start": "2025-04-10", "days": 13}
    store.save_steam_replay(
        {
            "2025": {"first": {"10": ts("2024-01-01 10:45")}, "game_streaks": {"10": old}, "streak": recent},
            "2024": {"first": {"10": ts("2023-12-31 23:55")}, "game_streaks": {"10": old}, "streak": old},
            "2022": {"months": {}, "year": {}},
        }
    )
    assert store.summary()["steam_streaks"] == [old, recent]
    assert store.game_detail(XBOX, "10")["steam_replay"] is None
    details = store.game_detail(STEAM, "10")
    assert details["steam_replay"] == {"first": "2023-12-31", "streak": old}
    assert details["daily"] == details["sessions"] == []
    assert store.summary()["totals"]["minutes"] == 0


def test_estimates_use_steam_replay_and_two_week_total(store):
    t = int(time.time())
    # Steam game 10: Replay for 2025 (one exact month plus the rest of the year) and
    # Steam's two-week total at the first sync.
    store.set_meta(
        "steam_replay",
        {
            "2025": {"months": {"10": {"2025-03": [7200, 3], "2025-04": [10, 1]}}, "year": {"10": 7200 + 60000}},
            "2026": {"months": {"10": {"2026-12": [600, 1]}}, "year": {"10": 600}},
            "2027": {"months": {}, "year": {"10": 6000}},
        },
    )
    store.apply_steam_owned(owned(1900, recent=60), {}, t, {})
    store.put_achievements(
        STEAM,
        "10",
        [
            {"id": "a", "unlocked": True, "unlocked_at": ts("2025-03-05 20:00")},
            {"id": "b", "unlocked": True, "unlocked_at": ts("2025-06-01 20:00")},  # Replay year: not an anchor
            {"id": "c", "unlocked": True, "unlocked_at": ts("2024-05-01 20:00")},
            {"id": "d", "unlocked": True, "unlocked_at": ts("2024-05-03 20:00")},
        ],
    )
    store.rebuild_estimates()
    rows = estimates(store, "10")
    march = [r for r in rows if r["day"].startswith("2025-03")]
    assert {r["kind"] for r in march} == {"month"}
    assert sum(r["minutes"] for r in march) == pytest.approx(120, abs=1)
    assert len(march) == 3  # three sessions that month: three days, the unlock day among them
    assert max(march, key=lambda r: r["minutes"])["day"] == "2025-03-05"  # and it weighs more
    rest_2025 = [r for r in rows if r["day"].startswith("2025") and not r["day"].startswith("2025-03")]
    assert sum(r["minutes"] for r in rest_2025) == pytest.approx(1000, abs=1)
    two_weeks = [r for r in rows if "2026-11-26" <= r["day"] <= "2026-12-08"]
    assert sum(r["minutes"] for r in two_weeks) == pytest.approx(60, abs=1)
    may_2024 = [r for r in rows if r["day"].startswith("2024-05")]
    assert sum(r["minutes"] for r in may_2024) == pytest.approx(1900 - 120 - 1000 - 60, abs=1)
    assert store.meta("estimate_info")["replay_years"] == ["2025", "2026", "2027"]


def test_estimates_replay_year_with_evidence_and_last_played(store):
    t = int(time.time())
    store.set_meta("steam_replay", {"2024": {"months": {}, "year": {"10": 3600}}})
    store.apply_steam_owned(owned(200, recent=1, last=ts("2026-12-01 20:00")), {}, t, {})
    store.put_achievements(
        STEAM,
        "10",
        [
            {"id": "a", "unlocked": True, "unlocked_at": ts("2024-05-01 20:00")},
            {"id": "b", "unlocked": True, "unlocked_at": ts("2024-05-03 20:00")},
        ],
    )
    store.presence(STEAM, "10", "CS", ts("2026-12-01 19:00"), 300)
    store.presence(STEAM, "10", "CS", ts("2026-12-01 19:02"), 300)
    store.rebuild_estimates()
    rows = estimates(store, "10")
    assert {r["day"] for r in rows if r["day"].startswith("2024")} == {"2024-05-01", "2024-05-02", "2024-05-03"}
    assert not [r for r in rows if r["day"] >= "2026-11-26"]  # two-week total already seen live
    assert store.meta("estimate_info")["undated"] == {STEAM: 138}


def test_estimates_two_week_window_before_last_played(store):
    t = int(time.time())
    store.apply_steam_owned(owned(100, recent=100, last=ts("2026-12-05 20:00")), {}, t, {})
    store.rebuild_estimates()
    days = {r["day"] for r in estimates(store)}
    assert min(days) == "2026-11-26" and max(days) == "2026-12-05"


def test_rebuild_estimates_rolls_back_on_error(store):
    store.run("INSERT INTO estimates(platform,game_id,day,minutes) VALUES('xbox','1','2024-01-01',5)")
    with (
        patch.object(store, "_estimate_rows", return_value=([("bad",)], {}, set())),
        pytest.raises(sqlite3.Error),
    ):
        store.rebuild_estimates()
    assert len(estimates(store)) == 1


# ---- read models ---------------------------------------------------------------------------


def test_read_models(store):
    t = int(time.time())  # 12:00 New York
    store.upsert_game(XBOX, "1", name="Forza", cover_urls=["https://c"], last_played=t - 3 * D)
    store.record_total(XBOX, "1", 100, t - 3 * D)
    store.record_total(XBOX, "1", 130, t - 2 * H)
    store.presence(XBOX, "1", "Forza", t - H, 9999)
    store.presence(XBOX, "1", "Forza", t, 9999)
    store.upsert_game(STEAM, "10", name="CS")
    store.presence(STEAM, "10", "CS", ts("2026-12-07 23:00"), 300)
    store.presence(STEAM, "10", "CS", ts("2026-12-08 01:00"), 9999)
    store.presence(STEAM, None, None, ts("2026-12-08 01:01"), 300)
    store.put_achievements(XBOX, "1", [{"id": "a", "name": "A", "unlocked": True, "unlocked_at": t - 100, "icon": "i"}])
    store.run("INSERT INTO estimates(platform,game_id,day,minutes,kind) VALUES('xbox','1','2026-12-01',42,'evidence')")
    store.run("INSERT INTO daily(platform,game_id,day,minutes) VALUES('xbox','1','2026-12-02',0.2)")

    daily = store.daily(30)
    assert {(r["id"], r["day"], r["minutes"], r.get("est", False)) for r in daily} == {
        ("1", "2026-12-09", 60.0, False),  # sessions beat the smaller total delta
        ("10", "2026-12-07", 60.0, False),
        ("10", "2026-12-08", 60.0, False),
        ("1", "2026-12-01", 42.0, True),
    }
    assert not any(r.get("est") for r in store.daily(30, estimates=False))

    assert [g["id"] for g in store.games()] == ["1", "10"]
    assert [s["game_id"] for s in store.live()] == ["1"]
    summary = store.summary()
    assert summary["last"]["game_id"] == "1" and summary["totals"] == {
        "minutes": 130,
        "games": 2,
        "played": 1,
        "achievements": 1,
    }
    assert summary["tracking_since"] == t - 3 * D and summary["tz"] == "America/New_York"
    assert store.timeline() == [{"platform": XBOX, "day": "2026-12-09", "count": 1}]
    assert store.recent(5)[0]["icon_url"] == "i" and store.recent(5)[0]["game"] == "Forza"
    assert store.recent(1, 0, t - 100, t, XBOX, "FoR") == store.recent(5)
    assert not store.recent(1, offset=1)
    assert not store.recent(1, end=t - 100)
    assert not store.recent(1, platform=STEAM)
    assert not store.recent(1, query="%")
    assert store.sessions(7)[0]["source"] == "live"
    assert [s["game_id"] for s in store.sessions(7)] == ["10", "1"]
    assert store.game_detail(XBOX, "nope") is None
    detail = store.game_detail(XBOX, "1")
    assert detail["game"]["name"] == "Forza" and len(detail["achievements"]) == 1
    assert {d["day"] for d in detail["daily"]} == {"2026-12-09", "2026-12-01"} and len(detail["sessions"]) == 1
    stats = detail["session_stats"]
    assert stats["count"] == 1 and stats["seconds"] == stats["longest"]["end"] - stats["longest"]["start"] > 0
    assert stats["longest"]["start"] == detail["sessions"][0]["start"]
    assert store.game_detail(STEAM, "10")["session_stats"]["count"] >= 1

    snap = store.sensor_snapshot()
    assert snap["playing"] == "Forza" and snap["playing_platform"] == XBOX and snap["since"] == t - H
    assert snap["cover"] == "https://c"
    assert snap["platforms"][XBOX]["today"] == 60 and snap["platforms"][XBOX]["lifetime"] == 130
    assert snap["platforms"][STEAM]["week"] == 120  # Monday Dec 7 onward
    assert snap["platforms"][STEAM]["playing"] is None and snap["today"] == 60 and snap["week"] == 180


def test_summary_prefers_latest_session_and_empty_store(store):
    snap = store.sensor_snapshot()
    assert snap["playing"] is None and snap["cover"] is None and snap["today"] == 0
    summary = store.summary()
    assert summary["last"] is None and summary["totals"]["minutes"] == 0
    t = int(time.time())
    store.upsert_game(STEAM, "10", name="CS", last_played=t - D)
    store.presence(STEAM, "20", "Dota", t - 600, 300)
    assert store.summary()["last"]["game_id"] == "20"
    store.upsert_game(STEAM, "10", last_played=t)
    assert store.summary()["last"]["game_id"] == "10"
    store.presence(STEAM, None, None, t, 300)
    store.upsert_game(STEAM, "20", cover_urls=[])
    assert store.sensor_snapshot()["platforms"][STEAM]["cover"] is None


def test_games_carry_genres_from_fetched_store_details(store):
    for gid in ("1", "2", "3", "4"):
        store.run("INSERT INTO games(platform, game_id, name, minutes_total) VALUES(?,?,?,?)", "steam", gid, gid, 1)
    store.cache("details:steam:1", {"genres": ["Action", "RPG", 7], "release_date": "2025-03-02"})
    store.cache("details:steam:2", None)  # the store had nothing
    store.cache("details:steam:3", {"genres": "Action"})  # not a list
    store.cache("news:steam:4", {"genres": ["Not details"]})
    genres = {g["id"]: g["genres"] for g in store.games() if g["platform"] == "steam"}
    assert next(g for g in store.games() if g["id"] == "1")["release_date"] == "2025-03-02"
    assert genres["1"] == ["Action", "RPG"]
    assert genres["2"] == genres["3"] == genres["4"] == []


def test_partial_xbox_results_preserve_unlocks(store):
    store.upsert_game(XBOX, "42", name="Game")
    item = {"id": "1", "unlocked": True, "score": 10}
    store.put_achievements(XBOX, "42", [item])
    store.put_achievements(XBOX, "42", [{**item, "unlocked": False}])
    assert store.xbox_achievement_queue(1)[0]["sig"] == "1/10"
    assert store.put_achievements(XBOX, "42", [item]) == []
    store.upsert_game(XBOX, "42", ach_unlocked=2, score_unlocked=15)
    assert store.xbox_achievement_queue(1)[0]["sig"] == "2/15"


def test_xbox_title_summary_respects_complete_detail(store):
    title = dict(
        game_id="1",
        name="Racing",
        cover=[],
        hero=[],
        last_played=None,
        devices=[],
        score_total=100,
        score_unlocked=50,
        ach_total=8,
        ach_unlocked=1,
    )
    store.apply_xbox_titles([title])
    store.put_achievements(XBOX, "1", [{"id": "a", "score": 50, "unlocked": True}, {"id": "b", "score": 50}])

    def refreshed_total(**changes):
        store.apply_xbox_titles([{**title, **changes}])
        return store.one("SELECT ach_total FROM games WHERE platform=? AND game_id=?", XBOX, "1")["ach_total"]

    assert refreshed_total() == 2
    assert refreshed_total(score_total=150) == 8
    assert refreshed_total(ach_unlocked=3) == 8
    assert refreshed_total() == 2
    store.put_achievements(XBOX, "1", [{"id": "bonus", "score": None}])
    assert refreshed_total() == 3
