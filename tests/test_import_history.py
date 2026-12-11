"""Restore from an export: parts of a GameLedger export go back in, never over what is recorded."""

from __future__ import annotations

from typing import Any
from zoneinfo import ZoneInfo

import pytest

from custom_components.game_ledger.const import STEAM, XBOX
from custom_components.game_ledger.store import Store

from .conftest import setup

GAME = {"platform": STEAM, "game_id": "910", "name": "Quiet Harbor", "minutes_total": 600, "last_played": 1700000000}


def test_a_round_trip_adds_everything_once(store: Store, tmp_path):
    source = Store(tmp_path / "source.db", ZoneInfo("UTC"))
    source.run(
        "INSERT INTO games(platform, game_id, name, minutes_total, last_played, first_seen) VALUES(?,?,?,?,?,?)",
        STEAM, "910", "Quiet Harbor", 600, 1700000000, 1690000000,
    )  # fmt: skip
    source.run("INSERT INTO daily VALUES(?,?,?,?,?)", STEAM, "910", "2026-11-02", 61.0, "live")
    source.run(
        "INSERT INTO sessions(platform, game_id, name, start, end, open, source, device) VALUES(?,?,?,?,?,0,?,?)",
        STEAM, "910", "Quiet Harbor", 1700000000, 1700003600, "live", "Steam Deck",
    )  # fmt: skip
    source.run(
        "INSERT INTO achievements(platform, game_id, ach_id, name, unlocked, unlocked_at) VALUES(?,?,?,?,?,?)",
        STEAM, "910", "a", "First", 1, 1700001000,
    )  # fmt: skip
    source.set_notes(STEAM, "910", "playing", 4, "Calm", None)
    exported = source.export()
    source.close()

    part = {k: exported[k] for k in ("games", "daily", "sessions", "achievements", "notes")}
    assert store.import_history(part) == {
        "games": 1, "days": 1, "sessions": 1, "achievements": 1, "notes": 1, "skipped": 0,
    }  # fmt: skip
    again = store.export()
    for table in ("games", "daily", "sessions", "achievements", "notes"):
        assert again[table] == exported[table], table
    # The same file again adds nothing; its session overlaps the one now recorded.
    assert store.import_history(part) == {
        "games": 0, "days": 0, "sessions": 0, "achievements": 0, "notes": 0, "skipped": 1,
    }  # fmt: skip


def test_rows_for_unknown_games_and_recorded_time_are_skipped(store: Store, clock):
    store.run("INSERT INTO games(platform, game_id, name) VALUES(?,?,?)", XBOX, "x1", "Kept")
    store.run(
        "INSERT INTO sessions(platform, game_id, name, start, end, open) VALUES(?,?,?,?,?,0)",
        XBOX, "x1", "Kept", 1000, 5000,
    )  # fmt: skip
    added = store.import_history(
        {
            "games": [{"platform": XBOX, "game_id": "x1", "name": "Renamed", "minutes_total": 1}],
            "daily": [{"platform": STEAM, "game_id": "nope", "day": "2026-01-01", "minutes": 5}],
            "sessions": [
                {"platform": XBOX, "game_id": "x1", "start": 4000, "end": 6000},  # overlaps
                {"platform": XBOX, "game_id": "x1", "start": 6000, "end": 7000},  # no name, no source
                {"platform": XBOX, "game_id": "x1", "start": 6500, "end": 7500},  # overlaps the one just added
            ],
        }
    )
    assert added == {"games": 0, "days": 0, "sessions": 1, "achievements": 0, "notes": 0, "skipped": 3}
    assert store.one("SELECT name FROM games WHERE game_id='x1'")["name"] == "Kept"
    added_session = store.one("SELECT name, source FROM sessions WHERE start=6000")
    assert added_session == {"name": "Kept", "source": "import"}
    assert store.one("SELECT first_seen FROM games WHERE game_id='x1'")["first_seen"] is None
    store.import_history({"games": [{"platform": STEAM, "game_id": "new", "name": "New"}]})
    assert store.one("SELECT first_seen FROM games WHERE game_id='new'")["first_seen"] is not None


async def call(ws: Any, **msg: Any) -> dict[str, Any]:
    await ws.send_json_auto_id({"type": "game_ledger/import_history", **msg})
    return await ws.receive_json()


async def test_admins_restore_in_parts(hass, deps, clients, hass_ws_client, hass_read_only_access_token):
    entry = await setup(hass)
    ws = await hass_ws_client(hass)
    reply = await call(ws, games=[GAME, {**GAME, "game_id": "911", "extra": "dropped"}])
    assert reply["result"]["games"] == 2
    reply = await call(
        ws,
        sessions=[{"platform": STEAM, "game_id": "910", "start": 1700000000, "end": 1700003600, "device": "PC"}],
        finish=True,
    )
    assert reply["success"] and reply["result"]["sessions"] == 1
    store = entry.runtime_data.store
    assert await hass.async_add_executor_job(store.one, "SELECT device FROM sessions WHERE start=1700000000") == {
        "device": "PC"
    }
    member = await hass_ws_client(hass, hass_read_only_access_token)
    assert (await call(member, games=[GAME]))["error"]["code"] == "unauthorized"


@pytest.mark.parametrize(
    "bad",
    [
        {"games": [{**GAME, "platform": "nope"}]},
        {"games": [{**GAME, "name": ""}]},
        {"games": [{**GAME, "minutes_total": -1}]},
        {"daily": [{"platform": STEAM, "game_id": "910", "day": "yesterday", "minutes": 1}]},
        {"daily": [{"platform": STEAM, "game_id": "910", "day": "2026-01-01", "minutes": 2000}]},
        {"sessions": [{"platform": STEAM, "game_id": "910", "start": 10, "end": 10}]},
        {"sessions": [{"platform": STEAM, "game_id": "910", "start": 0, "end": 3 * 86400}]},
        {"achievements": [{"platform": STEAM, "game_id": "910", "ach_id": "a", "rarity": 101}]},
        {"notes": [{"platform": STEAM, "game_id": "910", "status": "lost"}]},
        {"notes": [{"platform": STEAM, "game_id": "910", "rating": 6}]},
        {"games": [GAME] * 20001},
    ],
)
async def test_every_row_is_checked(hass, deps, clients, hass_ws_client, bad):
    await setup(hass)
    ws = await hass_ws_client(hass)
    assert (await call(ws, **bad))["error"]["code"] == "invalid_format"
