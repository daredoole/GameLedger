"""Long-term statistics of play time per platform."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, patch

from homeassistant.components.recorder.statistics import list_statistic_ids, statistics_during_period
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.game_ledger.const import STEAM, XBOX
from custom_components.game_ledger.statistics import async_update_statistics, statistic_id
from custom_components.game_ledger.store import Store

from .conftest import setup

T0 = int(datetime.fromisoformat("2026-12-09 17:00:00+00:00").timestamp())  # the frozen clock
H = 3600


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder has to start before Home Assistant does."""
    return


def add(store: Store, platform: str, start: int, end: int, open_: int = 0) -> int:
    store.run(
        "INSERT INTO sessions(platform, game_id, name, start, end, open) VALUES(?,?,?,?,?,?)",
        platform,
        "10",
        "Ember Vale",
        start,
        end,
        open_,
    )
    return store.one("SELECT MAX(id) id FROM sessions")["id"]


def test_sessions_are_split_into_clock_hours(store: Store):
    add(store, STEAM, T0 - 5 * H + 1800, T0 - 3 * H + 900)  # 30 min, 60 min, 15 min
    add(store, STEAM, T0 - 5 * H + 120, T0 - 5 * H + 720)  # 10 more min in the first hour
    add(store, XBOX, T0 - 1800, T0 + 1800)  # running past `until`: only the part before
    add(store, XBOX, T0 - 4 * H, T0 - 4 * H)  # zero length
    add(store, XBOX, T0 + H, T0 + 2 * H)  # after `until`
    assert store.hourly_play(T0) == {
        STEAM: {T0 - 5 * H: 40.0, T0 - 4 * H: 60.0, T0 - 3 * H: 15.0},
        XBOX: {T0 - H: 30.0},
    }


async def stats(hass, sid: str, since: int) -> list[tuple[int, float, float]]:
    rows = await hass.async_add_executor_job(
        statistics_during_period,
        hass,
        dt_util.utc_from_timestamp(since),
        None,
        {sid},
        "hour",
        None,
        {"state", "sum"},
    )
    return [(int(r["start"]), round(r["state"], 3), round(r["sum"], 3)) for r in rows.get(sid, [])]


async def test_play_time_is_imported_and_kept_up_to_date(hass, deps, clients, clock, request):
    entry = await setup(hass)
    store = entry.runtime_data.store
    await hass.async_block_till_done(wait_background_tasks=True)  # the first write at setup is done
    await async_wait_recording_done(hass)
    # Only this test's writes from here: no background sync touching sessions, no scheduled statistics.
    entry.runtime_data.ledger.closed = True
    stub = patch("custom_components.game_ledger.async_update_statistics", AsyncMock())
    stub.start()
    request.addfinalizer(stub.stop)
    await hass.async_add_executor_job(store.run, "DELETE FROM sessions")
    first = await hass.async_add_executor_job(add, store, STEAM, T0 - 30 * 86400, T0 - 30 * 86400 + 5400)
    await hass.async_add_executor_job(add, store, STEAM, T0 - 2 * H, T0 - H - 1800)

    await async_update_statistics(hass, entry, store)
    await async_wait_recording_done(hass)
    sid = statistic_id(entry.entry_id, STEAM)
    assert sid == f"game_ledger:{entry.entry_id.lower()}_steam_play_time"
    # The whole history, played hours only.
    assert await stats(hass, sid, T0 - 31 * 86400) == [
        (T0 - 30 * 86400, 1.0, 1.0),
        (T0 - 30 * 86400 + H, 0.5, 1.5),
        (T0 - 2 * H, 0.5, 2.0),
    ]
    ids = await hass.async_add_executor_job(list_statistic_ids, hass, {sid})
    assert ids[0]["name"] == "GameLedger Steam play time" and ids[0]["statistics_unit_of_measurement"] == "h"

    # Two hours later: a new session, and the recent one turned out shorter. The last week is written
    # again, so the hour that is no longer played goes back to zero and the sums carry on.
    clock.tick(2 * H)
    await hass.async_add_executor_job(store.run, "UPDATE sessions SET end=? WHERE id!=?", T0 - 2 * H + 600, first)
    await hass.async_add_executor_job(add, store, STEAM, T0, T0 + 1800)
    await async_update_statistics(hass, entry, store)
    await async_wait_recording_done(hass)
    recent = await stats(hass, sid, T0 - 2 * H)
    assert recent[0] == (T0 - 2 * H, round(10 / 60, 3), round(1.5 + 10 / 60, 3))
    assert recent[1] == (T0 - H, 0.0, round(1.5 + 10 / 60, 3))
    assert recent[2] == (T0, 0.5, round(2.0 + 10 / 60, 3))
    assert recent[3] == (T0 + H, 0.0, round(2.0 + 10 / 60, 3))
    assert len(recent) == 4  # the hour going on now waits until it is complete
    assert (await stats(hass, sid, T0 - 31 * 86400))[0] == (T0 - 30 * 86400, 1.0, 1.0)  # older hours kept


async def test_a_full_update_rewrites_every_hour_after_an_import(hass, deps, clients, clock):
    entry = await setup(hass)
    store = entry.runtime_data.store

    def fill():
        store.run("DELETE FROM sessions")
        store.run("DELETE FROM samples")
        store.run("INSERT INTO samples(platform, game_id, ts, minutes_total) VALUES('steam','10',?,0)", T0 - 3 * H)
        add(store, STEAM, T0 - 2 * H, T0 - H)

    await hass.async_add_executor_job(fill)
    sid = statistic_id(entry.entry_id, STEAM)
    await async_update_statistics(hass, entry, store)  # the first import
    await async_wait_recording_done(hass)
    clock.tick(H)
    await async_update_statistics(hass, entry, store)  # an hourly update: zero hours too
    await async_wait_recording_done(hass)
    assert (await stats(hass, sid, T0 - 10 * H))[-1] == (T0, 0.0, 1.0)

    # Ten days before tracking began, an imported session: every later sum grows by it.
    await hass.async_add_executor_job(add, store, STEAM, T0 - 10 * 86400, T0 - 10 * 86400 + 1800)
    await async_update_statistics(hass, entry, store)  # an ordinary update only rewrites the last week
    await async_wait_recording_done(hass)
    rows = await stats(hass, sid, T0 - 11 * 86400)
    assert rows[0][0] > T0 - 10 * 86400  # the imported hour is not there yet
    assert any(r[2] == 0.0 for r in rows)  # and older zero hours still have the old sum
    await async_update_statistics(hass, entry, store, full=True)
    await async_wait_recording_done(hass)
    rows = await stats(hass, sid, T0 - 11 * 86400)
    assert rows[0] == (T0 - 10 * 86400, 0.5, 0.5)
    assert rows[-1] == (T0, 0.0, 1.5)
    assert all(r[2] >= 0.5 for r in rows)  # the zero hours carry the new sum too
