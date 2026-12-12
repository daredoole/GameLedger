"""Security properties: input validation, authentication, injection, static files and secret handling."""

from __future__ import annotations

import logging

import pytest

from custom_components.game_ledger.api import ApiError, AuthError
from custom_components.game_ledger.const import CONF_PSN_TOKEN, CONF_SOURCES, EPIC, PSN, STATIC_URL, STEAM, XBOX

from .conftest import DATA, setup

SECRETS = (DATA["steam_api_key"], DATA["xbox_api_key"], DATA["steam_id"])


@pytest.mark.parametrize(
    "message",
    [
        {"type": "game_ledger/daily", "days": 0},
        {"type": "game_ledger/daily", "days": 9201},
        {"type": "game_ledger/daily", "days": "30; DROP TABLE daily"},
        {"type": "game_ledger/sessions", "days": -1},
        {"type": "game_ledger/recent", "limit": 0},
        {"type": "game_ledger/recent", "limit": 201},
        {"type": "game_ledger/recent", "offset": -1},
        {"type": "game_ledger/recent", "start": -1},
        {"type": "game_ledger/recent", "end": 2**63},
        {"type": "game_ledger/recent", "query": "x" * 101},
        {"type": "game_ledger/recent", "platform": "x" * 41},
        {"type": "game_ledger/game", "platform": "playstation", "game_id": "1"},
        {"type": "game_ledger/game", "platform": STEAM},
        {"type": "game_ledger/summary", "extra": "field"},
        {"type": "game_ledger/details", "platform": STEAM, "game_id": ""},
        {"type": "game_ledger/details", "platform": STEAM, "game_id": "x" * 129},
        {"type": "game_ledger/details", "platform": "playstation", "game_id": "1"},
        {"type": "game_ledger/friend", "platform": STEAM, "friend_id": "1/../../account"},
        {"type": "game_ledger/friend", "platform": XBOX, "friend_id": "1 OR 1=1"},
        {"type": "game_ledger/friend", "platform": STEAM, "friend_id": "1" * 21},
        {"type": "game_ledger/unlocks", "platform": STEAM, "game_id": "10", "friend_id": "abc"},
        {"type": "game_ledger/unlocks", "platform": STEAM, "game_id": "10"},
        {"type": "game_ledger/friends", "platform": STEAM},
    ],
)
async def test_websocket_rejects_malformed_input(hass, deps, clients, hass_ws_client, message):
    await setup(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(message)
    reply = await client.receive_json()
    assert reply["success"] is False
    assert reply["error"]["code"] == "invalid_format"


# Home Assistant hangs up on a bad token; aiohttp (3.14) can leave that server socket's heartbeat timer behind.
@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_websocket_requires_authentication(hass, deps, clients, hass_client_no_auth):
    await setup(hass)
    client = await hass_client_no_auth()
    async with client.ws_connect("/api/websocket") as ws:
        assert (await ws.receive_json())["type"] == "auth_required"
        await ws.send_json({"type": "auth", "access_token": "not-a-token"})
        assert (await ws.receive_json())["type"] == "auth_invalid"


@pytest.mark.parametrize("game_id", ["' OR '1'='1", "1; DROP TABLE games; --", "Sugar' --", "%", "_"])
async def test_game_ids_are_bound_not_interpolated(hass, deps, clients, hass_ws_client, game_id):
    await setup(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "game_ledger/game", "platform": EPIC, "game_id": game_id})
    assert (await client.receive_json())["error"]["code"] == "not_found"
    await client.send_json_auto_id({"type": "game_ledger/games"})
    assert {g["platform"] for g in (await client.receive_json())["result"]} == {STEAM, XBOX, EPIC}


async def test_static_path_serves_only_the_panel(hass, deps, clients, hass_client):
    await setup(hass)
    client = await hass_client()
    ok = await client.get(f"{STATIC_URL}/game-ledger-panel.js")
    assert ok.status == 200
    assert "javascript" in ok.headers["Content-Type"]
    for path in ("/../manifest.json", "/%2e%2e/manifest.json", "/..%2fapi.py", "/__init__.py", "/"):
        response = await client.get(STATIC_URL + path)
        assert response.status in (400, 403, 404), path  # 400: HA's security filter


async def test_failures_never_log_credentials(hass, deps, clients, caplog):
    caplog.set_level(logging.DEBUG)
    clients.steam.player.side_effect = RuntimeError("player exploded")
    clients.steam.owned.side_effect = ApiError("Steam is down")
    clients.xbox.titles.side_effect = AuthError("OpenXBL rejected the API key (HTTP 401)")
    clients.epic.playtime.side_effect = ApiError("Epic is down")
    entry = await setup(hass)
    assert "player exploded" in caplog.text  # the failures were logged
    for secret in SECRETS:
        assert secret not in caplog.text
    assert DATA["epic_token"]["account_id"] not in caplog.text
    for state in entry.runtime_data.ledger.status.values():
        assert not any(secret in str(state) for secret in SECRETS)


@pytest.mark.parametrize("game_id", ["10/../../ISteamUser", "10?key=x", "' OR 1=1 --", "%2e%2e%2f"])
async def test_lookups_only_reach_the_network_for_known_ids(hass, deps, clients, hass_ws_client, game_id):
    """A crafted id can never become part of a request to Steam, Xbox or Epic."""
    await setup(hass)
    client = await hass_ws_client(hass)
    for message in (
        {"type": "game_ledger/details", "platform": STEAM, "game_id": game_id},
        {"type": "game_ledger/details", "platform": XBOX, "game_id": game_id},
        {"type": "game_ledger/unlocks", "platform": STEAM, "game_id": game_id, "friend_id": "111"},
    ):
        await client.send_json_auto_id(message)
        assert (await client.receive_json())["error"]["code"] == "not_found"
    # Only the background genre lookup of library games reaches Steam's store pages.
    assert all(call.args != (game_id,) for call in clients.steam.details.await_args_list)
    clients.steam.news.assert_not_awaited()
    clients.steam.unlocks.assert_not_awaited()
    assert all(call.args != (game_id,) for call in clients.xbox.details.await_args_list)


@pytest.mark.parametrize("game_id", ["PPSA00001/../../trophy", "PPSA00001?npServiceName=x", "' OR 1=1 --", "%2e%2e%2f"])
async def test_playstation_lookups_only_reach_the_network_for_known_ids(hass, deps, clients, hass_ws_client, game_id):
    """A crafted id can never become part of a request to PlayStation, nor can an unknown friend."""
    await setup(hass, data={CONF_SOURCES: [PSN], CONF_PSN_TOKEN: {"refresh_token": "r", "account_id": "1"}})
    await hass.async_block_till_done(wait_background_tasks=True)
    client = await hass_ws_client(hass)
    for message in (
        {"type": "game_ledger/details", "platform": PSN, "game_id": game_id},
        {"type": "game_ledger/unlocks", "platform": PSN, "game_id": game_id, "friend_id": "5555"},
        {"type": "game_ledger/unlocks", "platform": PSN, "game_id": "PPSA00001", "friend_id": game_id},
    ):
        await client.send_json_auto_id(message)
        assert (await client.receive_json())["error"]["code"] in ("not_found", "invalid_format")
    assert all(game_id not in call.args for call in clients.psn.details.await_args_list)  # library games only
    clients.psn.unlocks.assert_not_awaited()


async def test_friend_data_never_reaches_diagnostics(hass, deps, clients):
    from custom_components.game_ledger.diagnostics import async_get_config_entry_diagnostics

    entry = await setup(hass)
    text = str(await async_get_config_entry_diagnostics(hass, entry))
    assert "Pal" not in text and "111" not in text and "2600" not in text


async def test_a_player_id_only_reaches_game_ledger_entries(hass, deps, clients, hass_ws_client):
    """entry_id picks a GameLedger player; another integration's entry, or a malformed id, is refused."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    await setup(hass)
    other = MockConfigEntry(domain="sun")
    other.add_to_hass(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "game_ledger/summary", "entry_id": other.entry_id})
    assert (await client.receive_json())["error"]["code"] == "not_loaded"
    for bad in ("", "x" * 65, 5):
        await client.send_json_auto_id({"type": "game_ledger/games", "entry_id": bad})
        assert (await client.receive_json())["error"]["code"] == "invalid_format"
