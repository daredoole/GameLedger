"""Where a session was played: what Steam, Xbox and PlayStation report, and handheld or streaming entities."""

from __future__ import annotations

import sqlite3
from typing import Any

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from custom_components.game_ledger.calendar import _event
from custom_components.game_ledger.const import CONF_DEVICES, DOMAIN, STEAM, XBOX
from custom_components.game_ledger.ledger import Ledger
from custom_components.game_ledger.store import Store, now

from .conftest import TZ, stub_steam, stub_xbox

STARTED = f"{DOMAIN}_session_started"


def test_a_session_keeps_the_last_device_seen(store: Store):
    store.presence(STEAM, "10", "Alpha", 1000, 300, "Steam Deck")
    store.presence(STEAM, "10", "Alpha", 1060, 300)  # not reported this time: kept
    assert store.one("SELECT device FROM sessions") == {"device": "Steam Deck"}
    store.presence(STEAM, "10", "Alpha", 1120, 300, "Moonlight")
    assert store.one("SELECT device, end FROM sessions") == {"device": "Moonlight", "end": 1120}


def test_hours_per_device(store: Store):
    t = now()
    for device, start, minutes in (("Steam Deck", 3600, 90), ("Steam Deck", 9000, 30), ("Moonlight", 20000, 60)):
        store.run(
            "INSERT INTO sessions(platform, game_id, name, start, end, open, device) VALUES(?,?,?,?,?,0,?)",
            STEAM,
            "10",
            "Alpha",
            t - start,
            t - start + minutes * 60,
            device,
        )
    store.run(
        "INSERT INTO sessions(platform, game_id, name, start, end, open) VALUES(?,?,?,?,?,0)",
        STEAM,
        "1",
        "A",
        t - 99,
        t,
    )
    store.run(  # a year and more ago
        "INSERT INTO sessions(platform, game_id, name, start, end, open, device) VALUES(?,?,?,?,?,0,?)",
        STEAM,
        "10",
        "Alpha",
        t - 400 * 86400,
        t - 399 * 86400,
        "VR",
    )
    assert store.devices(365) == [
        {"device": "Steam Deck", "sessions": 2, "hours": 2.0},
        {"device": "Moonlight", "sessions": 1, "hours": 1.0},
    ]
    assert store.summary()["devices"] == store.devices(365)
    assert {s["device"] for s in store.sessions(2)} == {"Steam Deck", "Moonlight", None}


def test_an_older_database_gains_the_device_column(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.executescript(
        "CREATE TABLE sessions(id INTEGER PRIMARY KEY, platform TEXT, game_id TEXT, name TEXT, "
        "start INTEGER, end INTEGER, open INTEGER DEFAULT 1, source TEXT DEFAULT 'live');"
        "INSERT INTO sessions(platform, game_id, name, start, end, open) VALUES('steam','1','A',1,61,0);"
        "PRAGMA user_version=4;"
    )
    db.close()
    store = Store(path, TZ)
    assert store.one("SELECT device FROM sessions") == {"device": None}
    assert store.one("PRAGMA user_version")["user_version"] == 5
    store.close()


def test_the_calendar_names_the_device():
    session: dict[str, Any] = {"platform": STEAM, "name": "Alpha", "start": 0, "end": 1800, "device": "Steam Deck"}
    event = _event(session)
    assert event.description == "Steam · Steam Deck · 30 min" and event.location == "Steam Deck"
    plain = _event({**session, "device": None})
    assert plain.description == "Steam · 30 min" and plain.location == "Steam"


async def test_a_device_entity_in_use_names_the_session(hass: HomeAssistant, store: Store):
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={CONF_DEVICES: ["binary_sensor.deck", "switch.stream"]})
    entry.add_to_hass(hass)
    events = async_capture_events(hass, STARTED)
    steam = stub_steam()
    player = {
        "personaname": "P",
        "gameid": "10",
        "gameextrainfo": "Alpha",
        "personastate": 1,
        "personastateflags": 1024,
    }
    steam.player.return_value = player
    ledger = Ledger(hass, entry, store, steam=steam, devices=entry.options[CONF_DEVICES])

    # Nothing chosen is on: what Steam says.
    hass.states.async_set("binary_sensor.deck", "off", {"friendly_name": "Steam Deck"})
    await ledger.steam_presence()
    assert store.one("SELECT device FROM sessions") == {"device": "Steam Deck or Big Picture"}

    # A chosen entity that is on wins; the first one on, in the order chosen.
    hass.states.async_set("binary_sensor.deck", "on", {"friendly_name": "Steam Deck"})
    hass.states.async_set("switch.stream", "on", {"friendly_name": "Moonlight"})
    await ledger.steam_presence()
    assert store.one("SELECT device FROM sessions") == {"device": "Steam Deck"}
    assert ledger.device_in_use() == "Steam Deck"
    hass.states.async_set("binary_sensor.deck", "off", {"friendly_name": "Steam Deck"})
    assert ledger.device_in_use() == "Moonlight"
    hass.states.async_remove("switch.stream")
    assert ledger.device_in_use() is None

    # The session started event says where.
    await hass.async_block_till_done()
    assert events[0].data["played_on"] == "Steam Deck or Big Picture"

    # No game: no device, even with an entity on.
    hass.states.async_set("binary_sensor.deck", "on", {"friendly_name": "Steam Deck"})
    steam.player.return_value = {"personaname": "P", "personastate": 1}
    await ledger.steam_presence()
    assert store.one("SELECT open FROM sessions") == {"open": 0}

    xbox = stub_xbox()
    xbox.presence.return_value = ("1A", "Gamma", "Xbox One")
    await Ledger(hass, entry, store, xbox=xbox).xbox_presence()  # no entities chosen: the console
    assert store.one("SELECT device FROM sessions WHERE platform=?", XBOX) == {"device": "Xbox One"}
    await Ledger(hass, entry, store, xbox=xbox, devices=["binary_sensor.deck"]).xbox_presence()  # cloud on the Deck
    assert store.one("SELECT device FROM sessions WHERE platform=?", XBOX) == {"device": "Steam Deck"}
