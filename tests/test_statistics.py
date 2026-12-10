"""Long-term statistics of play time per platform."""

from __future__ import annotations

from datetime import datetime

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


async def test_play_time_is_imported_and_kept_up_to_date(hass, deps, clients, clock):
    entry = await setup(hass)
    store = entry.runtime_data.store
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
