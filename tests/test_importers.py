"""Real history from the Steam client's process log."""

from __future__ import annotations

from datetime import datetime
import sqlite3
from unittest.mock import patch

import pytest

from custom_components.game_ledger.const import CONF_SOURCES, EPIC, STEAM, XBOX
from custom_components.game_ledger.importers import IMPORT_MAX_BYTES, STEAM_LOG, parse_steam_process_log
from custom_components.game_ledger.store import Store

from .conftest import DATA, TZ, setup


def ts(text: str) -> int:
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=TZ).timestamp())


def log(*lines: str) -> str:
    return "\n".join(lines) + "\n"


def test_a_session_runs_from_the_first_process_to_the_last():
    text = log(
        "[2026-10-01 20:00:00] AppID 10 adding PID 100 as a tracked process",
        "[2026-10-01 20:00:05] SSGL: InternalUpdateClientGame indicates change to games list",
        "[2026-10-01 20:00:09] AppID 10 adding PID 101 as a tracked process",
        "[2026-10-01 20:00:09] AppID 10 PID 101 was launched outside Steam, using container PID 99 as root",
        "[2026-10-01 21:30:00] AppID 10 no longer tracking PID 101, exit code 0",
        "[2026-10-01 21:30:02] AppID 10 no longer tracking PID 100, exit code -1",
        "[2026-10-01 21:30:02] Remove 10 from running list",
    )
    assert parse_steam_process_log(text, TZ) == [("10", ts("2026-10-01 20:00:00"), ts("2026-10-01 21:30:02"))]


def test_relaunches_join_and_launches_that_fail_drop():
    text = log(
        "[2026-10-02 19:00:00] AppID 20 adding PID 1 as a tracked process",
        "[2026-10-02 19:40:00] Remove 20 from running list",  # the game left Steam's running list
        "[2026-10-02 19:40:45] AppID 20 adding PID 2 as a tracked process",  # back within a minute
        "[2026-10-02 20:00:00] AppID 20 no longer tracking PID 2, exit code 0",
        "[2026-10-02 22:00:00] AppID 30 adding PID 3 as a tracked process",
        "[2026-10-02 22:00:20] AppID 30 no longer tracking PID 3, exit code 1",  # 20 seconds: not play
        "[2026-10-02 22:05:00] AppID 0 adding PID 4 as a tracked process",
        "[2026-10-02 23:05:00] AppID 0 no longer tracking PID 4, exit code 0",  # no game
        "[2026-10-02 23:06:00] AppID 40 no longer tracking PID 9, exit code 0",  # never seen starting
        "[2026-10-02 23:07:00] Remove 40 from running list",
    )
    assert parse_steam_process_log(text, TZ) == [("20", ts("2026-10-02 19:00:00"), ts("2026-10-02 20:00:00"))]


def test_a_restart_of_steam_ends_what_it_left_open_and_the_end_of_the_log_is_unknown():
    text = log(
        "[2026-10-03 18:00:00] AppID 50 adding PID 1 as a tracked process",
        "[2026-10-03 19:00:00] SSGL: InternalUpdateClientGame indicates change to games list",
        "[2026-10-04 09:00:00] Client version: 1765000000",  # Steam stopped with the game open
        "[2026-10-04 10:00:00] AppID 60 adding PID 2 as a tracked process",
        "[2026-10-06 11:00:00] AppID 60 no longer tracking PID 2, exit code 0",  # 49 hours: an exit was lost
        "[2026-10-06 12:00:00] AppID 70 adding PID 3 as a tracked process",  # still running
    )
    assert parse_steam_process_log(text, TZ) == [("50", ts("2026-10-03 18:00:00"), ts("2026-10-03 19:00:00"))]


def test_other_lines_and_bad_dates_are_skipped():
    text = log(
        "",
        "garbage",
        "[2026-13-40 10:00:00] AppID 80 adding PID 1 as a tracked process",
        "[2026-10-05 10:00:00] AppID 80 adding PID 1 as a tracked process",
        "  [2026-10-05 11:00:00] AppID 80 no longer tracking PID 1, exit code 0  ",
    )
    assert parse_steam_process_log(text, TZ) == [("80", ts("2026-10-05 10:00:00"), ts("2026-10-05 11:00:00"))]
    assert parse_steam_process_log("", TZ) == []


def add_game(store: Store, platform: str, game_id: str, name: str) -> None:
    store.run(
        "INSERT OR REPLACE INTO games(platform, game_id, name, minutes_total) VALUES(?,?,?,?)",
        platform,
        game_id,
        name,
        600,
    )


def test_imported_sessions_skip_unknown_games_and_recorded_time(store: Store):
    add_game(store, STEAM, "10", "Ember Vale")
    add_game(store, STEAM, "20", "Quiet Harbor")
    add_game(store, XBOX, "30", "Elsewhere")
    store.run(
        "INSERT INTO sessions(platform, game_id, name, start, end, open) VALUES(?,?,?,?,?,0)",
        STEAM,
        "20",
        "Quiet Harbor",
        ts("2026-10-01 20:30:00"),
        ts("2026-10-01 22:00:00"),
    )
    sessions = [
        ("10", ts("2026-09-30 18:00:00"), ts("2026-09-30 19:00:00")),
        ("10", ts("2026-10-01 20:00:00"), ts("2026-10-01 21:00:00")),  # overlaps tracked play
        ("30", ts("2026-10-02 18:00:00"), ts("2026-10-02 19:00:00")),  # an Xbox id: not in the Steam library
        ("99", ts("2026-10-03 18:00:00"), ts("2026-10-03 19:00:00")),  # a tool or a game no longer owned
        ("20", ts("2026-10-04 18:00:00"), ts("2026-10-04 18:30:00")),
        ("20", ts("2026-10-04 18:20:00"), ts("2026-10-04 18:40:00")),  # overlaps the one just added
    ]
    preview = store.import_sessions(STEAM, sessions, STEAM_LOG, preview=True)
    assert preview["total_seconds"] == 5400
    assert preview["sample"] == [
        {"name": "Ember Vale", "start": sessions[0][1], "seconds": 3600},
        {"name": "Quiet Harbor", "start": sessions[4][1], "seconds": 1800},
    ]
    assert not store.q("SELECT 1 FROM sessions WHERE source=?", STEAM_LOG)
    result = store.import_sessions(STEAM, sessions, STEAM_LOG)
    assert result == {"added": 2, "overlapping": 2, "not_in_library": 2, "first": ts("2026-09-30 18:00:00")}
    rows = store.q("SELECT game_id, name, open, source FROM sessions WHERE source=? ORDER BY start", STEAM_LOG)
    assert rows == [
        {"game_id": "10", "name": "Ember Vale", "open": 0, "source": STEAM_LOG},
        {"game_id": "20", "name": "Quiet Harbor", "open": 0, "source": STEAM_LOG},
    ]
    # The same file again adds nothing.
    again = store.import_sessions(STEAM, sessions, STEAM_LOG)
    assert again["added"] == 0 and again["overlapping"] == 4


def test_session_overlap_index_matches_a_full_scan(store: Store):
    """Keep half-open boundaries and input priority even with nested, repeated and unsorted sessions."""
    add_game(store, STEAM, "10", "Ember Vale")
    add_game(store, STEAM, "20", "Quiet Harbor")
    base = ts("2026-10-04 12:00:00")
    existing = [(120, 600), (180, 240), (120, 600), (540, 660), (900, 960)]
    for start, end in [*existing, (750, 750)]:
        store.run(
            "INSERT INTO sessions(platform, game_id, name, start, end, open) VALUES(?,?,?,?,?,0)",
            STEAM,
            "10",
            "Ember Vale",
            base + start,
            base + end,
        )
    candidates = [(960, 1020), (0, 120), (660, 780), (780, 900), (60, 120), (120, 180), (600, 660)]
    candidates += [(start, start + length) for start in range(0, 1200, 37) for length in (60, 225, 900)]
    # The first eligible record wins. A record outside the library must not block it.
    expected = []
    for start, end in candidates:
        if not any(a < end and start < b for a, b in [*existing, *expected]):
            expected.append((start, end))
    rows = [("99", base, base + 1200), *(("20", base + a, base + b) for a, b in candidates)]
    preview = store.import_sessions(STEAM, rows, STEAM_LOG, preview=True)
    assert preview["added"] == len(expected)
    assert preview["overlapping"] == len(candidates) - len(expected)
    assert preview["not_in_library"] == 1
    assert preview["sample"] == [{"name": "Quiet Harbor", "start": base + a, "seconds": b - a} for a, b in expected]
    assert store.import_sessions(STEAM, rows, STEAM_LOG, expected_preview=preview["revision"])["added"] == len(expected)
    assert store.import_sessions(STEAM, rows, STEAM_LOG, preview=True)["added"] == 0


def test_preview_limits_the_sample_but_counts_all_new_seconds(store: Store):
    add_game(store, STEAM, "10", "Ember Vale")
    start = ts("2026-10-04 19:00:00")
    sessions = [("10", start + n * 90, start + n * 90 + 77) for n in range(13)]
    store.import_sessions(STEAM, sessions[:1], STEAM_LOG)
    preview = store.import_sessions(STEAM, sessions, STEAM_LOG, preview=True)
    assert preview["first"] == sessions[1][1]
    assert preview["total_seconds"] == 12 * 77
    assert len(preview["sample"]) == 10
    assert preview["sample"][-1]["start"] == sessions[10][1]
    assert preview["titles"] == ["Ember Vale"]
    assert preview["remaining"] == [[0, sessions[i][1], 77] for i in (11, 12)]
    assert preview["matched"] == ["Ember Vale"]
    assert store.import_sessions(STEAM, sessions, STEAM_LOG)["first"] == sessions[1][1]
    repeated = store.import_sessions(STEAM, sessions, STEAM_LOG, preview=True)
    assert repeated["first"] == repeated["total_seconds"] == repeated["added"] == 0
    assert repeated["sample"] == repeated["matched"] == []


def test_importing_nothing_known(store: Store):
    assert store.import_sessions(STEAM, [("1", 0, 100)], STEAM_LOG) == {
        "added": 0,
        "overlapping": 0,
        "not_in_library": 1,
        "first": 0,
    }


def test_imported_play_replaces_estimates(store: Store, clock):
    store.upsert_game(STEAM, "10", name="Ember Vale", last_played=ts("2026-10-20 20:00:00"))
    store.put_achievements(
        STEAM,
        "10",
        [
            {"id": "a", "unlocked": True, "unlocked_at": ts("2026-10-10 20:00:00")},
            {"id": "b", "unlocked": True, "unlocked_at": ts("2026-10-15 20:00:00")},
        ],
    )
    store.record_total(STEAM, "10", 600, int(datetime(2026, 12, 9, 12, tzinfo=TZ).timestamp()))
    store.rebuild_estimates()
    total = "SELECT COALESCE(SUM(minutes),0) m FROM estimates"
    assert store.one(total)["m"] == pytest.approx(600, abs=1)
    store.import_sessions(STEAM, [("10", ts("2026-10-15 18:00:00"), ts("2026-10-15 20:00:00"))], STEAM_LOG)
    assert store.one(total)["m"] == pytest.approx(480, abs=1)  # two of the ten hours are real now
    assert not store.q("SELECT 1 FROM estimates WHERE day='2026-10-15'")  # and that day is tracked


# ---- through the websocket ---------------------------------------------------------------------

LOG = log(
    "[2026-10-01 20:00:00] AppID 10 adding PID 100 as a tracked process",
    "[2026-10-01 21:30:00] AppID 10 no longer tracking PID 100, exit code 0",
    "[2026-10-02 20:00:00] AppID 77 adding PID 101 as a tracked process",
    "[2026-10-02 21:00:00] AppID 77 no longer tracking PID 101, exit code 0",
)


async def send(ws, **msg):
    await ws.send_json_auto_id({"type": "game_ledger/import_steam_log", "time_zone": "America/New_York", **msg})
    return await ws.receive_json()


async def test_an_admin_imports_a_steam_log(hass, deps, clients, hass_ws_client):
    entry = await setup(hass)
    store = entry.runtime_data.store
    await hass.async_add_executor_job(add_game, store, STEAM, "10", "Ember Vale")
    ws = await hass_ws_client(hass)
    with patch("custom_components.game_ledger.websocket_api.async_update_statistics") as stats:
        preview = await send(ws, text=LOG, preview=True)
        assert preview["result"]["added"] == 1 and not stats.called
        assert preview["result"]["matched"] == ["Ember Vale"]
        answer = await send(ws, text=LOG)
        assert answer["success"]
        assert answer["result"] == {
            "added": 1,
            "overlapping": 0,
            "not_in_library": 1,
            "first": ts("2026-10-01 20:00:00"),
            "found": 2,
        }
        assert stats.call_args.kwargs == {"full": True}
        again = await send(ws, text=LOG)  # nothing new: no refresh, no statistics
        assert again["result"]["added"] == 0 and stats.call_count == 1
    session = await hass.async_add_executor_job(store.one, "SELECT name, source FROM sessions WHERE game_id='10'")
    assert session == {"name": "Ember Vale", "source": STEAM_LOG}
    # The day is marked as imported, and so is the session in the game's details.
    rows = await hass.async_add_executor_job(store.daily, 3650)
    assert [r.get("src") for r in rows if r["id"] == "10" and r["day"] == "2026-10-01"] == ["imported"]
    detail = await hass.async_add_executor_job(store.game_detail, STEAM, "10")
    assert detail["sessions"][0]["source"] == STEAM_LOG


async def test_only_admins_with_steam_import(hass, deps, clients, hass_ws_client, hass_read_only_access_token):
    await setup(hass, data={**DATA, CONF_SOURCES: [XBOX, EPIC]}, unique_id="no-steam")
    member = await hass_ws_client(hass, hass_read_only_access_token)
    assert (await send(member, text=LOG))["error"]["code"] == "unauthorized"
    admin = await hass_ws_client(hass)
    answer = await send(admin, text=LOG)
    assert answer["error"]["code"] == "not_configured"
    assert (await send(admin, text=LOG, time_zone="Mars/Olympus"))["error"]["code"] == "invalid_format"
    too_big = "x" * (IMPORT_MAX_BYTES + 1)
    assert (await send(admin, text=too_big))["error"]["code"] == "invalid_format"


async def test_sync_between_preview_and_import_requires_a_new_review(hass, deps, clients, hass_ws_client):
    entry = await setup(hass)
    store = entry.runtime_data.store
    await hass.async_add_executor_job(add_game, store, STEAM, "10", "Ember Vale")
    ws = await hass_ws_client(hass)
    with patch("custom_components.game_ledger.websocket_api.async_update_statistics") as stats:
        before = (await send(ws, text=LOG, preview=True))["result"]
        assert before["added"] == 1
        await hass.async_add_executor_job(add_game, store, STEAM, "77", "Quiet Harbor")
        changed = await send(ws, text=LOG, expected_preview=before["revision"])
        assert changed["result"] == {"conflict": True}
        assert not stats.called
        assert not await hass.async_add_executor_job(store.q, "SELECT 1 FROM sessions WHERE source=?", STEAM_LOG)
        after = (await send(ws, text=LOG, preview=True))["result"]
        assert after["added"] == 2
        accepted = await send(ws, text=LOG, expected_preview=after["revision"])
        assert accepted["result"]["added"] == 2 and stats.call_count == 1
        assert (await send(ws, text=LOG, expected_preview="bad"))["error"]["code"] == "invalid_format"


def test_review_includes_sessions_beyond_the_first_ten(store: Store):
    add_game(store, STEAM, "10", "Ember Vale")
    start = ts("2026-10-04 19:00:00")
    rows = [("10", start + n * 90, start + n * 90 + 77) for n in range(11)]
    first = store.import_sessions(STEAM, rows, STEAM_LOG, preview=True)
    rows[-1] = ("10", start + 1000, start + 1077)
    second = store.import_sessions(STEAM, rows, STEAM_LOG, preview=True)
    assert first["sample"] == second["sample"]
    assert first["remaining"] != second["remaining"]
    assert store.import_sessions(STEAM, rows, STEAM_LOG, expected_preview=first["revision"]) == {"conflict": True}
    assert not store.q("SELECT 1 FROM sessions")
    assert first["total_seconds"] == second["total_seconds"]
    assert first["revision"] != second["revision"]


def test_review_cannot_move_to_another_player(store: Store):
    add_game(store, STEAM, "10", "Ember Vale")
    rows = [("10", ts("2026-10-04 19:00:00"), ts("2026-10-04 19:30:00"))]
    preview = store.import_sessions(STEAM, rows, STEAM_LOG, preview=True, player="one")
    result = store.import_sessions(STEAM, rows, STEAM_LOG, expected_preview=preview["revision"], player="two")
    assert result == {"conflict": True}
    assert not store.q("SELECT 1 FROM sessions")


def test_failed_import_leaves_no_partial_batch(store: Store):
    add_game(store, STEAM, "10", "Ember Vale")
    start = ts("2026-10-04 19:00:00")
    rows = [("10", start, start + 77), ("10", start + 100, start + 177)]
    preview = store.import_sessions(STEAM, rows, STEAM_LOG, preview=True)
    store.run(
        "CREATE TRIGGER fail_second BEFORE INSERT ON sessions WHEN EXISTS (SELECT 1 FROM sessions) "
        "BEGIN SELECT RAISE(ABORT, 'second insert failed'); END"
    )
    with pytest.raises(sqlite3.IntegrityError, match="second insert failed"):
        store.import_sessions(STEAM, rows, STEAM_LOG, expected_preview=preview["revision"])
    assert not store.q("SELECT 1 FROM sessions")
    assert store.import_sessions(STEAM, rows, STEAM_LOG, preview=True) == preview


def test_pc_days_replace_estimates_and_keep_store_totals(store):
    baseline = ts("2025-03-15 12:00:00")
    for platform in (STEAM, EPIC):
        store.upsert_game(platform, "10", name="Ember Vale")
        store.record_total(platform, "10", 240, baseline)
    store.set_meta("steam_replay", {"2024": {"months": {"10": {"2024-01": [3600, 3]}}, "year": {"10": 7200}}})
    store.put_achievements(
        STEAM,
        "10",
        [{"id": day, "unlocked": True, "unlocked_at": ts(day + " 13:00:00")} for day in ("2024-05-02", "2024-05-03")],
    )
    store.set_meta("steam_2w_snapshot", {"ts": baseline, "games": {"10": 60}})
    store.rebuild_estimates()
    store.run(
        "INSERT INTO sessions(platform,game_id,start,end,open) VALUES('steam','10',?,?,0)",
        ts("2024-01-01 23:55:00"),
        ts("2024-01-02 00:05:00"),
    )
    rows = [
        [STEAM, "10", "2024-01-01", 600],
        [STEAM, "10", "2024-01-02", 600],
        [STEAM, "10", "2024-01-03", 1200],
        [STEAM, "10", "2024-01-04", 2000],
        [STEAM, "10", "2024-02-01", 1800],
        [STEAM, "10", "2024-03-01", 5000],
        [STEAM, "10", "2025-03-05", 1200],
        [STEAM, "10", "2025-03-15", 1200],
        [EPIC, "10", "2024-01-02", 14400],
        [EPIC, "10", "2024-01-04", 60],
        [EPIC, "unknown", "2024-01-01", 600],
    ]
    args = (rows, "owner", {STEAM, EPIC})
    before = store.export()
    plan = store.import_days(*args)
    assert plan["added"] == 4 and plan["existing"] == 3 and plan["over_budget"] == 3 and plan["unknown"] == 1
    assert plan["seconds"] == 18600 and store.export()["daily"] == before["daily"]
    store.adjustments(9200)
    assert store.export()["games"] == before["games"]
    assert store.import_days(rows, "other", {STEAM, EPIC}, plan["revision"]) == {"conflict": True}
    assert store.import_days(rows, "owner", {STEAM})["unknown"] == 3
    with (
        patch.object(store, "_estimate_rows", side_effect=sqlite3.OperationalError),
        pytest.raises(sqlite3.OperationalError),
    ):
        store.import_days(*args, plan["revision"])
    assert store.export()["daily"] == before["daily"]
    assert store.import_days(*args, plan["revision"])["added"] == 4
    store.adjustments(9200)
    assert sum(r.get("pc_seconds", 0) for r in store.daily(9200)) == plan["seconds"]
    assert store.import_days(*args)["added"] == 0
    after = store.export()
    for key in ("games", "sessions", "achievements"):
        assert after[key] == before[key]
    assert {x["source"] for x in after["daily"]} == {"pc_history"}
    assert not {(r["platform"], r["day"]) for r in after["daily"]} & {
        (r["platform"], r["day"]) for r in after["estimates"]
    }
    for period, want in (("2024-01", 30), ("2024", 60), ("2025-03", 40)):
        assert sum(r["minutes"] for r in after["estimates"] if r["day"].startswith(period)) == pytest.approx(
            want, abs=1
        )
    store.record_total(STEAM, "10", 50, baseline + 300)
    assert store.import_days([[STEAM, "10", "2024-01-05", 60]], "owner", {STEAM})["over_budget"] == 1


async def test_pc_days_require_admin_and_matching_preview(
    hass, deps, clients, hass_ws_client, hass_read_only_access_token
):
    entry = await setup(hass)
    store = entry.runtime_data.store
    await hass.async_add_executor_job(add_game, store, STEAM, "12345", "Ember Vale")
    await hass.async_add_executor_job(store.record_total, STEAM, "12345", 120, ts("2025-03-01 20:00:00"))
    member = await hass_ws_client(hass, hass_read_only_access_token)
    admin = await hass_ws_client(hass)
    rows = [[STEAM, "12345", "2024-10-10", 1800]]

    async def send_days(client, items, **extra):
        await client.send_json_auto_id({"type": "game_ledger/import_days", "rows": items, **extra})
        return await client.receive_json()

    assert (await send_days(member, rows))["error"]["code"] == "unauthorized"
    for bad in (
        rows * 2,
        [],
        [[XBOX, "1", "2024-10-10", 60]],
        [[STEAM, "1", "2024-02-31", 60]],
        [[EPIC, "1", "20240101", 60]],
        [[EPIC, "1", "2024-10-10", 59]],
    ):
        assert (await send_days(admin, bad))["error"]["code"] == "invalid_format"
    preview = (await send_days(admin, rows))["result"]
    assert preview["added"] == 1
    assert (await send_days(admin, rows, expected_preview="0" * 64))["result"]["conflict"]
    assert (await send_days(admin, rows, expected_preview=preview["revision"]))["result"]["added"] == 1
    assert (await send_days(admin, rows))["result"]["added"] == 0
    repeat = (await send_days(admin, rows))["result"]
    assert (await send_days(admin, rows, expected_preview=repeat["revision"]))["result"]["added"] == 0


def test_steam_rounding_requires_a_separate_matching_preview(store: Store):
    baseline = ts("2025-02-01 20:00:00")
    played = ts("2025-01-03 16:00:00")
    rows = [[STEAM, "17", "2025-01-03", 659]]
    store.upsert_game(STEAM, "17", name="Starfall", last_played=played)
    store.record_total(STEAM, "17", 10, baseline)
    args = (rows, "owner", {STEAM})
    initial = store.import_days(*args)
    assert initial["added"] == 0 and initial["over_budget"] == 1
    limited = store.import_days(*args, limit_steam=True)
    assert (
        limited["steam_limits"]
        == initial["steam_limits"]
        == [{"id": "17", "name": "Starfall", "day": "2025-01-03", "logged": 659, "seconds": 600}]
    )
    assert limited["added"] == 1 and limited["seconds"] == 600 and limited["over_budget"] == 0
    assert store.import_days(*args, initial["revision"], limit_steam=True) == {"conflict": True}
    assert store.import_days(*args, limited["revision"]) == {"conflict": True}
    assert not store.export()["daily"]
    store.set_meta("steam_replay", {"2025": {"months": {"17": {"2025-01": [600, 1]}}}})
    assert store.import_days(*args, limited["revision"], limit_steam=True) == {"conflict": True}
    assert store.import_days(*args, limit_steam=True)["steam_limits"] == []
    store.set_meta("steam_replay", {})
    assert store.import_days(*args, limited["revision"], limit_steam=True)["added"] == 1
    assert not store.import_days(*args, limit_steam=True)["added"]
    assert store.export()["games"][0]["minutes_total"] == 10
    assert store.year_review(2025)["accuracy"]["pc_seconds"] == 600


def test_never_offer_rounding_for_other_dates_multiple_days_or_other_stores(store: Store):
    baseline = ts("2025-02-01 20:00:00")
    played = ts("2025-01-03 16:00:00")
    for platform in [STEAM, EPIC]:
        store.upsert_game(platform, "17", name="Starfall", last_played=played)
        store.record_total(platform, "17", 10, baseline)
    for rows in (
        [[STEAM, "17", "2025-01-03", 660]],
        [[STEAM, "17", "2025-01-02", 620]],
        [[EPIC, "17", "2025-01-03", 620]],
        [[STEAM, "17", "2025-01-03", 620], [STEAM, "17", "2025-01-04", 700]],
    ):
        result = store.import_days(rows, "owner", {STEAM, EPIC}, limit_steam=True)
        assert result["over_budget"] == len(rows) and not result["steam_limits"] and not result["added"]
