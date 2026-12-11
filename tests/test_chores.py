"""Earning play time by finishing chores on a to-do list."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from custom_components.game_ledger import chores
from custom_components.game_ledger.const import (
    CONF_CHORE_MINUTES,
    CONF_CHORES,
    CONF_IDLE_MINUTES,
    CONF_SHOW_PANEL,
    STEAM,
)
from custom_components.game_ledger.store import Store

from .conftest import setup
from .test_todo import backlog_setup

TODO = "todo.chores"


def test_each_chore_earns_once(store: Store, clock):
    assert store.earn_chores(["a", "b"], 15) == 0  # the first look only remembers
    assert store.earn_chores(["a", "b"], 15) == 0
    assert store.earn_chores(["a", "b", "c"], 15) == 15
    assert store.earn_chores(["c"], 15) == 0  # a and b unticked
    assert store.earn_chores(["a", "c"], 15) == 0  # ticked again: no more time
    assert store.earn_chores(["a", "c", "d", "e"], 20) == 40
    assert store.screen_time_status()["bonus"] == 55
    assert store.earn_chores([*"cde", *(str(n) for n in range(100))], 120) == 720 - 55  # capped for the day
    clock.tick(86400)
    assert store.earn_chores(["new"], 15) == 15  # the cap is per day
    assert len(store.meta("chores")["seen"]) == 106  # a and b still remembered


def test_the_remembered_chores_are_capped(store: Store, monkeypatch):
    monkeypatch.setattr("custom_components.game_ledger.store.CHORES_KEPT", 3)
    store.earn_chores(["a", "b"], 5)
    assert store.earn_chores(["c", "d"], 5) == 10
    assert store.meta("chores")["seen"] == ["c", "d", "a"]  # done now first, then the oldest drop off


def fake_list(monkeypatch, items: list[dict[str, Any]], fail: list[bool]) -> list[str]:
    calls: list[str] = []

    async def completed_items(hass: HomeAssistant, todo: str) -> list[str] | None:
        calls.append(todo)
        if fail and fail.pop(0):
            return None
        return [i["uid"] for i in items]

    monkeypatch.setattr(chores, "completed_items", completed_items)
    return calls


async def test_ticking_chores_adds_bonus_time(hass: HomeAssistant, deps, clients, monkeypatch):
    items = [{"uid": "1"}]
    fail: list[bool] = []
    calls = fake_list(monkeypatch, items, fail)
    hass.states.async_set(TODO, "2")
    options = {CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10, CONF_CHORES: TODO, CONF_CHORE_MINUTES: 20}
    entry = await setup(hass, options=options)
    coordinator = entry.runtime_data.coordinator
    assert calls == [TODO]
    assert coordinator.data["screen_time"]["bonus"] == 0  # done before: remembered, not counted

    items.append({"uid": "2"})
    hass.states.async_set(TODO, "1")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert coordinator.data["screen_time"]["bonus"] == 20

    fail.append(True)  # the list cannot be read: nothing changes
    items.append({"uid": "3"})
    hass.states.async_set(TODO, "0")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert coordinator.data["screen_time"]["bonus"] == 20
    hass.states.async_set(TODO, "3")  # read again: the third chore counts now
    await hass.async_block_till_done(wait_background_tasks=True)
    assert coordinator.data["screen_time"]["bonus"] == 40 and len(calls) == 4

    await hass.config_entries.async_unload(entry.entry_id)
    hass.states.async_set(TODO, "9")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 4  # no longer watched


async def test_without_a_chore_list(hass: HomeAssistant, deps, clients, monkeypatch):
    calls = fake_list(monkeypatch, [], [])
    await setup(hass)
    assert calls == []


async def test_reading_a_real_list(hass: HomeAssistant, deps, clients):
    """The backlog is a to-do list too: its finished games are completed items."""
    entry, entity_id = await backlog_setup(hass)
    done = await chores.completed_items(hass, entity_id)
    store = entry.runtime_data.store
    finished = await hass.async_add_executor_job(store.notes, STEAM, "12")
    assert len(done) == 1 and finished["status"] == "beaten"
    assert await chores.completed_items(hass, "todo.not_there") is None
