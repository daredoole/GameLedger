"""Export: the player's history as plain data, for the player or an admin."""

from __future__ import annotations

from typing import Any

from custom_components.game_ledger.const import CONF_PERSON, STEAM, XBOX
from custom_components.game_ledger.store import EXPORT_FORMAT, EXPORT_VERSION, Store

from .conftest import setup


def seed(store: Store) -> None:
    store.run(
        "INSERT INTO games(platform, game_id, name, minutes_total, last_played, ach_unlocked, ach_total, cover_urls) "
        "VALUES(?,?,?,?,?,?,?,?)",
        STEAM, "910", "Quiet Harbor", 600, 1700000000, 1, 2, '["https://cdn.example/c.jpg"]',
    )  # fmt: skip
    store.run("INSERT INTO daily VALUES(?,?,?,?,?)", STEAM, "910", "2026-11-02", 61.0, "live")
    store.run("INSERT INTO daily VALUES(?,?,?,?,?)", STEAM, "910", "2026-11-03", 0.0, "live")
    store.run("INSERT INTO estimates VALUES(?,?,?,?,?)", STEAM, "910", "2026-11-01", 30.0, "evidence")
    store.run(
        "INSERT INTO sessions(platform, game_id, name, start, end, open, source, device) VALUES(?,?,?,?,?,?,?,?)",
        STEAM, "910", "Quiet Harbor", 1700000000, 1700003600, 0, "live", "Steam Deck",
    )  # fmt: skip
    store.run(
        "INSERT INTO sessions(platform, game_id, name, start, end, open) VALUES(?,?,?,?,?,?)",
        STEAM, "910", "Quiet Harbor", 1700010000, None, 1,
    )  # fmt: skip
    store.run(
        "INSERT INTO achievements(platform, game_id, ach_id, name, unlocked, unlocked_at, rarity) "
        "VALUES(?,?,?,?,?,?,?)",
        STEAM, "910", "a", "First", 1, 1700001000, 12.5,
    )  # fmt: skip
    store.run("INSERT INTO friends(platform, friend_id, name) VALUES(?,?,?)", XBOX, "f1", "Someone else")
    store.set_notes(STEAM, "910", "playing", 4, "Calm", None)


def test_the_export_has_the_players_history_and_nothing_else(store: Store):
    seed(store)
    out = store.export()
    assert out["format"] == EXPORT_FORMAT and out["version"] == EXPORT_VERSION
    assert set(out) == {
        "format",
        "version",
        "exported_at",
        "games",
        "daily",
        "estimates",
        "sessions",
        "achievements",
        "notes",
    }
    assert out["games"] == [
        {
            "platform": STEAM,
            "game_id": "910",
            "name": "Quiet Harbor",
            "minutes_total": 600,
            "last_played": 1700000000,
            "ach_unlocked": 1,
            "ach_total": 2,
            "score_unlocked": None,
            "score_total": None,
            "first_seen": None,
        }
    ]
    assert out["daily"] == [
        {"platform": STEAM, "game_id": "910", "day": "2026-11-02", "minutes": 61.0, "source": "live"}
    ]
    assert [e["day"] for e in out["estimates"]] == ["2026-11-01"]
    assert out["sessions"] == [
        {
            "platform": STEAM,
            "game_id": "910",
            "name": "Quiet Harbor",
            "start": 1700000000,
            "end": 1700003600,
            "source": "live",
            "device": "Steam Deck",
        }
    ]  # the open session is still going
    assert out["achievements"][0]["name"] == "First"
    assert out["notes"][0]["notes"] == "Calm"
    assert "Someone else" not in repr(out)


async def call(ws: Any) -> dict[str, Any]:
    await ws.send_json_auto_id({"type": "game_ledger/export"})
    return await ws.receive_json()


async def test_the_player_or_an_admin_exports(
    hass, deps, clients, hass_ws_client, hass_read_only_user, hass_read_only_access_token, hass_admin_user
):
    entry = await setup(hass, options={CONF_PERSON: "person.alex"})
    await hass.async_add_executor_job(seed, entry.runtime_data.store)
    admin = await hass_ws_client(hass)
    member = await hass_ws_client(hass, hass_read_only_access_token)

    hass.states.async_set("person.alex", "home", {"user_id": hass_admin_user.id})
    reply = await call(admin)
    assert reply["success"] and reply["result"]["player"] == entry.title
    assert "Quiet Harbor" in [g["name"] for g in reply["result"]["games"]]
    assert (await call(member))["error"]["code"] == "unauthorized"

    hass.states.async_set("person.alex", "home", {"user_id": hass_read_only_user.id})
    assert (await call(member))["success"]
