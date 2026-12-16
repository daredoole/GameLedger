"""Network clients against a fake HTTP session."""

from __future__ import annotations

import base64
import time
from typing import Any
from unittest.mock import AsyncMock

import aiohttp
import pytest

from custom_components.game_ledger.api import ApiError, AuthError, EpicClient, NeedsAction, SteamClient, XboxClient

from .conftest import FakeResponse, FakeSession

STEAMID = "76561198000000001"
CODE = "0123456789abcdef0123456789abcdef"


def routes(table: dict[str, Any]):
    """Handler answering by the first table key found in the URL."""

    def handler(method: str, url: str, kwargs: dict[str, Any]) -> FakeResponse:
        for key, answer in table.items():
            if key in url:
                answer = answer(kwargs) if callable(answer) else answer
                return answer if isinstance(answer, FakeResponse) else FakeResponse(200, answer)
        return FakeResponse(404, {})

    return handler


# ---- Steam -------------------------------------------------------------------------


async def test_steam_resolve_paths():
    client = SteamClient(FakeSession(routes({})), "key", f"https://steamcommunity.com/profiles/{STEAMID}/")
    assert await client.resolve() == STEAMID
    assert await client.resolve() == STEAMID  # cached

    session = FakeSession(routes({"ResolveVanityURL": {"response": {"steamid": STEAMID}}}))
    client = SteamClient(session, "key", "https://steamcommunity.com/id/darr/")
    assert await client.resolve() == STEAMID
    assert session.calls[0][2]["params"]["vanityurl"] == "darr"
    assert session.calls[0][2]["params"]["key"] == "key"

    client = SteamClient(FakeSession(routes({"ResolveVanityURL": {"response": {"success": 42}}})), "key", "nobody")
    with pytest.raises(ApiError, match="not found"):
        await client.resolve()


async def test_steam_errors_are_typed_and_never_carry_the_key():
    def fail(_kwargs):
        return FakeResponse(exc=aiohttp.ClientConnectionError("https://api?key=secret"))

    client = SteamClient(FakeSession(routes({"GetPlayerSummaries": fail})), "secret", STEAMID)
    with pytest.raises(ApiError) as err:
        await client.player()
    assert "secret" not in str(err.value) and "ClientConnectionError" in str(err.value)

    for status, kind in ((401, AuthError), (403, AuthError), (500, ApiError)):
        client = SteamClient(FakeSession(routes({"GetPlayerSummaries": FakeResponse(status, {})})), "k", STEAMID)
        with pytest.raises(kind):
            await client.player()

    private = FakeResponse(403, {"playerstats": {"error": "Profile is not public", "success": False}})
    client = SteamClient(FakeSession(routes({"GetPlayerSummaries": private})), "k", STEAMID)
    with pytest.raises(NeedsAction) as err:
        await client.player()
    assert err.value.issue == "steam_private"

    broken = FakeResponse(403, text="<html>forbidden</html>")
    client = SteamClient(FakeSession(routes({"GetPlayerSummaries": broken})), "k", STEAMID)
    with pytest.raises(AuthError):
        await client.player()

    client = SteamClient(FakeSession(routes({"GetPlayerSummaries": FakeResponse(200, text="nope")})), "k", STEAMID)
    with pytest.raises(ApiError, match="not returned"):
        await client.player()


async def test_steam_player_owned_assets_replay():
    table = {
        "GetPlayerSummaries": {"response": {"players": [{"personaname": "Darr"}]}},
        "GetOwnedGames": {"response": {"game_count": 1, "games": [{"appid": 10, "playtime_forever": 5}]}},
        "GetItems": lambda kw: {
            "response": {
                "store_items": [
                    {"appid": i["appid"], "assets": {"asset_url_format": "a/${FILENAME}", "header": "h.jpg"}}
                    for i in __import__("json").loads(kw["params"]["input_json"])["ids"]
                ]
            }
        },
        "GetUserYearInReview": {"response": {}},
    }
    session = FakeSession(routes(table))
    client = SteamClient(session, "k", STEAMID)
    assert (await client.player())["personaname"] == "Darr"
    assert (await client.owned())[0]["minutes"] == 5
    assets = await client.assets([str(n) for n in range(1, 61)])
    assert len(assets) == 60
    assert sum("GetItems" in url for _m, url, _k in session.calls) == 2
    assert await client.replay(2024) is None


async def test_steam_owned_private_library():
    client = SteamClient(FakeSession(routes({"GetOwnedGames": {"response": {}}})), "k", STEAMID)
    with pytest.raises(NeedsAction) as err:
        await client.owned()
    assert err.value.issue == "steam_library_private"
    client = SteamClient(FakeSession(routes({"GetOwnedGames": {"response": {"game_count": 3}}})), "k", STEAMID)
    assert await client.owned() == []


async def test_steam_achievements():
    player = {"playerstats": {"success": True, "achievements": [{"apiname": "A", "achieved": 1, "unlocktime": 5}]}}
    table = {
        "GetPlayerAchievements": player,
        "GetSchemaForGame": {"game": {"availableGameStats": {"achievements": [{"name": "A", "icon": "i"}]}}},
        "GetGlobalAchievementPercentagesForApp": {"achievementpercentages": {"achievements": []}},
    }
    client = SteamClient(FakeSession(routes(table)), "k", STEAMID)
    assert (await client.achievements("10"))[0]["icon"] == "i"

    table["GetSchemaForGame"] = FakeResponse(500, {})
    client = SteamClient(FakeSession(routes(table)), "k", STEAMID)
    assert (await client.achievements("10"))[0]["icon"] is None

    no_stats = {"GetPlayerAchievements": FakeResponse(400, {"playerstats": {"error": "Requested app has no stats"}})}
    client = SteamClient(FakeSession(routes(no_stats)), "k", STEAMID)
    assert await client.achievements("10") == []


# ---- Xbox ----------------------------------------------------------------------------


async def test_xbox_account_finds_working_base():
    def handler(method: str, url: str, kwargs: dict[str, Any]) -> FakeResponse:
        assert kwargs["headers"]["X-Authorization"] == "key"
        if url.startswith(XboxClient.BASES[0]):
            return FakeResponse(502, None)
        return FakeResponse(200, {"content": {"profileUsers": [{"id": 1, "settings": []}]}})

    client = XboxClient(FakeSession(handler), "key")
    assert (await client.account())["xuid"] == "1"
    assert client.base == XboxClient.BASES[1]
    assert (await client.account())["xuid"] == "1"  # remembered base only


async def test_xbox_account_errors():
    client = XboxClient(FakeSession(lambda *a: FakeResponse(401, None)), "key")
    with pytest.raises(AuthError):
        await client.account()
    client = XboxClient(FakeSession(lambda *a: FakeResponse(200, {"profileUsers": []})), "key")
    with pytest.raises(ApiError, match="not returned"):
        await client.account()


async def test_xbox_rate_limits(clock):
    client = XboxClient(FakeSession(lambda *a: FakeResponse(200, {}, headers={"X-RateLimit-Remaining": "3"})), "k")
    await client.titles()
    with pytest.raises(ApiError, match="hourly limit"):
        await client.titles()  # paused: under 5 calls left
    clock.tick(901)
    client.session = FakeSession(lambda *a: FakeResponse(429, None))
    with pytest.raises(ApiError, match="429"):
        await client.titles()
    assert client.paused_until > time.time() + 1700

    client = XboxClient(FakeSession(lambda *a: FakeResponse(200, {})), "k", budget=2)
    await client.titles()
    await client.titles()
    with pytest.raises(ApiError, match="hourly limit"):
        await client.titles()
    clock.tick(3601)
    assert client.budget_left() == 2


async def test_xbox_errors():
    client = XboxClient(FakeSession(lambda *a: FakeResponse(500, None)), "k")
    with pytest.raises(ApiError, match="titleHistory HTTP 500"):
        await client.titles()
    client = XboxClient(FakeSession(lambda *a: FakeResponse(exc=TimeoutError())), "k")
    with pytest.raises(ApiError, match="TimeoutError"):
        await client.titles()


async def test_xbox_endpoints():
    session = FakeSession(
        routes(
            {
                "titleHistory": {"titles": [{"titleId": "1", "name": "Halo"}]},
                "/player/stats": {
                    "statlistscollection": [{"stats": [{"name": "MinutesPlayed", "titleid": "1", "value": 9}]}]
                },
                "/presence": [{"devices": [{"titles": [{"id": "1", "name": "Halo", "placement": "Full"}]}]}],
                "/achievements/x360/": {"achievements": [{"id": 1, "unlocked": True}]},
                "/achievements/player/": {"achievements": [{"id": 2}]},
            }
        )
    )
    client = XboxClient(session, "k", base="https://base")
    assert (await client.titles())[0]["name"] == "Halo"
    assert await client.minutes("x", ["1"]) == {"1": 9}
    assert session.calls[-1][0] == "POST" and session.calls[-1][2]["json"]["xuids"] == ["x"]
    assert await client.presence("x") == ("1", "Halo", None)
    assert (await client.achievements("x", "1", True))[0]["unlocked"] is True
    assert (await client.achievements("x", "1", False))[0]["id"] == "2"


# ---- Epic ------------------------------------------------------------------------------


def grant(**extra: Any) -> dict[str, Any]:
    return {
        "access_token": "access",
        "expires_in": 7200,
        "refresh_token": "refresh-2",
        "refresh_expires": 1987200,
        "account_id": "acct",
        "displayName": "Epic Person",
        **extra,
    }


async def test_epic_sign_in_and_rotation(clock):
    saved = AsyncMock()
    session = FakeSession(routes({"oauth/token": grant()}))
    client = EpicClient(session, None, saved)
    token = await client.sign_in(f'{{"redirectUrl":"x","authorizationCode":"{CODE}"}}')
    assert token["refresh_token"] == "refresh-2" and token["refresh_until"] == int(time.time()) + 1987200
    assert client.account_id == "acct" and client.display_name == "Epic Person"
    saved.assert_awaited_once_with(token)
    form = session.calls[0][2]["data"]
    assert form == {"grant_type": "authorization_code", "code": CODE, "token_type": "eg1"}
    basic = base64.b64decode(session.calls[0][2]["headers"]["Authorization"].split()[1]).decode()
    assert basic == ":".join(EpicClient.CLIENT)

    await client.ensure()  # access token still fresh: no call
    assert len(session.calls) == 1
    clock.tick(7200)
    await client.ensure()
    assert session.calls[1][2]["data"]["grant_type"] == "refresh_token"


async def test_epic_sign_in_rejects_bad_codes():
    client = EpicClient(FakeSession(routes({})), None)
    for bad in ("", "short", "{not json", '{"authorizationCode": null}'):
        with pytest.raises(AuthError):
            await client.sign_in(bad)


async def test_epic_grant_errors():
    for answer, kind in (
        (FakeResponse(exc=aiohttp.ClientError()), ApiError),
        (FakeResponse(503, {}), ApiError),
        (
            FakeResponse(400, {"errorCode": "errors.com.epicgames.account.oauth.authorization_code_not_found"}),
            AuthError,
        ),
        (FakeResponse(200, {"errorCode": "x"}), AuthError),
        (FakeResponse(200, ["not a dict"]), AuthError),
    ):
        client = EpicClient(FakeSession(lambda *a, answer=answer: answer), None)
        with pytest.raises(kind):
            await client.sign_in(CODE)


async def test_epic_expired_refresh(clock):
    client = EpicClient(FakeSession(routes({})), {"refresh_token": "r", "refresh_until": int(time.time()) - 1})
    with pytest.raises(AuthError, match="expired"):
        await client.ensure()
    client = EpicClient(FakeSession(routes({})), {})
    with pytest.raises(AuthError):
        await client.ensure()


def epic_client(table: dict[str, Any]) -> tuple[EpicClient, FakeSession]:
    session = FakeSession(routes({"oauth/token": grant(), **table}))
    token = {"refresh_token": "r", "refresh_until": int(time.time()) + 999, "account_id": "acct"}
    return EpicClient(session, token), session


async def test_epic_library_playtime_catalog(clock):
    pages = iter(
        [
            {
                "records": [{"appName": "A", "namespace": "n", "catalogItemId": "c1"}],
                "responseMetadata": {"nextCursor": "p2"},
            },
            {"records": [{"appName": "B", "namespace": "n", "catalogItemId": "c2"}], "responseMetadata": {}},
        ]
    )
    client, session = epic_client(
        {
            "/public/items": lambda kw: next(pages),
            "/playtime/account/acct/all": [{"artifactId": "A", "totalTime": 60}],
            "/bulk/items": lambda kw: {kw["params"]["id"]: {"title": "Game A"}} if kw["params"]["id"] == "c1" else {},
        }
    )
    assert await client.library() == {"A": ("n", "c1"), "B": ("n", "c2")}
    assert session.calls[2][2]["params"]["cursor"] == "p2"
    assert session.calls[1][2]["headers"]["Authorization"] == "bearer access"
    assert await client.playtime() == {"A": 60}
    assert await client.catalog("n", "c1") == ("Game A", [], [], True)
    assert await client.catalog("n", "c2") is None

    endless, _ = epic_client({"/public/items": {"records": [], "responseMetadata": {"nextCursor": "again"}}})
    assert await endless.library() == {}  # stops after 50 pages


async def test_epic_get_retries_once_on_401(clock):
    answers = iter([FakeResponse(401, None), FakeResponse(200, [])])
    client, session = epic_client({"/playtime/": lambda kw: next(answers)})
    assert await client.playtime() == {}
    assert sum("oauth/token" in url for _m, url, _k in session.calls) == 2

    client, _ = epic_client({"/playtime/": FakeResponse(401, None)})
    with pytest.raises(AuthError):
        await client.playtime()
    client, _ = epic_client({"/playtime/": FakeResponse(500, None)})
    with pytest.raises(ApiError, match="HTTP 500"):
        await client.playtime()
    client, _ = epic_client({"/playtime/": FakeResponse(exc=TimeoutError())})
    with pytest.raises(ApiError, match="TimeoutError"):
        await client.playtime()


async def test_replay_requires_matching_steam_account_and_year():
    stats = {
        "year": 2024,
        "account_id": int(STEAMID) - 76561197960265728,
        "playtime_stats": {
            "months": [{"rtime_month": 1704067200, "appid": [{"appid": 10, "stats": {"total_playtime_seconds": 70}}]}]
        },
    }
    session = FakeSession(routes({"GetUserYearInReview": {"response": {"stats": stats}}}))
    client = SteamClient(session, "k", STEAMID)
    assert (await client.replay(2024))["months"] == {"10": {"2024-01": [70, 0]}}
    assert session.calls[-1][2]["params"]["steamid"] == STEAMID
    with pytest.raises(ApiError, match="account or year"):
        await client.replay(2025)
    stats["account_id"] += 1
    with pytest.raises(ApiError, match="account or year"):
        await client.replay(2024)
    del stats["account_id"]
    with pytest.raises(ApiError, match="account or year"):
        await client.replay(2024)
