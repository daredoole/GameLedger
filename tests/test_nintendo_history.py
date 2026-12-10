"""Nintendo Switch history from before tracking began, from the Nintendo integration's daily summaries."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.game_ledger.api import NintendoClient
from custom_components.game_ledger.const import NINTENDO, NINTENDO_DOMAIN
from custom_components.game_ledger.importers import NINTENDO_HISTORY
from custom_components.game_ledger.parsers import parse_nintendo_history
from custom_components.game_ledger.store import Store

from .conftest import TZ, setup
from .test_nintendo import NINTENDO_DATA, nintendo_service


def ts(text: str) -> int:
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ).timestamp())


def played(title: Any, minutes: Any, image: Any = None) -> dict[str, Any]:
    return {"meta": {"applicationId": "0100", "title": title, "imageUri": image}, "playingTime": minutes}


def day(date: Any, *players: dict[str, Any]) -> dict[str, Any]:
    return {"date": date, "playingTime": 0, "players": list(players)}


def player(nickname: Any, *games: dict[str, Any]) -> dict[str, Any]:
    return {"profile": {"playerId": "p", "nickname": nickname}, "playingTime": 0, "playedGames": list(games)}


SUMMARIES = [
    day("2026-12-09", player("Alex", played("Ember Vale", 40, "https://img.test/ember.png"))),
    day(
        "2026-12-08",
        player("Sam", played("Ember Vale", 90)),
        player("alex", played("Ember Vale", 20), played("Quiet Harbor", 15), played("Quiet Harbor", 5)),
    ),
]


def test_daily_summaries_are_parsed_for_one_player():
    assert parse_nintendo_history(SUMMARIES, "ALEX") == [
        {
            "id": "ember-vale",
            "name": "Ember Vale",
            "image": "https://img.test/ember.png",
            "days": {"2026-12-09": 40, "2026-12-08": 20},
        },
        {"id": "quiet-harbor", "name": "Quiet Harbor", "image": None, "days": {"2026-12-08": 20}},
    ]


def test_odd_summaries_are_skipped():
    odd = [
        "not a day",
        day(None, player("Alex", played("Ember Vale", 5))),
        day("09/12/2026", player("Alex", played("Ember Vale", 5))),
        {"date": "2026-12-07"},  # no players
        day(
            "2026-12-06",
            "not a player",
            {"profile": None},
            player(None),
            player(
                "Alex",
                "not a game",
                {"meta": None, "playingTime": 5},
                played(None, 5),
                played("Ember Vale", True),
                played("Ember Vale", "5"),
                played("!!!", 5),  # no usable id
                played("Ember Vale", 0),
                played("Ember Vale", 99999),  # capped at a day
            ),
        ),
    ]
    assert parse_nintendo_history(odd, "Alex") == [
        {"id": "ember-vale", "name": "Ember Vale", "image": None, "days": {"2026-12-06": 1440}}
    ]
    assert parse_nintendo_history(None, "Alex") == []


def daily(store: Store) -> dict[tuple[str, str], float]:
    return {(r["game_id"], r["day"]): r["minutes"] for r in store.q("SELECT * FROM daily WHERE platform=?", NINTENDO)}


def ember(minutes: int) -> list[dict[str, Any]]:
    return [{"id": "ember-vale", "name": "Ember Vale", "minutes": minutes, "image": None}]


def test_history_fills_days_before_tracking_and_live_counting_goes_on(store: Store):
    # Tracking began on December 8 at 18:00 with Ember Vale already at 20 minutes that day.
    store.apply_usage(
        NINTENDO,
        [{"id": "ember-vale", "name": "Ember Vale", "minutes": 20, "image": None}],
        ts("2026-12-08 18:00"),
        "Switch",
    )
    store.upsert_game(NINTENDO, "ember-vale", last_played=ts("2026-12-08 18:00"))
    history = [
        {
            "id": "ember-vale",
            "name": "Ember Vale",
            "image": None,
            "days": {"2026-12-06": 30, "2026-12-08": 20, "2026-12-07": 0},
        },
        {"id": "quiet-harbor", "name": "Quiet Harbor", "image": "https://img.test/q.png", "days": {"2026-12-05": 45}},
        {"id": "starfall", "name": "Starfall", "image": None, "days": {"2026-12-09": 10}},  # tracked already
    ]
    assert store.import_daily_history(NINTENDO, history, "Switch", ts("2026-12-09 12:00"), NINTENDO_HISTORY) == 75
    assert daily(store) == {
        ("ember-vale", "2026-12-08"): 20,
        ("ember-vale", "2026-12-06"): 30,
        ("quiet-harbor", "2026-12-05"): 45,
    }
    games = {g["game_id"]: g for g in store.q("SELECT * FROM games WHERE platform=?", NINTENDO)}
    assert games["ember-vale"]["minutes_total"] == 50
    assert games["ember-vale"]["last_played"] == ts("2026-12-08 18:00")  # later play is kept
    assert games["quiet-harbor"]["minutes_total"] == 45
    assert games["quiet-harbor"]["last_played"] == ts("2026-12-05 12:00")
    assert "starfall" not in games

    # The next live reading counts only what is new.
    store.apply_usage(
        NINTENDO,
        [{"id": "ember-vale", "name": "Ember Vale", "minutes": 35, "image": None}],
        ts("2026-12-08 19:00"),
        "Switch",
    )
    assert daily(store)[("ember-vale", "2026-12-08")] == 35
    assert store.one("SELECT minutes_total m FROM games WHERE game_id='ember-vale'")["m"] == 65
    marked = {(r["id"], r["day"]): r.get("src") for r in store.daily(3650, at=ts("2026-12-09 12:00"))}
    assert marked == {
        ("ember-vale", "2026-12-08"): None,  # tracked
        ("ember-vale", "2026-12-06"): "imported",
        ("quiet-harbor", "2026-12-05"): "imported",
    }
    # A second import adds nothing.
    assert store.import_daily_history(NINTENDO, history, "Switch", ts("2026-12-09 12:00"), NINTENDO_HISTORY) == 0


async def test_the_client_reads_the_loaded_switch(hass: HomeAssistant):
    client = NintendoClient(hass, "missing", "Alex")
    assert client.history() is None  # no such device

    nintendo = MockConfigEntry(domain=NINTENDO_DOMAIN)
    nintendo.add_to_hass(hass)
    other = MockConfigEntry(domain="other")
    other.add_to_hass(hass)
    registry = dr.async_get(hass)
    switch = registry.async_get_or_create(config_entry_id=other.entry_id, identifiers={("other", "x")})
    assert NintendoClient(hass, switch.id, "Alex").history() is None  # not a Nintendo device

    switch = registry.async_get_or_create(
        config_entry_id=nintendo.entry_id, identifiers={(NINTENDO_DOMAIN, "acct_abc")}
    )
    client = NintendoClient(hass, switch.id, "Alex")
    assert client.history() is None  # the Nintendo entry is not loaded
    nintendo.mock_state(hass, ConfigEntryState.LOADED)
    assert client.history() is None  # nothing at runtime_data
    nintendo.runtime_data = SimpleNamespace(api=SimpleNamespace(devices={"abc": SimpleNamespace(daily_summaries=[])}))
    assert client.history() is None  # not fetched yet
    nintendo.runtime_data.api.devices["abc"].daily_summaries = SUMMARIES
    assert [g["id"] for g in client.history()] == ["ember-vale", "quiet-harbor"]
    nintendo.mock_state(hass, ConfigEntryState.NOT_LOADED)  # nothing for Home Assistant to unload at the end


async def test_history_is_imported_once(hass: HomeAssistant, deps):
    await nintendo_service(hass, {"Alex": []})
    history = [{"id": "ember-vale", "name": "Ember Vale", "image": None, "days": {"2020-01-01": 30}}]
    with patch.object(NintendoClient, "history", return_value=None) as unavailable:
        entry = await setup(hass, data=NINTENDO_DATA)
        ledger = entry.runtime_data.ledger
        assert unavailable.called
    store = entry.runtime_data.store
    assert await hass.async_add_executor_job(store.meta, "nintendo_history") is None
    with patch.object(NintendoClient, "history", return_value=history) as found:
        await ledger.run_job(ledger.jobs["nintendo"])
        await ledger.run_job(ledger.jobs["nintendo"])
    assert found.call_count == 1
    info = await hass.async_add_executor_job(store.meta, "nintendo_history")
    assert info["minutes"] == 30
