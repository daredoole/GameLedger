"""Accounting examples for reversible corrections, using synthetic closed sessions."""

from __future__ import annotations

from datetime import datetime

import pytest

from custom_components.game_ledger.const import STEAM

from .conftest import TZ, setup


def epoch(wall_time: str) -> int:
    return int(datetime.strptime(wall_time, "%Y-%m-%d %H:%M").replace(tzinfo=TZ).timestamp())


def add_session(store, start: int, end: int) -> None:
    store.run(
        "INSERT INTO sessions(platform,game_id,name,start,end,open) VALUES(?,?,?,?,?,0)",
        STEAM,
        "900001",
        "Starfall Tactics",
        start,
        end,
    )


@pytest.mark.parametrize(
    ("platform_minutes", "expected"),
    [(0, (120, 60)), (90, (120, 90)), (150, (150, 150))],
)
def test_daily_total_after_a_shorter_session(store, platform_minutes, expected):
    """Compare two independent days with the same platform evidence."""
    days = ["2026-12-07", "2026-12-08"]
    for day, length in zip(days, (120, 60), strict=True):
        start = epoch(day + " 12:00")
        add_session(store, start, start + length * 60)
        if platform_minutes:
            store.attribute(STEAM, "900001", start, start + 3 * 3600, platform_minutes)
    rows = store.daily(3, estimates=False, at=epoch("2026-12-09 12:00"))
    assert [(r["day"], r["minutes"]) for r in rows] == list(zip(days, expected, strict=True))


@pytest.mark.parametrize(
    ("first", "next_day", "minutes"),
    [("2026-03-07", "2026-03-08", 150), ("2026-10-31", "2026-11-01", 270)],
)
def test_overnight_session_uses_elapsed_minutes_on_clock_change(store, first, next_day, minutes):
    """Both sides of midnight belong to the accounting day in Home Assistant."""
    start = epoch(first + " 23:30")
    end = epoch(next_day + " 03:30")
    add_session(store, start, end)
    rows = store.daily(2, estimates=False, at=end)
    assert [(r["day"], r["minutes"]) for r in rows] == [(first, 30), (next_day, minutes)]


def test_preview_preserves_originals_and_splits_other_sessions(store):
    start = epoch("2026-12-07 23:00")
    end = start + 7200
    add_session(store, start, end)
    add_session(store, start - 3600, end + 900)
    store.attribute(STEAM, "900001", start, end, 120)
    store.upsert_game(STEAM, "900001", name="Starfall Tactics")
    before = store.export()
    session = store.sessions(30)[1]
    assert session["id"] in {s["id"] for s in store.game_detail(STEAM, "900001")["sessions"]}
    assert store.session_preview(session["id"], STEAM, "900001", start, end) == [
        {"day": "2026-12-07", "start": start, "end": start + 3600, "other": 7200, "minutes": 0},
        {"day": "2026-12-08", "start": start + 3600, "end": end, "other": 4500, "minutes": 0},
    ]
    assert before == store.export()
    store.attribute(STEAM, "900001", start, end, 120)
    days = store.session_preview(session["id"], STEAM, "900001", start, end)
    assert [d["minutes"] for d in days] == [0, 120]


async def test_preview_requires_the_same_closed_session(hass, deps, clients, hass_ws_client):

    entry = await setup(hass)
    store = entry.runtime_data.store
    client = await hass_ws_client(hass)
    start = epoch("2026-12-07 23:00")
    end = start + 3600
    add_session(store, start, end)
    sid = store.one("SELECT id FROM sessions WHERE game_id='900001'")["id"]

    async def preview(**fields):
        msg = {
            "type": "game_ledger/session_preview",
            "entry_id": entry.entry_id,
            "session_id": sid,
            "platform": STEAM,
            "game_id": "900001",
            "start": start,
            "end": end,
        }
        await client.send_json_auto_id({**msg, **fields})
        return await client.receive_json()

    assert (await preview())["result"] == [{"day": "2026-12-07", "start": start, "end": end, "other": 0, "minutes": 0}]
    assert (await preview(session_id=-1))["error"]["code"] == "invalid_format"
    assert (await preview(end=end + 1))["error"]["code"] == "not_found"
    assert (await preview(game_id="another"))["error"]["code"] == "not_found"
    store.run("UPDATE sessions SET open=1 WHERE id=?", sid)
    assert (await preview())["error"]["code"] == "not_found"
