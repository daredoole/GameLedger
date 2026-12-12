"""Game details, news and friends: parsers, clients, store, ledger and websocket commands."""

from __future__ import annotations

import time
from typing import Any
from unittest.mock import AsyncMock

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.game_ledger import parsers as p
from custom_components.game_ledger.api import ApiError, AuthError, EpicClient, NeedsAction, SteamClient, XboxClient
from custom_components.game_ledger.const import (
    CONF_IDLE_MINUTES,
    CONF_SHOW_PANEL,
    CONF_TRACK_FRIENDS,
    DOMAIN,
    EPIC,
    STEAM,
    XBOX,
)
from custom_components.game_ledger.ledger import Ledger

from .conftest import FakeResponse, FakeSession, friend, setup, stub_epic, stub_steam, stub_xbox
from .test_api import STEAMID, routes

# ---- parsers ----------------------------------------------------------------------------


def test_clean_text():
    assert p.clean_text(None) == ""
    raw = (
        "<p>Big <b>update</b>&amp; fixes</p>[h1]Notes[/h1][list][*]One[/list]"
        "[img]https://x/y.png[/img]{STEAM_CLAN_IMAGE}/1/a.png See https://example.com now<br/>end"
    )
    assert p.clean_text(raw) == "Big update & fixes Notes One See now end"
    long = "word " * 50
    short = p.clean_text(long, 20)
    assert short.endswith("…") and len(short) <= 20


def test_safe_url():
    assert p.safe_url(None) is None
    assert p.safe_url("  ") is None
    assert p.safe_url("javascript:alert(1)") is None
    assert p.safe_url("data:text/html,x") is None
    assert p.safe_url("http://") is None
    assert p.safe_url("/relative") is None
    assert p.safe_url("//cdn.example/a.png") == "https://cdn.example/a.png"
    assert p.safe_url("http://example.com/a") == "https://example.com/a"
    assert p.safe_url(" https://example.com/b ") == "https://example.com/b"


def test_iso_day_and_names():
    assert p.iso_day("2021-12-08T00:00:00.0000000Z") == "2021-12-08"
    assert p.iso_day(None) is None
    assert p.iso_day("1960-01-01T00:00:00Z") is None
    assert p._names(["A", " ", None, 3, "B", "C", "D", "E"]) == ["A", "B", "C", "D"]
    assert p._names(None) == []


STEAM_STORE = {
    "12210": {
        "success": True,
        "data": {
            "short_description": "Niko &amp; friends",
            "release_date": {"coming_soon": False, "date": "Mar 24, 2020"},
            "developers": ["Rockstar North"],
            "publishers": ["Rockstar Games"],
            "genres": [{"description": "Action"}, {"id": "2"}],
            "screenshots": [
                {"path_thumbnail": "https://cdn/t1.jpg", "path_full": "https://cdn/f1.jpg"},
                {"path_thumbnail": "javascript:x", "path_full": "https://cdn/f2.jpg"},
            ],
            "website": "http://www.rockstargames.com/iv",
            "metacritic": {"score": 90, "url": "https://www.metacritic.com/game/x"},
            "background_raw": "https://cdn/bg.jpg",
        },
    }
}


def test_steam_details():
    assert p.parse_steam_details(None, "1") is None
    assert p.parse_steam_details({"1": {"success": False}}, "1") is None
    assert p.parse_steam_details({"1": {"success": True, "data": []}}, "1") is None
    info = p.parse_steam_details(STEAM_STORE, "12210")
    assert info == {
        "trailers": [],
        "dlc": [],
        "description": "Niko & friends",
        "release_date": "Mar 24, 2020",
        "coming_soon": False,
        "developers": ["Rockstar North"],
        "publishers": ["Rockstar Games"],
        "genres": ["Action"],
        "screenshots": [{"thumb": "https://cdn/t1.jpg", "full": "https://cdn/f1.jpg"}],
        "website": "https://www.rockstargames.com/iv",
        "store_url": "https://store.steampowered.com/app/12210/",
        "score": 90,
        "score_url": "https://www.metacritic.com/game/x",
        "background": "https://cdn/bg.jpg",
    }
    movie = "https://video.steamstatic.com/one.mp4?42"
    details = p.parse_steam_details(
        {
            "1": {
                "success": True,
                "data": {
                    "movies": [None, {}, {"mp4": {"max": movie}}, {"mp4": {"480": "https://evil.test/one.mp4"}}],
                    "dlc": [42, -1, True, "other"],
                },
            }
        },
        "1",
    )
    assert details and details["trailers"] == [movie] and details["dlc"] == [42]
    soon = p.parse_steam_details(
        {
            "5": {
                "success": True,
                "data": {"about_the_game": "Soon", "release_date": {"coming_soon": True, "date": "Q3"}},
            }
        },
        "5",
    )
    assert soon["release_date"] is None and soon["coming_soon"] is True and soon["score"] is None
    assert soon["description"] == "Soon" and soon["background"] is None


def test_steam_news():
    data = {
        "appnews": {
            "newsitems": [
                {"gid": "1", "title": "Old news", "date": 100, "url": "https://s/1", "contents": "a", "tags": None},
                {"gid": "2", "title": "Patch 1.2", "date": 300, "url": "javascript:x", "contents": "<b>fixes</b>"},
                {"gid": "3", "title": "Patch 1.2", "date": 300},
                {"gid": "4", "title": "", "date": 400},
                {"title": "Winter sale", "date": 200, "tags": ["patchnotes"]},
                {"gid": "6", "title": "Undated"},
            ]
        }
    }
    news = p.parse_steam_news(data)
    assert [n["title"] for n in news] == ["Patch 1.2", "Winter sale", "Old news", "Undated"]
    assert news[0] == {"id": "2", "title": "Patch 1.2", "date": 300, "url": None, "excerpt": "fixes", "patch": True}
    assert news[1]["patch"] is True and news[1]["id"] == "2"
    assert news[2]["patch"] is False and news[3]["date"] is None
    assert len(p.parse_steam_news(data, limit=1)) == 1
    assert p.parse_steam_news(None) == []


def test_steam_friend_parsers():
    ids = p.parse_steam_friend_ids(
        {
            "friendslist": {
                "friends": [
                    {"steamid": "1", "relationship": "friend", "friend_since": 100},
                    {"steamid": "2"},
                    {"steamid": "3", "relationship": "requestrecipient"},
                    {"relationship": "friend"},
                ]
            }
        }
    )
    assert ids == {"1": 100, "2": None}
    assert p.parse_steam_friend_ids(None) == {}
    players = {
        "response": {
            "players": [
                {
                    "steamid": "1",
                    "personaname": "Pal",
                    "avatarfull": "https://a/1.jpg",
                    "personastate": 1,
                    "gameid": "10",
                    "gameextrainfo": "Counter-Strike",
                    "lastlogoff": 50,
                    "realname": "Never Stored",
                },
                {"steamid": "2", "avatarmedium": "https://a/2.jpg", "communityvisibilitystate": 1},
                {"steamid": "9", "personaname": "Stranger"},
                {"steamid": "1b", "personaname": "x"},
            ]
        }
    }
    friends = p.parse_steam_friends(players, {**ids, "1b": None})
    assert friends[0] == {
        "friend_id": "1",
        "name": "Pal",
        "avatar_url": "https://a/1.jpg",
        "online": 1,
        "status": "Playing Counter-Strike",
        "game_id": "10",
        "game_name": "Counter-Strike",
        "last_seen": 50,
        "since": 100,
        "score": None,
        "private": 0,
    }
    assert "Never Stored" not in str(friends)
    assert friends[1]["name"] == "Steam friend" and friends[1]["status"] == "Offline"
    assert friends[1]["online"] == 0 and friends[1]["private"] == 1 and friends[1]["last_seen"] is None
    assert [f["friend_id"] for f in friends] == ["1", "2", "1b"]
    odd = p.parse_steam_friends({"response": {"players": [{"steamid": "1", "personastate": 9}]}}, {"1": None})
    assert odd[0]["status"] == "Online"
    assert p.parse_steam_friends(None, {}) == []


def test_steam_unlocks():
    assert p.parse_steam_unlocks({"playerstats": {"success": False}}) is None
    assert p.parse_steam_unlocks(None) is None
    data = {
        "playerstats": {
            "success": True,
            "achievements": [
                {"apiname": "A", "achieved": 1, "unlocktime": 500},
                {"apiname": "B", "achieved": 0, "unlocktime": 0},
                {"achieved": 1},
            ],
        }
    }
    assert p.parse_steam_unlocks(data) == {"A": 500, "B": 0}


def test_xbox_friends():
    data = {
        "people": [
            {
                "xuid": "2533",
                "gamertag": "XPal",
                "realName": "Never Stored",
                "displayPicRaw": "http://images-eds-ssl.xboxlive.com/image?url=a",
                "gamerScore": "28450",
                "presenceState": "Online",
                "presenceText": "Playing Halo Infinite",
                "lastSeenDateTimeUtc": "2024-01-15T18:45:00Z",
                "addedDateTimeUtc": "2019-04-15T22:30:00.0000000Z",
            },
            {"xuid": "2534", "displayName": "Home", "presenceState": "Online", "presenceText": "Home"},
            {"xuid": "2535", "presenceState": "Offline", "presenceText": "Last seen 2h ago", "gamerScore": ""},
            {"xuid": "not-a-number"},
        ]
    }
    friends = p.parse_xbox_friends(data)
    assert [f["name"] for f in friends] == ["XPal", "Home", "Xbox friend"]
    assert friends[0]["game_name"] == "Halo Infinite" and friends[0]["score"] == 28450 and friends[0]["online"] == 1
    assert friends[0]["avatar_url"].startswith("https://") and "Never Stored" not in str(friends)
    assert friends[0]["since"] == p.parse_iso("2019-04-15T22:30:00Z")
    assert friends[1]["game_name"] is None and friends[1]["status"] == "Home"
    assert friends[2]["status"] == "Offline" and friends[2]["score"] is None and friends[2]["avatar_url"] is None
    assert p.parse_xbox_friends(None) == []


def test_xbox_details():
    assert p.parse_xbox_details(None) is None
    assert p.parse_xbox_details({"Products": ["x"]}) is None
    product = {
        "ProductId": "9NBLGGH4PBBM",
        "LocalizedProperties": [
            {
                "ProductDescription": "Long " * 5,
                "DeveloperName": "Halo Studios",
                "PublisherName": "Xbox Game Studios",
                "PublisherWebsiteUri": "https://www.halowaypoint.com",
                "Images": [
                    {"ImagePurpose": "Screenshot", "Uri": "//store-images.s-microsoft.com/image/s1"},
                    {"ImagePurpose": "TitledHeroArt", "Uri": "//store-images.s-microsoft.com/image/h"},
                    {"ImagePurpose": "Logo"},
                ],
            }
        ],
        "MarketProperties": [{"OriginalReleaseDate": "2021-12-08T00:00:00.0000000Z"}],
        "Properties": {"Categories": ["Shooter", "Action & adventure"]},
    }
    info = p.parse_xbox_details({"Products": [product]})
    assert info["description"] == "Long Long Long Long Long"
    assert info["release_date"] == "2021-12-08" and info["genres"] == ["Shooter", "Action & adventure"]
    assert info["developers"] == ["Halo Studios"] and info["publishers"] == ["Xbox Game Studios"]
    assert info["screenshots"] == [
        {
            "thumb": "https://store-images.s-microsoft.com/image/s1?w=480",
            "full": "https://store-images.s-microsoft.com/image/s1?w=1920",
        }
    ]
    assert info["store_url"] == "https://www.xbox.com/games/store/x/9NBLGGH4PBBM"
    assert info["background"] == "https://store-images.s-microsoft.com/image/h?w=1920"
    assert info["website"] == "https://www.halowaypoint.com"
    bare = p.parse_xbox_details(
        {"Products": [{"ProductId": "../x", "Properties": {"Category": "Racing"}, "LocalizedProperties": [None]}]}
    )
    assert bare["genres"] == ["Racing"] and bare["store_url"] is None and bare["background"] is None
    assert bare["release_date"] is None and bare["screenshots"] == []
    hero = p.parse_xbox_details(
        {"Products": [{"LocalizedProperties": [{"Images": [{"ImagePurpose": "SuperHeroArt", "Uri": "https://i/h"}]}]}]}
    )
    assert hero["background"] == "https://i/h" and hero["genres"] == []


def test_xbox_unlocks():
    data = {
        "achievements": [
            {"id": "1", "progressState": "Achieved", "progression": {"timeUnlocked": "2024-01-01T00:00:00Z"}},
            {"id": "2", "progressState": "Achieved"},
            {"id": "3", "progressState": "NotStarted"},
        ]
    }
    assert p.parse_xbox_unlocks(data, "99") == {"1": p.parse_iso("2024-01-01T00:00:00Z"), "2": 1, "3": 0}


def test_epic_details():
    item = {
        "description": "Soccer with <i>cars</i>",
        "developer": "Psyonix",
        "customAttributes": {
            "publisherName": {"value": "Epic"},
            "com.epicgames.app.productSlug": {"value": "rocket-league"},
            "odd": "not a dict",
        },
        "keyImages": [
            {"type": "Screenshot", "url": "https://e/s1.jpg"},
            {"type": "Screenshot", "url": "javascript:x"},
            {"type": "DieselGameBox", "url": "https://e/wide.jpg"},
            "junk",
        ],
        "releaseInfo": [{"dateAdded": "2020-09-23T14:00:00.000Z"}],
    }
    info = p.parse_epic_details(item)
    assert info["description"] == "Soccer with cars" and info["developers"] == ["Psyonix"]
    assert info["publishers"] == ["Epic"] and info["release_date"] == "2020-09-23"
    assert info["screenshots"] == [{"thumb": "https://e/s1.jpg", "full": "https://e/s1.jpg"}]
    assert info["background"] == "https://e/wide.jpg"
    assert info["store_url"] == "https://store.epicgames.com/p/rocket-league"
    other = p.parse_epic_details(
        {
            "creationDate": "2019-01-01T00:00:00Z",
            "customAttributes": {
                "developerName": {"value": "Studio"},
                "com.epicgames.app.productSlug": {"value": "../evil"},
            },
        }
    )
    assert other["release_date"] == "2019-01-01" and other["developers"] == ["Studio"]
    assert other["store_url"] is None and other["background"] is None
    assert p.parse_epic_details({})["store_url"] is None


# ---- clients ----------------------------------------------------------------------------


async def test_steam_friends_client():
    session = FakeSession(
        routes(
            {
                "GetFriendList": {"friendslist": {"friends": [{"steamid": "1", "relationship": "friend"}]}},
                "GetPlayerSummaries": {"response": {"players": [{"steamid": "1", "personaname": "Pal"}]}},
            }
        )
    )
    client = SteamClient(session, "key", STEAMID)
    assert [f["name"] for f in await client.friends()] == ["Pal"]
    assert session.calls[1][2]["params"]["steamids"] == "1"

    private = SteamClient(FakeSession(routes({"GetFriendList": FakeResponse(401, text="<html>")})), "key", STEAMID)
    with pytest.raises(NeedsAction, match="steam_friends_private"):
        await private.friends()
    empty = SteamClient(FakeSession(routes({"GetFriendList": {}})), "key", STEAMID)
    with pytest.raises(NeedsAction):
        await empty.friends()


async def test_steam_friend_library_and_unlocks():
    owned = {"response": {"game_count": 1, "games": [{"appid": 10, "name": "CS", "playtime_forever": 90}]}}
    client = SteamClient(FakeSession(routes({"GetOwnedGames": owned})), "key", STEAMID)
    assert (await client.owned_by("1"))[0]["minutes"] == 90
    hidden = SteamClient(FakeSession(routes({"GetOwnedGames": {"response": {}}})), "key", STEAMID)
    assert await hidden.owned_by("1") is None

    unlocks = {"playerstats": {"success": True, "achievements": [{"apiname": "A", "achieved": 1, "unlocktime": 5}]}}
    client = SteamClient(FakeSession(routes({"GetPlayerAchievements": unlocks})), "key", STEAMID)
    assert await client.unlocks("1", "10") == {"A": 5}
    private = FakeResponse(403, {"playerstats": {"error": "Profile is not public", "success": False}})
    client = SteamClient(FakeSession(routes({"GetPlayerAchievements": private})), "key", STEAMID)
    assert await client.unlocks("1", "10") is None
    forbidden = FakeResponse(403, {"playerstats": {"success": False}})
    client = SteamClient(FakeSession(routes({"GetPlayerAchievements": forbidden})), "key", STEAMID)
    assert await client.unlocks("1", "10") is None


async def test_steam_store_details_and_news():
    session = FakeSession(routes({"appdetails": STEAM_STORE}))
    client = SteamClient(session, "key", STEAMID)
    assert (await client.details("12210"))["developers"] == ["Rockstar North"]
    assert "key" not in session.calls[0][2]["params"]  # the store needs no key: never send it there
    with pytest.raises(ApiError, match="HTTP 429"):
        await SteamClient(FakeSession(routes({"appdetails": FakeResponse(429)})), "k", STEAMID).details("1")

    def fail(_kwargs):
        return FakeResponse(exc=aiohttp.ClientConnectionError("boom"))

    with pytest.raises(ApiError, match="ClientConnectionError"):
        await SteamClient(FakeSession(routes({"appdetails": fail})), "k", STEAMID).details("1")

    news = {"appnews": {"newsitems": [{"gid": "1", "title": "Update", "date": 5}]}}
    session = FakeSession(routes({"GetNewsForApp": news}))
    assert (await SteamClient(session, "key", STEAMID).news("10"))[0]["title"] == "Update"
    assert session.calls[0][2]["params"]["feeds"] == "steam_community_announcements"


async def test_xbox_friend_calls():
    table = {
        "/friends": {"content": {"people": [{"xuid": "1", "gamertag": "XPal"}]}},
        "/player/titleHistory/1": {"titles": [{"titleId": "5", "name": "Forza"}]},
        "/achievements/x360/1/title/5": {"achievements": [{"id": "1", "unlocked": True}]},
        "/achievements/player/1/5": {"achievements": [{"id": "2", "progressState": "Achieved"}]},
        "/marketplace/title/5": {"content": {"Products": [{"ProductId": "ABC"}]}},
    }
    session = FakeSession(routes(table))
    client = XboxClient(session, "key", base="https://xbl.io/api/v2")
    assert (await client.friends())[0]["name"] == "XPal"
    assert (await client.titles_of("1"))[0]["game_id"] == "5"
    assert await client.unlocks("1", "5", True) == {"1": 1}
    assert await client.unlocks("1", "5", False) == {"2": 1}
    assert (await client.details("5"))["store_url"].endswith("/ABC")


async def test_epic_details_client():
    client = EpicClient(FakeSession(routes({})), {"refresh_token": "r", "refresh_until": 9e12})
    client.access, client.access_until = "token", time.time() + 3600
    client.session = FakeSession(routes({"bulk/items": {"cat": {"title": "RL", "description": "Cars"}}}))
    assert (await client.details("ns", "cat"))["description"] == "Cars"
    client.session = FakeSession(routes({"bulk/items": {}}))
    assert await client.details("ns", "cat") is None
    client.session = FakeSession(routes({"bulk/items": {"cat": "not an item"}}))
    assert await client.catalog_item("ns", "cat") is None


# ---- store ------------------------------------------------------------------------------


def seed(store) -> None:
    store.upsert_game(STEAM, "10", name="Counter-Strike", minutes_total=600, last_played=100)
    store.upsert_game(STEAM, "20", name="Portal", minutes_total=0)
    store.upsert_game(XBOX, "5", name="Forza", cover_urls=["https://x/c.jpg"], ach_total=10, ach_unlocked=4)


def test_friend_store_lifecycle(store, clock):
    seed(store)
    ts = int(time.time())
    pal = friend("1", "Pal", game_id="10", game_name="Counter-Strike", last_seen=5)
    away = friend("2", "Away", online=0, last_seen=50)
    assert store.apply_friends(STEAM, [pal, away], ts) == 2
    store.apply_friends(XBOX, [friend("9", "XPal", online=0, last_seen=None, score=100)], ts)
    rows = {(f["platform"], f["id"]): f for f in store.friends()}
    assert rows[(STEAM, "1")]["last_seen"] == ts  # online now
    assert rows[(STEAM, "2")]["last_seen"] == 50
    assert next(f["name"] for f in store.friends()) == "Pal"  # in a game first

    # an update keeps the last known gamerscore and last-seen time when the new payload lacks them
    store.apply_friends(XBOX, [friend("9", "XPal", online=0, last_seen=None, score=None)], ts + 1)
    xpal = next(f for f in store.friends() if f["id"] == "9")
    assert xpal["score"] == 100 and xpal["last_seen"] is None

    assert store.friend_games_queue(STEAM, 10, 86400) == ["1", "2"]
    store.put_friend_games(
        STEAM,
        "1",
        [
            {"game_id": "10", "name": "Counter-Strike", "minutes": 900, "last_played": 200},
            {"game_id": "30", "name": "Dota 2", "minutes": 5000, "last_played": 300},
            {"game_id": "40", "name": "Never played", "minutes": 0, "last_played": None},
        ],
        ts,
    )
    store.put_friend_games(STEAM, "2", None, ts)
    store.put_friend_games(
        XBOX,
        "9",
        [{"game_id": "5", "name": "Forza", "cover": ["https://x/f.jpg"], "ach_unlocked": 8, "score_unlocked": 80}],
        ts,
    )
    assert store.friend_games_queue(STEAM, 10, 86400) == []
    listing = {(f["platform"], f["id"]): f for f in store.friends()}
    assert listing[(STEAM, "1")]["owned"] == 3 and listing[(STEAM, "1")]["shared"] == 1
    assert listing[(STEAM, "1")]["minutes"] == 5900 and listing[(STEAM, "1")]["latest"] == "Dota 2"
    assert listing[(STEAM, "2")]["private"] is True and listing[(STEAM, "2")]["owned"] == 0
    assert listing[(XBOX, "9")]["minutes"] is None and listing[(XBOX, "9")]["latest"] is None

    detail = store.friend_detail(STEAM, "1")
    assert detail["friend"]["name"] == "Pal"
    assert detail["shared"][0]["me"]["minutes"] == 600 and detail["shared"][0]["them"]["minutes"] == 900
    assert detail["shared"][0]["cover"][0].endswith("library_600x900_2x.jpg")
    assert [g["name"] for g in detail["theirs"]] == ["Dota 2"]
    assert detail["theirs"][0]["cover"][0].endswith("library_600x900_2x.jpg")
    assert detail["totals"]["owned"] == 3 and detail["mine"]["owned"] == 2
    xdetail = store.friend_detail(XBOX, "9")
    assert xdetail["shared"][0]["cover"] == ["https://x/c.jpg"] and xdetail["shared"][0]["me"]["ach_total"] == 10
    assert store.friend_detail(STEAM, "nobody") is None

    players = store.game_friends(STEAM, "10")
    assert [f["name"] for f in players] == ["Pal"] and players[0]["playing"] is True
    store.apply_friends(STEAM, [pal, friend("3", "Watcher", game_id="20", game_name="Portal")], ts)
    assert [f["name"] for f in store.game_friends(STEAM, "20")] == ["Watcher"]  # playing it, library unknown
    assert store.game_detail(STEAM, "10")["friends"][0]["minutes"] == 900
    assert all(f["id"] != "2" for f in store.friends())  # unfriended: gone with their library
    assert store.q("SELECT * FROM friend_games WHERE friend_id='2'") == []

    store.clear_friends()
    assert store.friends() == [] and store.q("SELECT * FROM friend_games") == []


def test_store_cover_fallbacks(store):
    assert store._cover(XBOX, "5", None) == []
    assert store._cover(EPIC, "x", "https://e/c.jpg") == ["https://e/c.jpg"]


def test_cache(store, clock):
    assert store.cached("k", 60) == (False, None)
    store.cache("k", {"a": 1})
    assert store.cached("k", 60) == (True, {"a": 1})
    clock.tick(120)
    assert store.cached("k", 60) == (False, {"a": 1})


# ---- ledger -----------------------------------------------------------------------------


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    return entry


def make(hass, entry, store, **kwargs: Any) -> Ledger:
    return Ledger(hass, entry, store, idle_minutes=10, **kwargs)


async def test_friend_jobs_follow_option(hass, entry, store):
    on = make(hass, entry, store, steam=stub_steam(), xbox=stub_xbox())
    assert {"steam_friends", "steam_friend_games", "xbox_friends", "xbox_friend_games"} <= set(on.jobs)
    off = make(hass, entry, store, steam=stub_steam(), xbox=stub_xbox(), friends=False)
    assert not any("friend" in job for job in off.jobs)


async def test_steam_friend_jobs(hass, entry, store, clock):
    steam = stub_steam()
    ledger = make(hass, entry, store, steam=steam)
    ir.async_create_issue(
        hass, DOMAIN, "steam_friends_private", is_fixable=False, severity=ir.IssueSeverity.WARNING, translation_key="x"
    )
    assert await ledger.steam_friends() == 1
    assert ir.async_get(hass).async_get_issue(DOMAIN, "steam_friends_private") is None
    store.apply_friends(STEAM, [friend("111", "Pal"), friend("222", "Broken"), friend("333", "Hidden")], 1)

    async def owned_by(friend_id):
        if friend_id == "222":
            raise ApiError("Steam GetOwnedGames HTTP 500")
        return None if friend_id == "333" else [{"game_id": "10", "name": "CS", "minutes": 5, "last_played": 1}]

    steam.owned_by = AsyncMock(side_effect=owned_by)
    assert await ledger.steam_friend_games() == 2
    assert store.friend_games_queue(STEAM, 10, 86400) == ["222"]
    steam.owned_by = AsyncMock(side_effect=AuthError("key"))
    with pytest.raises(AuthError):
        await ledger.steam_friend_games()

    steam.friends = AsyncMock(side_effect=NeedsAction("steam_friends_private"))
    await ledger.run_job(ledger.jobs["steam_friends"])
    assert ir.async_get(hass).async_get_issue(DOMAIN, "steam_friends_private") is not None


async def test_xbox_friend_jobs(hass, entry, store, clock):
    xbox = stub_xbox()
    ledger = make(hass, entry, store, xbox=xbox)
    assert await ledger.xbox_friends() == 1
    store.apply_friends(XBOX, [friend("2600", "XPal"), friend("2601", "B")], 1)
    xbox.titles_of = AsyncMock(return_value=[{"game_id": "1234", "name": "Forza", "ach_unlocked": 3}])
    xbox.budget_left.side_effect = [100, 10]
    assert await ledger.xbox_friend_games() == 1  # then the hourly budget runs low
    assert store.q("SELECT name FROM friend_games") == [{"name": "Forza"}]


async def test_epic_sync_remembers_catalog_ids(hass, entry, store):
    ledger = make(hass, entry, store, epic=stub_epic())
    await ledger.epic_sync()
    assert store.meta("epic_catalog_ids") == {"Sugar": ["ns", "cat"]}


async def test_details_and_unlocks_are_cached(hass, entry, store, clock):
    steam, xbox, epic = stub_steam(), stub_xbox(), stub_epic()
    ledger = make(hass, entry, store, steam=steam, xbox=xbox, epic=epic)
    first = await ledger.details(STEAM, "10")
    assert first == {"details": {"description": "Shoot", "screenshots": []}, "news": [steam.news.return_value[0]]}
    await ledger.details(STEAM, "10")
    assert steam.details.await_count == 1 and steam.news.await_count == 1  # served from the cache
    store.run("UPDATE cache SET fetched_at=0")  # expired (the frozen clock does not reach executor threads)
    steam.details.side_effect = ApiError("Steam store HTTP 429")
    steam.news.side_effect = ApiError("down")
    stale = await ledger.details(STEAM, "10")
    assert stale == first  # a failed refresh keeps the last good answer
    assert steam.details.await_count == 2

    assert await ledger.details(XBOX, "1234") == {"details": None, "news": None}
    assert await ledger.details(EPIC, "Sugar") == {"details": None, "news": None}  # catalog ids not known yet
    store.set_meta("epic_catalog_ids", {"Sugar": ["ns", "cat"]})
    assert (await ledger.details(EPIC, "Sugar"))["details"]["description"] == "Cars"
    epic.details.assert_awaited_with("ns", "cat")
    assert await make(hass, entry, store).details(STEAM, "10") == {"details": None, "news": None}

    assert await ledger.unlocks(STEAM, "10", "111") == {"WIN": 1796800000}
    store.upsert_game(XBOX, "360", name="Old", devices=["Xbox360"])
    store.upsert_game(XBOX, "1", name="New", devices=["XboxSeries", "Xbox360"])
    await ledger.unlocks(XBOX, "360", "2600")
    xbox.unlocks.assert_awaited_with("2600", "360", True)
    await ledger.unlocks(XBOX, "1", "2600")
    xbox.unlocks.assert_awaited_with("2600", "1", False)
    await ledger.unlocks(XBOX, "unknown", "2600")
    xbox.unlocks.assert_awaited_with("2600", "unknown", False)
    assert await ledger.unlocks(EPIC, "Sugar", "1") is None


# ---- integration and websocket ------------------------------------------------------------


async def test_friend_websocket_commands(hass, deps, clients, hass_ws_client):
    await setup(hass)
    client = await hass_ws_client(hass)

    async def call(msg_type: str, **kwargs):
        await client.send_json_auto_id({"type": f"game_ledger/{msg_type}", **kwargs})
        return await client.receive_json()

    friends = (await call("friends"))["result"]
    assert {(f["platform"], f["name"]) for f in friends} == {(STEAM, "Pal"), (XBOX, "XPal")}
    detail = (await call("friend", platform=STEAM, friend_id="111"))["result"]
    assert detail["shared"][0]["them"]["minutes"] == 900
    assert (await call("friend", platform=STEAM, friend_id="999"))["error"]["code"] == "not_found"
    assert (await call("friend", platform=STEAM, friend_id="../x"))["error"]["code"] == "invalid_format"

    info = (await call("details", platform=STEAM, game_id="10"))["result"]
    assert info["details"]["description"] == "Shoot" and info["news"][0]["patch"] is True
    assert (await call("details", platform=STEAM, game_id="99"))["error"]["code"] == "not_found"
    assert (await call("details", platform=STEAM, game_id="x" * 200))["error"]["code"] == "invalid_format"
    clients.steam.details.assert_awaited_once_with("10")  # unknown ids never reach the network

    unlocks = (await call("unlocks", platform=STEAM, game_id="10", friend_id="111"))["result"]
    assert unlocks == {"unlocks": {"WIN": 1796800000}}
    assert (await call("unlocks", platform=STEAM, game_id="10", friend_id="999"))["error"]["code"] == "not_found"
    assert (await call("unlocks", platform=STEAM, game_id="99", friend_id="111"))["error"]["code"] == "not_found"
    game = (await call("game", platform=STEAM, game_id="10"))["result"]
    assert game["friends"][0]["name"] == "Pal" and game["friends"][0]["playing"] is True


async def test_turning_friends_off_forgets_them(hass, deps, clients):
    entry = await setup(hass)
    store = entry.runtime_data.store
    assert store.friends()
    hass.config_entries.async_update_entry(
        entry, options={CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10, CONF_TRACK_FRIENDS: False}
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    store = entry.runtime_data.store
    assert store.friends() == [] and "steam_friends" not in entry.runtime_data.ledger.jobs
