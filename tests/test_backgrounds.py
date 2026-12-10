"""Backgrounds for the look settings: Steam's equipped and Points Shop backgrounds, and a wallpaper search."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest

from custom_components.game_ledger.api import ApiError, SteamClient, WallhavenClient
from custom_components.game_ledger.const import CONF_SOURCES, CONF_XBOX_API_KEY, STEAM, XBOX
from custom_components.game_ledger.parsers import (
    STEAM_ITEMS,
    parse_steam_background,
    parse_steam_shop_backgrounds,
    parse_wallhaven,
)

from .conftest import FakeResponse, setup

H1, H2, H3 = "a" * 40, "b" * 40, "c" * 40
EQUIPPED = {
    "response": {
        "profile_background": {
            "communityitemid": "20110578426",
            "image_large": f"items/1675200/{H1}.jpg",
            "name": "Steam Deck",
            "item_title": "Steam Deck",
            "appid": 1675200,
            "movie_webm": f"items/1675200/{H2}.webm",
            "movie_mp4": f"items/1675200/{H3}.mp4",
        }
    }
}


def wall(wall_id: str = "l3119l", **over) -> dict:
    item = {
        "id": wall_id,
        "path": f"https://w.wallhaven.cc/full/{wall_id[:2]}/wallhaven-{wall_id}.jpg",
        "thumbs": {"large": f"https://th.wallhaven.cc/lg/{wall_id[:2]}/{wall_id}.jpg"},
        "resolution": "3840x2160",
    }
    item.update(over)
    return item


# ---- parsers ----------------------------------------------------------------------------------
def test_equipped_background_with_video():
    assert parse_steam_background(EQUIPPED) == {
        "title": "Steam Deck",
        "appid": 1675200,
        "image": f"{STEAM_ITEMS}1675200/{H1}.jpg",
        "webm": f"{STEAM_ITEMS}1675200/{H2}.webm",
        "mp4": f"{STEAM_ITEMS}1675200/{H3}.mp4",
    }


@pytest.mark.parametrize(
    "background",
    [
        {},
        {"image_large": ""},
        {"image_large": f"elsewhere/1/{H1}.jpg"},
        {"image_large": f"items/1/2/{H1}.jpg"},
        {"image_large": f"items/abc/{H1}.jpg"},
        {"image_large": "items/1/../../evil.jpg"},
        {"image_large": f"items/1/{H1}.svg"},
    ],
)
def test_anything_else_is_no_background(background):
    assert parse_steam_background({"response": {"profile_background": background}}) is None


def test_a_still_background_and_odd_fields():
    found = parse_steam_background(
        {
            "response": {
                "profile_background": {"image_large": f"items/7/{H1}.png", "name": "Dusk", "movie_webm": "x.webm"}
            }
        }
    )
    assert found == {"title": "Dusk", "appid": 7, "image": f"{STEAM_ITEMS}7/{H1}.png", "webm": None, "mp4": None}
    untitled = parse_steam_background({"response": {"profile_background": {"image_large": f"items/7/{H1}.jpg"}}})
    assert untitled["title"] == "Profile background"
    assert parse_steam_background(None) is None


def test_points_shop_backgrounds():
    data = {
        "response": {
            "definitions": [
                {
                    "appid": 1091500,
                    "community_item_class": 3,
                    "community_item_data": {
                        "item_title": "Rogue AI",
                        "item_image_large": f"{H1}.jpg",
                        "item_movie_webm": f"{H2}.webm",
                        "item_movie_mp4": f"{H3}.mp4",
                        "animated": True,
                    },
                },
                {"appid": 1091500, "community_item_class": 3, "community_item_data": {"item_image_large": f"{H2}.jpg"}},
                {"appid": 1091500, "community_item_class": 4, "community_item_data": {"item_image_large": f"{H1}.jpg"}},
                {"appid": 1091500, "community_item_class": 3, "community_item_data": {"item_image_large": "../x.jpg"}},
                {"appid": "x", "community_item_class": 3},
            ]
        }
    }
    assert parse_steam_shop_backgrounds(data) == [
        {
            "title": "Rogue AI",
            "appid": 1091500,
            "image": f"{STEAM_ITEMS}1091500/{H1}.jpg",
            "webm": f"{STEAM_ITEMS}1091500/{H2}.webm",
            "mp4": f"{STEAM_ITEMS}1091500/{H3}.mp4",
        },
        {
            "title": "Profile background",
            "appid": 1091500,
            "image": f"{STEAM_ITEMS}1091500/{H2}.jpg",
            "webm": None,
            "mp4": None,
        },
    ]
    assert parse_steam_shop_backgrounds(None) == []


def test_wallhaven_results_keep_only_wallhaven_images():
    data = {
        "data": [
            wall(),
            wall("zz9", path="https://evil.test/full/zz/wallhaven-zz9.jpg"),
            wall("zz9", thumbs={"large": "https://evil.test/lg/zz/zz9.jpg"}),
            wall("zz9", thumbs=None),
            wall("ZZ9"),
            wall("zz9", path=None),
        ],
        "meta": {"last_page": 28},
    }
    assert parse_wallhaven(data) == {
        "items": [
            {
                "id": "l3119l",
                "image": "https://w.wallhaven.cc/full/l3/wallhaven-l3119l.jpg",
                "thumb": "https://th.wallhaven.cc/lg/l3/l3119l.jpg",
                "resolution": "3840x2160",
                "page": "https://wallhaven.cc/w/l3119l",
            }
        ],
        "pages": 28,
    }
    assert parse_wallhaven({"data": [], "meta": {"last_page": 0}}) == {"items": [], "pages": 1}
    assert parse_wallhaven(None) == {"items": [], "pages": 1}


# ---- clients ----------------------------------------------------------------------------------
async def test_steam_profile_background_tolerates_control_characters(session_factory):
    body = json.dumps(EQUIPPED).replace('"Steam Deck"', '"Steam\\u0007Deck"', 1).replace("\\u0007", "\x07")
    session = session_factory(lambda m, u, k: FakeResponse(text=body))
    found = await SteamClient(session, "key", "76561197970323416").profile_background()
    assert found["image"].endswith(f"{H1}.jpg")
    assert session.calls[0][2]["params"]["steamid"] == "76561197970323416"


async def test_steam_shop_backgrounds_asks_for_profile_backgrounds(session_factory):
    session = session_factory(lambda m, u, k: FakeResponse(body={"response": {"definitions": []}}))
    steam = SteamClient(session, "key", "76561197970323416")
    assert await steam.shop_backgrounds([]) == []
    assert session.calls == []
    assert await steam.shop_backgrounds(["10", "20"]) == []
    params = session.calls[0][2]["params"]
    assert (params["appids[0]"], params["appids[1]"], params["community_item_classes[0]"]) == ("10", "20", 3)


async def test_wallhaven_search_is_safe_for_work_and_throttled(session_factory):
    session = session_factory(lambda m, u, k: FakeResponse(body={"data": [wall()], "meta": {"last_page": 2}}))
    client = WallhavenClient(session)
    found = await client.search("elden ring", 2)
    assert found["pages"] == 2 and found["items"][0]["id"] == "l3119l"
    _method, url, kwargs = session.calls[0]
    assert url == WallhavenClient.SEARCH
    assert kwargs["params"]["purity"] == "100" and kwargs["params"]["page"] == "2"
    assert kwargs["params"]["q"] == "elden ring"
    client.calls = [client.calls[0]] * WallhavenClient.LIMIT
    with pytest.raises(ApiError, match="too many"):
        await client.search("again")


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (FakeResponse(status=429), "HTTP 429"),
        (FakeResponse(exc=aiohttp.ClientConnectionError()), "ClientConnectionError"),
    ],
)
async def test_wallhaven_failures_are_api_errors(session_factory, response, message):
    client = WallhavenClient(session_factory(lambda m, u, k: response))
    with pytest.raises(ApiError, match=message):
        await client.search("x")


# ---- ledger and websocket ---------------------------------------------------------------------
async def call(client, **msg):
    await client.send_json_auto_id({"type": "game_ledger/backgrounds", **msg})
    return await client.receive_json()


async def test_steam_backgrounds_for_the_panel(hass, deps, clients, hass_ws_client):
    still = {"title": "Dusk", "appid": 10, "image": f"{STEAM_ITEMS}10/{H1}.jpg", "webm": None, "mp4": None}
    clients.steam.profile_background = AsyncMock(return_value=parse_steam_background(EQUIPPED))
    clients.steam.shop_backgrounds = AsyncMock(return_value=[still])
    entry = await setup(hass)
    store = entry.runtime_data.store
    await hass.async_add_executor_job(
        store.run, "INSERT INTO games(platform, game_id, name, minutes_total) VALUES(?,?,?,?)", STEAM, "CUSTOM", "x", 1
    )
    ws = await hass_ws_client(hass)
    result = (await call(ws, source="steam"))["result"]
    assert result["equipped"]["title"] == "Steam Deck"
    assert result["shop"] == [still]
    clients.steam.shop_backgrounds.assert_awaited_once_with(["10"])  # only Steam app ids
    await call(ws, source="steam")  # cached
    clients.steam.profile_background.assert_awaited_once()

    clients.steam.shop_backgrounds = AsyncMock(side_effect=ApiError("down"))
    await hass.async_add_executor_job(store.run, "DELETE FROM cache")
    assert (await call(ws, source="steam"))["result"]["shop"] == []


async def test_without_steam_there_is_nothing_from_steam(hass, deps, clients, hass_ws_client):
    await setup(hass, data={CONF_SOURCES: [XBOX], CONF_XBOX_API_KEY: "k"})
    ws = await hass_ws_client(hass)
    assert (await call(ws, source="steam"))["result"] == {"equipped": None, "shop": []}


async def test_wallpaper_search_for_the_panel(hass, deps, clients, hass_ws_client):
    await setup(hass)
    ws = await hass_ws_client(hass)
    search = AsyncMock(return_value={"items": [{"id": "l3119l"}], "pages": 3})
    with patch("custom_components.game_ledger.ledger.WallhavenClient") as make:
        make.return_value = MagicMock(search=search)
        first = (await call(ws, source="wallhaven", query="  Elden Ring ", page=2))["result"]
        again = (await call(ws, source="wallhaven", query="elden ring", page=2))["result"]
        assert first == again == {"items": [{"id": "l3119l"}], "pages": 3}
        search.assert_awaited_once_with("Elden Ring", 2)
        make.assert_called_once()

        search.side_effect = ApiError("busy")
        assert (await call(ws, source="wallhaven", query="other"))["result"] == {"items": [], "pages": 0}

    assert (await call(ws, source="wallhaven", query="   "))["error"]["code"] == "invalid_format"
    assert (await call(ws, source="wallhaven"))["error"]["code"] == "invalid_format"
    assert (await call(ws, source="wallhaven", query="x", page=51))["error"]["code"] == "invalid_format"
    assert (await call(ws, source="wallhaven", query="x" * 101))["error"]["code"] == "invalid_format"
    assert (await call(ws, source="elsewhere"))["error"]["code"] == "invalid_format"
