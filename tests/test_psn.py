"""PlayStation: parsers, the network client, the ledger's jobs, setup and the panel's lookups."""

from __future__ import annotations

import base64
import time
from typing import Any
from unittest.mock import AsyncMock, patch

import aiohttp
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.game_ledger.api import ApiError, AuthError, NeedsAction, PsnClient
from custom_components.game_ledger.const import (
    CONF_IDLE_MINUTES,
    CONF_PSN_NPSSO,
    CONF_PSN_TOKEN,
    CONF_SHOW_PANEL,
    CONF_SOURCES,
    DOMAIN,
    PSN,
)
from custom_components.game_ledger.ledger import Ledger
from custom_components.game_ledger.parsers import (
    parse_psn_details,
    parse_psn_friends,
    parse_psn_presence,
    parse_psn_profile,
    parse_psn_title_map,
    parse_psn_titles,
    parse_psn_trophies,
    parse_psn_trophy_level,
    parse_psn_unlocks,
    psn_minutes,
    psn_title_id,
)
from custom_components.game_ledger.store import Store

from .conftest import PSN_TITLE, FakeResponse, FakeSession, setup, stub_psn

NPSSO = "a" * 64
IMG = "https://image.api.playstation.com"
PSN_TOKEN = {"refresh_token": "r", "refresh_until": 9999999999, "account_id": "1234"}
PSN_DATA = {CONF_SOURCES: [PSN], CONF_PSN_TOKEN: PSN_TOKEN}


# ---- parsers ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "minutes"),
    [("PT228H56M33S", 13736), ("P1DT1H", 1500), ("PT30.5S", 0), ("PT2M", 2), ("P2D", 2880), ("1 hour", 0), (None, 0)],
)
def test_psn_minutes(value, minutes):
    assert psn_minutes(value) == minutes


def test_psn_title_id():
    assert psn_title_id("PPSA01234_00") == "PPSA01234"
    assert psn_title_id("CUSA00001") == "CUSA00001"
    for bad in ("ppsa01234", "PPSA1234", "PPSA01234/../x", 42, None, "PPSA01234_00?key"):
        assert psn_title_id(bad) is None


def test_parse_psn_titles():
    data = {
        "titles": [
            {
                "titleId": "PPSA00001_00",
                "localizedName": "Astro Trail",
                "name": "ASTRO TRAIL",
                "imageUrl": f"{IMG}/icon.png",
                "category": "ps5_native_game",
                "playDuration": "PT10H",
                "lastPlayedDateTime": "2026-12-01T20:00:00.000Z",
                "firstPlayedDateTime": "2026-01-01T20:00:00Z",
                "concept": {
                    "media": {
                        "images": [
                            {"type": "MASTER", "url": f"{IMG}/master.png"},
                            {"type": "MASTER", "url": f"{IMG}/second.png"},  # the first of a type wins
                            {"type": "GAMEHUB_COVER_ART", "url": f"{IMG}/hub.png"},
                            {"type": "FOUR_BY_THREE_BANNER", "url": "javascript:alert(1)"},
                            "not an image",
                            {"type": "LOGO"},
                        ]
                    }
                },
            },
            {
                "titleId": "CUSA00002_00",
                "name": "Old Game",
                "category": "ps4_game",
                "media": {"images": [{"type": "MASTER", "url": f"{IMG}/old.png"}]},
            },
            {"titleId": "PPSA00003", "category": "something_new"},
            {"titleId": "../etc/passwd", "name": "Bad"},
        ]
    }
    first, second, third = parse_psn_titles(data)
    assert first == {
        "game_id": "PPSA00001",
        "name": "Astro Trail",
        "cover": [f"{IMG}/master.png", f"{IMG}/hub.png", f"{IMG}/icon.png"],
        "hero": [f"{IMG}/hub.png", f"{IMG}/icon.png"],
        "minutes": 600,
        "last_played": 1796155200,
        "first_played": 1767297600,
        "devices": ["PS5"],
    }
    assert second["name"] == "Old Game" and second["devices"] == ["PS4"] and second["cover"] == [f"{IMG}/old.png"]
    assert second["minutes"] == 0 and second["last_played"] is None
    assert third["name"] == "Title PPSA00003" and third["devices"] == ["PlayStation"]
    assert third["cover"] == [] and third["hero"] == []
    assert parse_psn_titles(None) == [] and parse_psn_titles({"titles": None}) == []


def test_parse_psn_profile_presence_and_level():
    profile = {
        "profile": {
            "onlineId": "StarPilot",
            "avatarUrls": [{"size": "s", "avatarUrl": f"{IMG}/s.png"}, {"size": "l", "avatarUrl": f"{IMG}/l.png"}],
        }
    }
    assert parse_psn_profile(profile) == {"name": "StarPilot", "avatar": f"{IMG}/l.png"}
    flat = {
        "onlineId": "X",
        "avatars": [{"size": "xl", "url": f"{IMG}/xl.png"}, {"size": "m", "url": f"{IMG}/m.png"}, 3],
    }
    assert parse_psn_profile(flat)["avatar"] == f"{IMG}/xl.png"
    assert parse_psn_profile({"onlineId": "Y", "avatars": [{"size": "odd", "url": "javascript:x"}]})["avatar"] is None
    assert parse_psn_profile(None) == {"name": None, "avatar": None}

    playing = {
        "basicPresence": {
            "primaryPlatformInfo": {"onlineStatus": "online"},
            "gameTitleInfoList": [{"npTitleId": "PPSA00001_00", "titleName": "Astro Trail", "format": "PS5"}],
        }
    }
    assert parse_psn_presence(playing) == ("PPSA00001", "Astro Trail", True, "PS5")
    on_ps4 = {
        "primaryPlatformInfo": {"onlineStatus": "online", "platform": "ps4"},
        "gameTitleInfoList": [{"npTitleId": "CUSA00001_00", "titleName": "Old Trail"}],
    }
    assert parse_psn_presence(on_ps4) == ("CUSA00001", "Old Trail", True, "PS4")
    online = {"primaryPlatformInfo": {"onlineStatus": "online"}, "gameTitleInfoList": []}
    assert parse_psn_presence(online) == (None, None, True, None)
    stale = {"primaryPlatformInfo": {"onlineStatus": "offline"}, "gameTitleInfoList": [{"npTitleId": "PPSA00001_00"}]}
    assert parse_psn_presence(stale) == (None, None, False, None)
    odd = {"primaryPlatformInfo": {"onlineStatus": "online"}, "gameTitleInfoList": [{"npTitleId": "bad"}]}
    assert parse_psn_presence(odd) == (None, None, True, None)
    assert parse_psn_presence(None) == (None, None, False, None)

    assert parse_psn_trophy_level({"trophyLevel": 312}) == 312
    assert parse_psn_trophy_level({"trophyLevel": "45"}) == 45
    for bad in ({"trophyLevel": "high"}, {"trophyLevel": None}, None, {"trophyLevel": -3}):
        assert parse_psn_trophy_level(bad) is None


def test_parse_psn_title_map():
    data = {
        "titles": [
            {
                "npTitleId": "PPSA00001_00",
                "trophyTitles": [{"npCommunicationId": "NPWR00001_00", "npServiceName": "trophy2"}],
            },
            {
                "npTitleId": "CUSA00002_00",
                "trophyTitles": [{"npCommunicationId": "NPWR00002_00", "npServiceName": "trophy"}],
            },
            {"npTitleId": "CUSA00003_00", "trophyTitles": []},
            {"npTitleId": "CUSA00004_00", "trophyTitles": [{"npCommunicationId": "../../x"}]},
            {"npTitleId": "nope", "trophyTitles": [{"npCommunicationId": "NPWR00005_00"}]},
        ]
    }
    assert parse_psn_title_map(data) == {
        "PPSA00001": ("NPWR00001_00", "trophy2"),
        "CUSA00002": ("NPWR00002_00", "trophy"),
    }
    assert parse_psn_title_map(None) == {}


def test_parse_psn_trophies():
    definitions = {
        "trophies": [
            {
                "trophyId": 0,
                "trophyType": "platinum",
                "trophyName": "<b>All</b>",
                "trophyDetail": "Everything",
                "trophyIconUrl": f"{IMG}/p.png",
                "trophyEarnedRate": "1.2",
            },
            {"trophyId": 1, "trophyType": "bronze", "trophyName": "", "trophyDetail": None},
            {"trophyId": 2, "trophyType": "mystery", "trophyName": "Odd", "trophyIconUrl": "data:image/png,x"},
            {"trophyName": "no id"},
        ]
    }
    earned = {
        "trophies": [
            {"trophyId": 0, "earned": True, "earnedDateTime": "2026-12-01T20:00:00Z", "trophyEarnedRate": 0.9},
            {"trophyId": 1, "earned": False, "earnedDateTime": "2026-12-01T20:00:00Z", "trophyEarnedRate": "n/a"},
            {"trophyId": 2, "earned": True},
        ]
    }
    plat, bronze, odd = parse_psn_trophies(definitions, earned)
    assert plat == {
        "id": "0",
        "name": "All",
        "description": "Everything",
        "icon": f"{IMG}/p.png",
        "unlocked": True,
        "unlocked_at": 1796155200,
        "rarity": 0.9,
        "score": 300,
        "tier": "platinum",
    }
    assert bronze["name"] == "Trophy 1" and bronze["unlocked"] is False and bronze["unlocked_at"] is None
    assert bronze["rarity"] is None and bronze["score"] == 15 and bronze["description"] == ""
    assert odd["tier"] is None and odd["score"] is None and odd["icon"] is None and odd["unlocked_at"] is None
    assert odd["rarity"] is None
    assert parse_psn_trophies(None, None) == []
    assert parse_psn_trophies(definitions, None)[0]["unlocked"] is False


def test_parse_psn_unlocks():
    data = {
        "trophies": [
            {"trophyId": 0, "earned": True, "earnedDateTime": "2026-12-01T20:00:00Z"},
            {"trophyId": 1, "earned": True},
            {"trophyId": 2, "earned": False},
            {"earned": True},
        ]
    }
    assert parse_psn_unlocks(data) == {"0": 1796155200, "1": 1, "2": 0}
    assert parse_psn_unlocks({"error": {"code": 2240526}}) is None
    assert parse_psn_unlocks(None) is None


def test_parse_psn_friends_keeps_online_ids_only():
    ids = ["111", "222", "333", "bad", "444"]
    profiles = {
        "profiles": [
            {
                "onlineId": "Comet",
                "avatars": [{"size": "l", "url": f"{IMG}/c.png"}],
                "personalDetail": {"firstName": "Real"},
            },
            {"onlineId": "Drift"},
            {},
            {"onlineId": "Bad"},
            "broken",
        ]
    }
    presences = {
        "basicPresences": [
            {
                "accountId": "111",
                "primaryPlatformInfo": {"onlineStatus": "online", "lastOnlineDate": "2026-12-01T20:00:00Z"},
                "gameTitleInfoList": [{"npTitleId": "PPSA00001_00", "titleName": "Astro Trail"}],
            },
            {"accountId": "222", "primaryPlatformInfo": {"onlineStatus": "online"}},
        ]
    }
    comet, drift, unnamed = parse_psn_friends(ids, profiles, presences)
    assert comet["friend_id"] == "111" and comet["name"] == "Comet" and comet["avatar_url"] == f"{IMG}/c.png"
    assert comet["status"] == "Playing Astro Trail" and comet["game_id"] == "PPSA00001" and comet["online"] == 1
    assert comet["last_seen"] == 1796155200
    assert "Real" not in str(comet)
    assert drift["status"] == "Online" and drift["game_id"] is None
    assert unnamed["name"] == "PlayStation friend" and unnamed["status"] == "Offline" and unnamed["online"] == 0
    assert parse_psn_friends([], None, None) == []


def test_parse_psn_details():
    concept = {
        "id": 10001234,
        "name": "Astro Trail",
        "publisherName": "Orbit Works",
        "genres": ["ACTION", "ROLE_PLAYING_GAMES", 5],
        "releaseDate": {"value": "2026-03-04T00:00:00Z"},
        "descriptions": [{"type": "LONG", "value": "<p>Long story</p>"}, {"type": "SHORT", "value": "Fly far."}],
        "media": {
            "images": [
                {"type": "SCREENSHOT", "url": f"{IMG}/s1.png"},
                {"type": "SCREENSHOT", "url": "javascript:alert(1)"},
                {"type": "BACKGROUND_LAYER_ART", "url": f"{IMG}/bg.png"},
            ]
        },
    }
    details = parse_psn_details([concept])
    assert details == {
        "description": "Fly far.",
        "release_date": "2026-03-04",
        "coming_soon": False,
        "developers": [],
        "publishers": ["Orbit Works"],
        "genres": ["Action", "Role Playing Games"],
        "screenshots": [{"thumb": f"{IMG}/s1.png", "full": f"{IMG}/s1.png"}],
        "website": None,
        "store_url": "https://store.playstation.com/concept/10001234",
        "score": None,
        "score_url": None,
        "background": f"{IMG}/bg.png",
    }
    sparse = parse_psn_details({"id": "../x", "name": "Bare", "releaseDate": {"date": "2025-01-02T00:00:00Z"}})
    assert sparse["store_url"] is None and sparse["description"] == "" and sparse["release_date"] == "2025-01-02"
    assert sparse["background"] is None and sparse["publishers"] == [] and sparse["genres"] == []
    long_only = parse_psn_details({"name": "L", "descriptions": [{"type": "LONG", "value": "Only long"}]})
    assert long_only["description"] == "Only long"
    for bad in (None, [], [{"name": ""}], "text", {"id": 1}):
        assert parse_psn_details(bad) is None


# ---- client ---------------------------------------------------------------------------------


def routes(table: dict[str, Any]):
    def handler(method: str, url: str, kwargs: dict[str, Any]) -> FakeResponse:
        for key, answer in table.items():
            if key in url:
                answer = answer(kwargs) if callable(answer) else answer
                return answer if isinstance(answer, FakeResponse) else FakeResponse(200, answer)
        return FakeResponse(404, {})

    return handler


def grant(**extra: Any) -> dict[str, Any]:
    return {
        "access_token": "access",
        "expires_in": 3600,
        "refresh_token": "refresh-2",
        "refresh_token_expires_in": 5_000_000,
        **extra,
    }


REDIRECT = FakeResponse(
    302, None, headers={"Location": "com.scee.psxandroid.scecompcall://redirect/?code=v3.AbC123&cid=x"}
)


def signed_in(table: dict[str, Any], budget: int = 240) -> tuple[PsnClient, FakeSession]:
    session = FakeSession(routes({"oauth/token": grant(), **table}))
    token = {"refresh_token": "r", "refresh_until": int(time.time()) + 999, "account_id": "1234"}
    return PsnClient(session, token, budget=budget), session


async def test_psn_sign_in_saves_a_token_and_never_sends_the_npsso_elsewhere():
    saved = AsyncMock()
    session = FakeSession(
        routes({"oauth/authorize": REDIRECT, "oauth/token": grant(), "accounts/me": {"accountId": "1234567890"}})
    )
    client = PsnClient(session, None, saved)
    token = await client.sign_in(f' {{"npsso":"{NPSSO}"}} ')
    assert token["refresh_token"] == "refresh-2" and token["account_id"] == "1234567890"
    assert client.account_id == "1234567890"
    saved.assert_awaited_once_with(token)
    authorize, exchange, account = session.calls
    assert authorize[2]["headers"] == {"Cookie": f"npsso={NPSSO}"} and authorize[2]["allow_redirects"] is False
    assert authorize[1].startswith("https://ca.account.sony.com/")
    assert exchange[2]["data"]["code"] == "v3.AbC123" and exchange[2]["data"]["grant_type"] == "authorization_code"
    basic = exchange[2]["headers"]["Authorization"].split()[1]
    assert base64.b64decode(basic).decode() == ":".join(PsnClient.CLIENT)
    assert account[2]["headers"] == {"Authorization": "Bearer access"}
    assert all(NPSSO not in str(call[2].get("params")) for call in session.calls)
    assert NPSSO not in str(token)


@pytest.mark.parametrize("value", ["", "short", "a" * 63 + "!", '{"npsso": 5}', "{not json", "b" * 65])
async def test_psn_sign_in_rejects_values_that_are_not_npsso(value):
    session = FakeSession(routes({}))
    with pytest.raises(AuthError):
        await PsnClient(session, None).sign_in(value)
    assert session.calls == []


async def test_psn_sign_in_failures():
    cases = [
        (
            {"oauth/authorize": FakeResponse(302, None, headers={"Location": "x://redirect/?error=login_required"})},
            AuthError,
        ),
        ({"oauth/authorize": FakeResponse(200, None)}, AuthError),
        ({"oauth/authorize": FakeResponse(503, None)}, ApiError),
        ({"oauth/authorize": FakeResponse(exc=aiohttp.ClientConnectionError(f"npsso={NPSSO}"))}, ApiError),
        ({"oauth/authorize": REDIRECT, "oauth/token": FakeResponse(400, {"error": "invalid_grant"})}, AuthError),
        ({"oauth/authorize": REDIRECT, "oauth/token": FakeResponse(200, {"access_token": "a"})}, AuthError),
        ({"oauth/authorize": REDIRECT, "oauth/token": FakeResponse(200, ["list"])}, AuthError),
        ({"oauth/authorize": REDIRECT, "oauth/token": FakeResponse(502, None)}, ApiError),
        ({"oauth/authorize": REDIRECT, "oauth/token": FakeResponse(exc=TimeoutError())}, ApiError),
        ({"oauth/authorize": REDIRECT, "oauth/token": grant(), "accounts/me": {"accountId": "x/../y"}}, ApiError),
        ({"oauth/authorize": REDIRECT, "oauth/token": grant(), "accounts/me": {}}, ApiError),
    ]
    for table, kind in cases:
        with pytest.raises(kind) as err:
            await PsnClient(FakeSession(routes(table)), None).sign_in(NPSSO)
        assert NPSSO not in str(err.value)


async def test_psn_refresh_rotates_and_saves(clock):
    saved = AsyncMock()
    session = FakeSession(routes({"oauth/token": grant(), "trophySummary": {"trophyLevel": 7}, "/profiles": {}}))
    client = PsnClient(
        session, {"refresh_token": "r", "refresh_until": int(time.time()) + 999, "account_id": "1"}, saved
    )
    assert (await client.profile())["level"] == 7
    refresh = session.calls[0][2]["data"]
    assert refresh["grant_type"] == "refresh_token" and refresh["refresh_token"] == "r"
    saved.assert_awaited_once()
    assert saved.await_args[0][0]["refresh_token"] == "refresh-2" and saved.await_args[0][0]["account_id"] == "1"
    await client.profile()
    assert [c[1] for c in session.calls].count("https://ca.account.sony.com/api/authz/v3/oauth/token") == 1
    clock.tick(3600)
    await client.profile()
    assert saved.await_count == 2

    for token in ({}, {"refresh_token": "r", "refresh_until": int(time.time()) - 1}):
        with pytest.raises(AuthError, match="expired"):
            await PsnClient(FakeSession(routes({})), token).profile()


async def test_psn_get_statuses():
    answers = iter([FakeResponse(401, None), FakeResponse(200, {"trophyLevel": 3})])
    client, session = signed_in({"trophySummary": lambda _kw: next(answers), "/profiles": {}})
    assert (await client.profile())["level"] == 3
    assert sum("oauth/token" in c[1] for c in session.calls) == 2  # signed in again once

    for status, kind in ((401, AuthError), (429, ApiError), (500, ApiError), (403, ApiError)):
        client, _ = signed_in({"/profiles": FakeResponse(status, None)})
        with pytest.raises(kind):
            await client.profile()
    client, _ = signed_in({"/profiles": FakeResponse(exc=aiohttp.ClientConnectionError())})
    with pytest.raises(ApiError, match="ClientConnectionError"):
        await client.profile()


async def test_psn_budget_stops_before_sonys_limit(clock):
    client, session = signed_in({"basicPresences": {}}, budget=2)
    assert client.budget_left() == 2
    await client.presence()
    await client.presence()
    with pytest.raises(ApiError, match="budget"):
        await client.presence()
    assert sum("basicPresences" in c[1] for c in session.calls) == 2
    clock.tick(PsnClient.WINDOW + 1)
    assert client.budget_left() == 2


async def test_psn_titles_pages_and_privacy():
    pages = iter(
        [
            {"titles": [{"titleId": "PPSA00001_00", "name": "A"}], "nextOffset": 200},
            {"titles": [{"titleId": "PPSA00002_00", "name": "B"}], "nextOffset": None},
        ]
    )
    client, session = signed_in({"/gamelist/v2/users/me/titles": lambda _kw: next(pages)})
    assert [t["game_id"] for t in await client.titles()] == ["PPSA00001", "PPSA00002"]
    offsets = [c[2]["params"]["offset"] for c in session.calls if "gamelist" in c[1]]
    assert offsets == ["0", "200"]

    endless, _ = signed_in({"/gamelist/": {"titles": [], "nextOffset": 1}})
    assert await endless.titles() == []
    hidden, _ = signed_in({"/gamelist/v2/users/555/titles": FakeResponse(403, None)})
    assert await hidden.titles("555") is None


async def test_psn_presence_trophies_friends_unlocks_details():
    playing = {
        "basicPresence": {
            "primaryPlatformInfo": {"onlineStatus": "online"},
            "gameTitleInfoList": [{"npTitleId": "PPSA00001_00", "titleName": "Astro Trail"}],
        }
    }
    title_map = {
        "titles": [
            {
                "npTitleId": "PPSA00001_00",
                "trophyTitles": [{"npCommunicationId": "NPWR00001_00", "npServiceName": "trophy2"}],
            }
        ]
    }
    trophies = {"trophies": [{"trophyId": 0, "trophyType": "gold", "trophyName": "Gold"}]}
    earned = {"trophies": [{"trophyId": 0, "earned": True, "earnedDateTime": "2026-12-01T20:00:00Z"}]}
    friends = {"friends": [str(n) for n in range(150)] + ["not-an-id"]}
    client, session = signed_in(
        {
            "/users/1234/basicPresences": playing,
            "titles/trophyTitles": title_map,
            "/users/me/npCommunicationIds/NPWR00001_00/": earned,
            "/users/555/npCommunicationIds/NPWR00001_00/": earned,
            "/users/556/npCommunicationIds/": FakeResponse(403, None),
            "/trophy/v1/npCommunicationIds/NPWR00001_00/": trophies,
            "users/me/friends": friends,
            "users/profiles": lambda kw: {
                "profiles": [{"onlineId": f"P{i}"} for i in kw["params"]["accountIds"].split(",")]
            },
            "users/basicPresences": {"basicPresences": []},
            "/catalog/v2/titles/PPSA00001_00/concepts": [{"id": 9, "name": "Astro Trail"}],
            "/catalog/v2/titles/PPSA00009_00/concepts": FakeResponse(404, None),
        }
    )
    assert await client.presence() == ("PPSA00001", "Astro Trail", True, None)
    ids = [f"PPSA0000{i}" for i in range(1, 8)]
    assert await client.trophy_sets(ids) == {"PPSA00001": ("NPWR00001_00", "trophy2")}
    batches = [c[2]["params"]["npTitleIds"] for c in session.calls if "titles/trophyTitles" in c[1]]
    assert batches == [",".join(f"{t}_00" for t in ids[:5]), ",".join(f"{t}_00" for t in ids[5:])]
    (gold,) = await client.trophies("NPWR00001_00", "trophy2")
    assert gold["unlocked"] and gold["score"] == 90 and gold["tier"] == "gold"
    found = await client.friends()
    assert len(found) == 150 and found[0]["name"] == "P0"
    profile_calls = [c for c in session.calls if "users/profiles" in c[1]]
    assert len(profile_calls) == 2 and len(profile_calls[0][2]["params"]["accountIds"].split(",")) == 100
    assert await client.unlocks("555", "NPWR00001_00", "trophy2") == {"0": 1796155200}
    assert await client.unlocks("556", "NPWR00001_00", "trophy2") is None
    assert (await client.details("PPSA00001"))["store_url"] == "https://store.playstation.com/concept/9"
    assert await client.details("PPSA00009") is None


# ---- ledger jobs ----------------------------------------------------------------------------


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    return entry


def make(hass, entry, store, psn=None, friends=True) -> Ledger:
    return Ledger(hass, entry, store, psn=psn or stub_psn(), idle_minutes=10, friends=friends)


async def test_psn_jobs_follow_the_friends_option(hass, entry, store):
    jobs = set(make(hass, entry, store).jobs)
    assert {"psn_profile", "psn_titles", "psn_presence", "psn_trophies", "psn_friends", "psn_friend_games"} <= jobs
    assert "psn_friends" not in make(hass, entry, store, friends=False).jobs


async def test_psn_sync_fills_the_ledger(hass, entry, store: Store):
    psn = stub_psn()
    ledger = make(hass, entry, store, psn)
    assert await ledger.psn_profile() == "StarPilot"
    assert store.one("SELECT name, score FROM profile WHERE platform='psn'") == {"name": "StarPilot", "score": 12}
    assert await ledger.psn_titles() == 1
    game = store.one("SELECT * FROM games WHERE platform='psn'")
    assert game["name"] == "Astro Trail" and game["minutes_total"] == 600 and game["devices"] == '["PS5"]'
    assert game["last_played"] == 1_700_000_000
    assert await ledger.psn_presence() == "Astro Trail"
    assert store.one("SELECT game_id FROM sessions WHERE platform='psn' AND open=1")["game_id"] == "PPSA00001"

    assert await ledger.psn_trophies() == 1
    rows = store.q("SELECT ach_id, tier, score, unlocked FROM achievements WHERE platform='psn' ORDER BY ach_id")
    assert rows == [
        {"ach_id": "0", "tier": "bronze", "score": 15, "unlocked": 1},
        {"ach_id": "1", "tier": "platinum", "score": 300, "unlocked": 0},
    ]
    assert store.meta("psn_trophy_sets") == {"PPSA00001": ["NPWR00001_00", "trophy2"]}
    assert await ledger.psn_trophies() == 0  # nothing played since
    psn.trophy_sets.assert_awaited_once()

    detail = store.game_detail(PSN, "PPSA00001")
    assert detail["achievements"][0]["tier"] == "bronze"
    assert detail["session_stats"] == {"count": 0, "seconds": 0, "longest": None}  # never tracked
    assert store.recent(5)[0]["tier"] == "bronze"

    assert await ledger.psn_friends() == 1
    assert await ledger.psn_friend_games() == 1
    psn.titles.assert_awaited_with("5555")
    assert store.one("SELECT minutes FROM friend_games WHERE platform='psn'")["minutes"] == 600


async def test_psn_trophies_without_sets_or_budget(hass, entry, store: Store):
    psn = stub_psn()
    psn.titles.return_value = [{**PSN_TITLE, "game_id": f"CUSA0000{i}", "last_played": i} for i in range(1, 4)]
    psn.trophy_sets.return_value = {"CUSA00001": ("NPWR00001_00", "trophy")}
    psn.trophies.return_value = []
    ledger = make(hass, entry, store, psn)
    await ledger.psn_titles()
    assert await ledger.psn_trophies() == 3
    psn.trophies.assert_awaited_once_with("NPWR00001_00", "trophy")  # the other two have no trophies
    assert store.meta("psn_trophy_sets")["CUSA00002"] == []
    assert store.one("SELECT COUNT(*) n FROM achievements")["n"] == 0

    psn.budget_left.return_value = 10
    store.run("UPDATE games SET ach_sig=NULL")
    assert await ledger.psn_trophies() == 0
    await ledger.psn_friends()
    psn.budget_left.return_value = 50
    assert await ledger.psn_friend_games() == 0  # friend lists wait for a quieter quarter hour
    psn.titles.reset_mock()
    psn.titles.return_value = [{**PSN_TITLE, "game_id": "CUSA00009", "last_played": None}]
    await ledger.psn_titles()
    assert store.one("SELECT last_played FROM games WHERE game_id='CUSA00009'")["last_played"] is None


async def test_psn_private_history_raises_a_repair_and_clears_it(hass, entry, store):
    from homeassistant.helpers import issue_registry as ir

    psn = stub_psn()
    psn.titles.return_value = None
    ledger = make(hass, entry, store, psn)
    with pytest.raises(NeedsAction):
        await ledger.psn_titles()
    await ledger.run_job(ledger.jobs["psn_titles"])
    issue = ir.async_get(hass).async_get_issue(DOMAIN, "psn_private")
    assert issue and issue.learn_more_url.startswith("https://www.playstation.com/")
    psn.titles.return_value = []
    await ledger.run_job(ledger.jobs["psn_titles"])
    assert ir.async_get(hass).async_get_issue(DOMAIN, "psn_private") is None


async def test_psn_details_and_friend_unlocks(hass, entry, store: Store):
    psn = stub_psn()
    ledger = make(hass, entry, store, psn)
    assert (await ledger.details(PSN, "PPSA00001"))["details"]["description"] == "Fly"
    assert await ledger.unlocks(PSN, "PPSA00001", "5555") is None  # no trophy set known yet
    psn.unlocks.assert_not_awaited()
    store.set_meta("psn_trophy_sets", {"PPSA00001": ["NPWR00001_00", "trophy2"]})
    assert await ledger.unlocks(PSN, "PPSA00001", "5555") == {"0": 1_700_000_100, "1": 0}
    psn.unlocks.assert_awaited_once_with("5555", "NPWR00001_00", "trophy2")
    await ledger.unlocks(PSN, "PPSA00001", "5555")
    psn.unlocks.assert_awaited_once()  # cached for an hour


def test_older_databases_gain_the_tier_column(tmp_path):
    import sqlite3
    from zoneinfo import ZoneInfo

    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.executescript(
        "CREATE TABLE achievements(platform TEXT, game_id TEXT, ach_id TEXT, name TEXT, description TEXT, "
        "icon_url TEXT, unlocked INTEGER, unlocked_at INTEGER, rarity REAL, score INTEGER, "
        "PRIMARY KEY(platform, game_id, ach_id)); PRAGMA user_version=1;"
    )
    db.close()
    store = Store(path, ZoneInfo("UTC"))
    assert "tier" in {r["name"] for r in store.q("PRAGMA table_info(achievements)")}
    assert store.one("PRAGMA user_version")["user_version"] == 6
    store.close()
    Store(path, ZoneInfo("UTC")).close()  # already current: nothing to do


# ---- setup, entities and the panel ------------------------------------------------------------


async def test_psn_setup_creates_entities_and_saves_rotated_tokens(hass, deps, clients, hass_ws_client):
    entry = await setup(hass, data=PSN_DATA)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.playstation_trophy_level").state == "12"
    assert hass.states.get("sensor.playstation_now_playing").state == "Astro Trail"
    assert hass.states.get("binary_sensor.playstation_playing").state == "on"
    assert hass.states.get("sensor.playstation_achievements").state == "1"
    await clients.on_psn_token({**PSN_TOKEN, "refresh_token": "rotated"})
    assert entry.data[CONF_PSN_TOKEN]["refresh_token"] == "rotated"

    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "game_ledger/details", "platform": PSN, "game_id": "PPSA00001"})
    assert (await client.receive_json())["result"]["details"]["description"] == "Fly"
    await client.send_json_auto_id({"type": "game_ledger/summary"})
    summary = (await client.receive_json())["result"]
    assert summary["configured"][PSN] is True and summary["profiles"][PSN]["name"] == "StarPilot"


async def test_psn_diagnostics_hide_the_sign_in(hass, deps, clients):
    from custom_components.game_ledger.diagnostics import async_get_config_entry_diagnostics

    # Short IDs can also occur inside legitimate job timestamps (e.g. 1797101234).
    account = clients.psn.account_id = "1234567890123456789"
    refresh = "fictional-psn-refresh"
    token = {**PSN_TOKEN, "account_id": account, "refresh_token": refresh}
    entry = await setup(hass, data={**PSN_DATA, CONF_PSN_TOKEN: token})
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["entry"][CONF_PSN_TOKEN] == "**REDACTED**"
    text = str(diagnostics)
    assert account not in text and "StarPilot" not in text and refresh not in text


# ---- config flow ----------------------------------------------------------------------------


async def start(hass) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    return await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [PSN]})


async def test_psn_setup_flow(hass, deps):
    result = await start(hass)
    assert result["step_id"] == PSN
    assert "ssocookie" in result["description_placeholders"]["psn_npsso_url"]
    with patch("custom_components.game_ledger.config_flow.PsnClient.sign_in", AsyncMock(side_effect=AuthError("no"))):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PSN_NPSSO: "bad"})
    assert result["errors"] == {"base": "psn_npsso"}
    with patch("custom_components.game_ledger.config_flow.PsnClient.sign_in", AsyncMock(side_effect=ApiError("down"))):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PSN_NPSSO: NPSSO})
    assert result["errors"] == {"base": "cannot_connect"}
    with (
        patch("custom_components.game_ledger.config_flow.PsnClient.sign_in", AsyncMock(return_value=PSN_TOKEN)),
        patch("custom_components.game_ledger.async_setup_entry", AsyncMock(return_value=True)),
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PSN_NPSSO: NPSSO})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_SOURCES: [PSN], CONF_PSN_TOKEN: PSN_TOKEN}
    assert NPSSO not in str(result["data"])


async def test_psn_reconfigure_keeps_the_live_token_unless_replaced(hass, deps):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=DOMAIN,
        data=PSN_DATA,
        options={CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10},
    )
    entry.add_to_hass(hass)
    with patch("custom_components.game_ledger.async_setup_entry", AsyncMock(return_value=True)):
        result = await entry.start_reconfigure_flow(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [PSN]})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {PSN: "update"})
        assert result["step_id"] == PSN
        rotated = {**PSN_TOKEN, "refresh_token": "rotated-meanwhile"}
        hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_PSN_TOKEN: rotated})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert result["reason"] == "reconfigure_successful"
        assert entry.data[CONF_PSN_TOKEN]["refresh_token"] == "rotated-meanwhile"
        await hass.async_block_till_done()

        result = await entry.start_reconfigure_flow(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [PSN]})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {PSN: "update"})
        fresh = {**PSN_TOKEN, "refresh_token": "fresh"}
        with patch("custom_components.game_ledger.config_flow.PsnClient.sign_in", AsyncMock(return_value=fresh)):
            result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PSN_NPSSO: NPSSO})
        assert entry.data[CONF_PSN_TOKEN]["refresh_token"] == "fresh"
        await hass.async_block_till_done()  # let the reloads finish while setup is still patched
